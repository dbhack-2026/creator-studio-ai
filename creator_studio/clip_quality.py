"""Bounded local quality checks and selective retry, not automatic editorial approval."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

from .clips import (_checked, _input, _load, _shift_captions, _workspace,
                    clip_status, render_clip)
from .engine import atomic_json
from .frame_motion import sample_shot
from .quality import inspect_audio, inspect_export


def _detect(path, seconds):
    """Decode both streams; measure near-black spans and very quiet spans."""
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-xerror", "-i", str(path),
                           "-map", "0:v:0", "-map", "0:a:0",
                           "-vf", "blackdetect=d=0.4:pix_th=0.10:pic_th=0.95",
                           "-af", "silencedetect=noise=-45dB:d=0.6",
                           "-f", "null", "-"], capture_output=True, text=True,
                          check=True, timeout=120)
    black = [float(x) for x in re.findall(r"black_duration:([0-9.]+)", proc.stderr)]
    quiet = [float(x) for x in re.findall(r"silence_duration:\s*([0-9.]+)", proc.stderr)]
    return {"decoded": True, "near_black_fraction": round(min(1., sum(black)/seconds), 4),
            "quiet_fraction": round(min(1., sum(quiet)/seconds), 4)}


def _recoverable_stock_fallback(source):
    """Only retry adaptive alternatives after an actual enabled media search."""
    return (source.get("allowed_alternative") is True
            and source.get("visual_goal") in ("show_action", "explain_process")
            and source.get("strategy_reason") in ("no_admitted_moving_media",
                                                 "admitted_still_no_moving_media"))


def _recovered_visual(previous, candidate):
    if _recoverable_stock_fallback(previous):
        return (candidate.get("kind") == "stock_footage"
                and candidate.get("strategy_reason") == "admitted_moving_media"
                and (candidate.get("semantic_evidence") or {}).get("accepted") is True)
    return candidate.get("schematic_render_actual") == "studio_3d"


def assess_clip(path, captions, spec, record):
    """Actual media measurements, plus clearly separated editorial evidence."""
    issues = []
    def issue(code, severity, recommendation, retry=False):
        issues.append({"code": code, "severity": severity, "recommendation": recommendation,
                       "retry_same_input": retry})
    expected = spec["scenes"][0]
    resolution = record["resolution"]
    w, h = ((resolution, resolution*16//9) if spec["format"] == "vertical"
            else (resolution*16//9, resolution))
    measurements = {}
    try:
        quality = inspect_export(path, w//2*2, h//2*2)
        seconds = quality["duration"]
        measurements["export"] = quality
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
        issue("export_invalid", "blocking", "Check encoder/dependencies and regenerate.", True)
        seconds = None
    if seconds is not None:
        try:
            measurements["decode"] = _detect(path, seconds)
        except (OSError, subprocess.SubprocessError, ValueError):
            issue("decode_failed", "blocking", "Regenerate from the source clip.", True)
        else:
            if measurements["decode"]["near_black_fraction"] >= .8:
                issue("mostly_black", "blocking", "Replace the unusable visual or revise its composition.")
            if measurements["decode"]["quiet_fraction"] >= .8:
                issue("mostly_silent", "blocking", "Check narration engine and regenerate audio.")
        try:
            audio = inspect_audio(path)
            measurements["audio"] = audio
            if audio["integrated_lufs"] is None or audio["integrated_lufs"] < -40:
                issue("audio_unusable", "blocking", "Check speech synthesis and audio mastering.")
            elif not audio["passes"]:
                issue("audio_mastering_review", "review", "Review loudness and peaks before approving.")
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
            issue("audio_evidence_unavailable", "review", "Measure narration manually before approval.")
        try:
            entries = []
            _shift_captions(captions.read_text(encoding="utf-8"), 0, seconds, entries)
            measurements["caption_count"] = len(entries)
        except (ValueError, OSError):
            issue("caption_invalid", "blocking", "Repair subtitle timing before assembly.")
        if seconds > 8:
            issue("long_uninterrupted_clip", "review", "Consider splitting narration or adding a motivated visual change.")
        try:
            motion = sample_shot(path, 0, seconds, authored_cut_seconds=record["visual_source"].get("authored_cut_seconds"))
            measurements["motion"] = {k: v for k, v in motion.items() if k != "pairs"}
            if motion.get("status") != "sampled":
                issue("motion_evidence_unavailable", "review", "Inspect actual visual movement.")
            elif motion.get("candidate_seconds", 0) < seconds * .15:
                issue("low_localized_motion_proxy", "review", "Review whether the visual is engaging; camera movement alone is not evidence.")
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
            issue("motion_evidence_unavailable", "review", "Inspect actual visual movement.")
    from .composition_review import assess as assess_composition
    composition=assess_composition(path.parent/"clean.mp4",spec,record,seconds)
    if composition is not None:
        measurements["composition"]=composition
        from .composition_review import QUANT_METHOD,CAUSAL_METHOD
        kind={QUANT_METHOD:"quantitative_bar_geometry",CAUSAL_METHOD:"causal_state_geometry"}.get(composition["method"],"component_reveal")
        if composition["status"]=="missing_reveal_candidate":
            issue("component_reveal_missing_candidate" if kind=="component_reveal" else kind+"_mismatch_candidate",
                  "review","Inspect the actual authored composition; the expected reveal or geometry was not detected.")
        elif composition["status"]=="unavailable":
            issue(kind+"_evidence_unavailable","review","Inspect the caption-free visual and its timing manually.")
        elif composition["status"]=="preferred_treatment_not_rendered":
            issue(kind+"_preferred_treatment_not_rendered","review","Inspect the fallback and decide whether to revise the visual direction.")

    from .layout_diversity import measure as measure_layout
    layout=measure_layout(path.parent/"clean.mp4",spec,record,seconds)
    if layout is not None:
        measurements["layout"]=layout
    from .narrative_sequence import measure as measure_bookend
    narrative=measure_bookend(path.parent/"clean.mp4",spec,record,seconds)
    if narrative is not None:
        measurements["narrative"]=narrative
    source = record["visual_source"]
    if record.get("media_request_fulfilled") is not True:
        issue("requested_media_missing", "blocking", "Retry stock discovery or revise subject/action/setting.",
              expected["media_strategy"] == "stock")
    elif source.get("kind") in ("stock_footage", "licensed_photo"):
        if (source.get("semantic_evidence") or {}).get("accepted") is not True:
            issue("stock_semantics_unverified", "review", "Verify the visual really depicts the requested subject and action.")
        if source.get("kind") == "licensed_photo":
            issue("still_photo", "review", "Check whether moving footage is needed.")
    elif source.get("kind") == "provided_motion_video":
        issue("native_video_editorial_review", "review", "Inspect actual action, physical interaction, identity continuity and lighting; pixel motion and source provenance do not establish naturalness.")
        preflight = (source.get("provided_video") or {}).get("cinematic_preflight")
        if preflight:
            measurements["cinematic_preflight"] = preflight
            if preflight.get("blocking_findings"):
                issue("native_source_below_cinematic_floor", "blocking" if resolution >= 720 else "review",
                      "Preview only: replace with a native 720p or greater source; upscaling is not new detail.")
            if preflight.get("grain_signal") == "high_frequency_candidate":
                issue("native_source_grain_candidate", "review",
                      "Inspect the source for grain, flicker or texture before approval; regenerate if distracting.")
            elif preflight.get("grain_signal") == "evidence_unavailable":
                issue("native_source_grain_unmeasured", "review",
                      "Insufficient smooth-region evidence: visually inspect noise and sharpness.")
    elif source.get("cinematic_scene"):
        issue("cinematic_scene_editorial_review", "review", "Review the original 3D scene action, framing, factual relevance and motion quality.")
    elif source.get("kind") == "provided_original_image":
        issue("provided_image_editorial_review", "review", "Review semantic accuracy, framing and visual relevance; provided motion effects are not independently verified subject animation.")
    elif source.get("kind") == "original_motion_graphic":
        issue("standalone_graphic", "review", "Assess whether the graphic explains the narration rather than behaving like a slide.")
    if source.get("schematic_render_requested") == "studio_3d":
        if source.get("schematic_render_actual") != "studio_3d":
            issue("studio_direction_not_rendered", "review",
                  "A 2D fallback was rendered; enable the native renderer or revise the scene direction.")
        else:
            issue("abstract_native_geometry", "review",
                  "Review whether the selected geometry and action explain the subject; not a literal reconstruction.")
    if source.get("allowed_alternative") is True:
        if source.get("still_context_only"):
            issue("adaptive_still_alternative", "review", "Review whether the still provides useful context; it does not demonstrate motion.")
        else:
            issue("adaptive_graphic_alternative", "review", "Review whether the authored alternative communicates the intended visual goal.")
    if expected.get("narration_asset"):
        issue("recorded_voice_review", "review", "Review recording rights, spoken text, pronunciation and naturalness.")
    elif spec["tts"] != "kokoro":
        issue("preview_voice", "review", "Use neural narration for a release candidate and review pronunciation.")
    blocking = [i for i in issues if i["severity"] == "blocking"]
    # The fallback may be perfectly decodable, but the requested visual
    # failed transiently. Keep it eligible for review/assembly, while
    # permitting a bounded attempt to recover the preferred visual.
    retry_preferred_visual = (not blocking
        and ((source.get("schematic_render_requested") == "studio_3d"
              and source.get("schematic_render_actual") == "diagram_2d"
              and source.get("schematic_render_reason") == "studio_render_failed")
             or (spec["stock"] and expected["media_strategy"] == "adaptive"
                 and _recoverable_stock_fallback(source))))
    return {"schema_version": 1, "status": "blocked" if blocking else "review_required",
            "retry_same_input": bool(blocking) and all(i["retry_same_input"] for i in blocking),
            "issues": issues, "measurements": measurements,
            "retry_preferred_visual": retry_preferred_visual,
            "professional_quality_verified": False, "automatic_approval": False}


def evaluate_clip(plan, workspace, scene_id, version, resolution=360):
    root = _workspace(workspace)
    spec, fingerprint = _input(plan, scene_id, resolution)
    folder, record = _checked(root, scene_id, version)
    if record["input_sha256"] != fingerprint:
        raise ValueError("Clip does not match current scene plan")
    result = assess_clip(folder / "final.mp4", folder / "captions.srt", spec, record)
    result.update(scene_id=scene_id, version=version, input_sha256=fingerprint,
                  video_sha256=record["video_sha256"], captions_sha256=record["captions_sha256"])
    if any(k in result["measurements"] for k in ("composition","layout","narrative")):
        result["clean_video_sha256"]=record.get("clean_video_sha256")
    if (folder / "evaluation.json").is_symlink():
        raise ValueError("Workspace symlinks are not supported")
    atomic_json(folder / "evaluation.json", result)
    return result


def improve_clip(plan, workspace, scene_id, resolution=360, max_attempts=2):
    """Use an existing current clip if possible; bounded regeneration otherwise.

    No plan mutation, no automatic approval, and no rerender of another scene.
    Deterministic input/content problems require revision rather than retries.
    """
    if type(max_attempts) is not int or not 1 <= max_attempts <= 2:
        raise ValueError("Generation budget must be one or two attempts")
    root = _workspace(workspace)
    _input(plan, scene_id, resolution)
    current = [r for r in clip_status(plan, root, resolution)[scene_id] if r["matches_plan"]
               and (not (r.get("quality_recovery_from") or r.get("composition_recovery_from")) or r["approved"])]
    evidence = []
    seen = set()
    fallback = None

    def reviewed_fallback(attempts, reason):
        return {"status": "operator_review", "new_renders": attempts,
                "reviews": evidence, "selected_version": fallback["version"],
                "approved": False, "visual_retry_status": reason}

    def priority(record):
        source = record.get("visual_source", {})
        # An approved current version always wins. Among unapproved
        # versions prefer a recovered preferred visual to a missed direction.
        return (not record["approved"],
                (source.get("schematic_render_requested") == "studio_3d"
                 and source.get("schematic_render_actual") != "studio_3d")
                or _recoverable_stock_fallback(source))

    for record in sorted(current, key=priority):
        review = evaluate_clip(plan, root, scene_id, record["version"], resolution)
        evidence.append(review)
        seen.add(record["video_sha256"])
        if record["approved"]:
            # Never silently replace an operator-approved version.
            return {"status": "approved_preserved" if review["status"] != "blocked" else "approved_preserved_needs_revision",
                    "new_renders": 0, "reviews": evidence,
                    "selected_version": record["version"] if review["status"] != "blocked" else None,
                    "approved": True}
        if review["status"] != "blocked":
            if review.get("retry_preferred_visual"):
                fallback = fallback or record
                continue
            return {"status": "operator_review", "new_renders": 0, "reviews": evidence,
                    "selected_version": record["version"], "approved": False}

    # A transiently failed preferred visual gets at most two current
    # versions total, even across repeated production invocations. Existing
    # versions remain immutable; the decodable fallback is not discarded.
    if fallback:
        attempts_allowed = min(max_attempts, max(0, 2-len(current)))
        if not attempts_allowed:
            return reviewed_fallback(0, "fallback_retained_budget_exhausted")
        if any(r["status"] == "blocked" and not r["retry_same_input"] for r in evidence):
            return reviewed_fallback(0, "fallback_retained_input_revision_required")
    else:
        attempts_allowed = max_attempts
        if evidence and not all(r["retry_same_input"] for r in evidence):
            return {"status": "revise_input", "new_renders": 0, "reviews": evidence, "approved": False}
        # Do not loop a previous duplicate result on subsequent invocations either.
        if current and len(seen) < len(current):
            return {"status": "no_progress", "new_renders": 0, "reviews": evidence, "approved": False}

    for attempt in range(1, attempts_allowed + 1):
        record = render_clip(plan, root, scene_id, resolution)
        review = record["evaluation"]
        evidence.append(review)
        if review["status"] != "blocked":
            if not review.get("retry_preferred_visual"):
                return {"status": "operator_review", "new_renders": attempt, "reviews": evidence,
                        "selected_version": record["version"], "approved": False,
                        **({"visual_retry_status": ("preferred_visual_recovered" if _recovered_visual(fallback.get("visual_source", {}), record.get("visual_source", {})) else "alternative_selected")} if fallback else {})}
            fallback = fallback or record
            # Count all current versions, including failed technical
            # attempts. Never loop a deterministic duplicate fallback.
            if record["video_sha256"] in seen:
                return reviewed_fallback(attempt, "fallback_retained_duplicate")
            seen.add(record["video_sha256"])
            if len(current) + attempt >= 2:
                return reviewed_fallback(attempt, "fallback_retained_budget_exhausted")
            continue
        if not review["retry_same_input"]:
            if fallback:
                return reviewed_fallback(attempt, "fallback_retained_input_revision_required")
            return {"status": "revise_input", "new_renders": attempt, "reviews": evidence, "approved": False}
        if record["video_sha256"] in seen:
            if fallback:
                return reviewed_fallback(attempt, "fallback_retained_duplicate")
            return {"status": "no_progress", "new_renders": attempt, "reviews": evidence, "approved": False}
        seen.add(record["video_sha256"])
    if fallback:
        return reviewed_fallback(attempts_allowed, "fallback_retained_budget_exhausted" if len(current)+attempts_allowed >= 2 else "fallback_retained_attempt_limit")
    return {"status": "budget_exhausted", "new_renders": attempts_allowed, "reviews": evidence, "approved": False}



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("evaluate", "improve"):
        command = sub.add_parser(name)
        command.add_argument("--plan", type=Path, required=True)
        command.add_argument("--workspace", type=Path, required=True)
        command.add_argument("--scene-id", required=True)
        command.add_argument("--resolution", type=int, choices=[360,720,1080], default=360)
        if name == "evaluate":
            command.add_argument("--version", required=True)
        else:
            command.add_argument("--max-attempts", type=int, choices=[1,2], default=2)
    args = parser.parse_args()
    plan = _load(args.plan)
    if args.command == "evaluate":
        result = evaluate_clip(plan, args.workspace, args.scene_id, args.version, args.resolution)
    else:
        result = improve_clip(plan, args.workspace, args.scene_id, args.resolution, args.max_attempts)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

