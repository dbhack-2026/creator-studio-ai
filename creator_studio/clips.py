"""Local clip revision workspace. Render, review, approve, then assemble.
No hosted routes or automatic approvals. One local writer per workspace.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path

from .engine import atomic_json, render, run, validate, timestamp
from .limits import cloud_mode, storage_check
from .quality import inspect_export
from .studio_schematic import studio_enabled, review_studio_look
from . import speech_beats, quantitative_direction, causal_direction, assembly_direction

MAX_VERSIONS = 6
MAX_SCENES = 30
MAX_EXPORTS = 6
_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")
_VERSION = re.compile(r"[0-9a-f]{32}")


def _local():
    if cloud_mode():
        raise ValueError("Clip workspaces are local-only")


def _safe_child(parent, name, pattern):
    if not isinstance(name, str) or not pattern.fullmatch(name):
        raise ValueError("Invalid workspace identifier")
    child = parent / name
    if child.is_symlink():
        raise ValueError("Workspace symlinks are not supported")
    return child


def _directory(parent, name, pattern):
    child = _safe_child(parent, name, pattern)
    child.mkdir(exist_ok=True)
    return child


def _workspace(root):
    _local()
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _load(path):
    if path.is_symlink():
        raise ValueError("Workspace symlinks are not supported")
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Clip file missing or unsafe")
    with path.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _input(plan, scene_id, resolution):
    if type(resolution) is not int or resolution not in (360, 720, 1080):
        raise ValueError("Unsupported resolution")
    normalized = validate(plan)
    if normalized.get("schema_version") != 1:
        raise ValueError("Clip workspace requires Scene Plan v1")
    scene = next((s for s in normalized["scenes"] if s["scene_id"] == scene_id), None)
    if scene is None:
        raise ValueError("Scene not in plan")
    # Standalone clips never depend on the order or contents of other scenes.
    spec = {**normalized, "stock": normalized["stock"] and scene["media_strategy"] in ("stock", "adaptive"), "scenes": [scene]}
    spec.pop("production_profile", None)  # resolved setting values already bind identity
    spec.pop("quality_profile", None)  # selection policy only
    spec.pop("assembly_style", None)  # assembly direction never invalidates clip input
    from .pacing_direction import eligible
    if not eligible(scene):
        spec.pop("pacing_style", None)
    profile=spec.get("direction_profile") if scene["media_strategy"]=="adaptive" else None
    # Bind behavior only for affected clips instead of invalidating the
    # complete project merely because a new direction profile was selected.
    identity_spec={k:v for k,v in spec.items() if k != "direction_profile"}
    identity = {"clip_contract": (3 if spec["stock"] else 2) if scene["media_strategy"] == "adaptive" else 1,
                "resolution": resolution, "spec": identity_spec}
    if "narration_asset" not in scene and speech_beats.enabled(scene, profile) and speech_beats.plan_beats(scene["narration"], profile):
        # This opt-in can change the narration itself. Never silently reuse a
        # version rendered under the whole-scene speech profile.
        identity["speech_beat_profile"] = 1
    if quantitative_direction.plan(scene, profile) is not None:
        identity["quantitative_direction_profile"] = 1
    if causal_direction.plan(scene, profile) is not None:
        identity["causal_direction_profile"] = 1
    from .visual_strategy import explainer_preference
    if (preference:=explainer_preference(scene,profile)):
        identity["integrated_explainer_route"]=preference
    if (scene.get("graphic") or {}).get("render_style") == "studio_3d":
        # A previously disabled/missing Blender fallback must not mask a
        # newly enabled native capability. Other clips retain their hashes.
        identity["studio_renderer"]={"revision":2,
            "available":studio_enabled(profile) and bool(shutil.which("blender"))}
    payload = json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return spec, hashlib.sha256(payload.encode()).hexdigest()


def _version_dir(root, scene_id, version):
    clips = _safe_child(root, "clips", _ID)
    scene = _safe_child(clips, scene_id, _ID)
    return _safe_child(scene, version, _VERSION)


def _checked(root, scene_id, version):
    folder = _version_dir(root, scene_id, version)
    record = _load(folder / "clip.json")
    if record["scene_id"] != scene_id or record["version"] != version:
        raise ValueError("Clip identity mismatch")
    if (record["video_sha256"] != _sha(folder / "final.mp4") or
            record["captions_sha256"] != _sha(folder / "captions.srt")):
        raise ValueError("Clip content changed since generation")
    if record.get("clean_video_sha256") and record["clean_video_sha256"] != _sha(folder/"clean.mp4"):
        raise ValueError("Clean clip content changed since generation")
    return folder, record


def render_clip(plan, workspace, scene_id, resolution=360, *, exclude_assets=(), quality_recovery_from=None, composition_recovery_from=None, layout_variant=None):
    """Always create a new immutable version; do not overwrite approved clips."""
    root = _workspace(workspace)
    if quality_recovery_from is not None and (not isinstance(quality_recovery_from,str) or not _VERSION.fullmatch(quality_recovery_from) or not exclude_assets):
        raise ValueError("Invalid quality recovery reference")
    if composition_recovery_from is not None and (not isinstance(composition_recovery_from,str)
            or not _VERSION.fullmatch(composition_recovery_from) or quality_recovery_from or exclude_assets):
        raise ValueError("Invalid composition recovery reference")
    if layout_variant is not None and (layout_variant not in ("asymmetric_statement_v1","opening_question_v1","closing_takeaway_v1")
            or not composition_recovery_from or plan.get("production_profile")!="editorial_v1"
            or plan.get("stock")):
        raise ValueError("Unsupported local composition variant")
    if os.getenv("CREATOR_LOCAL_MUSIC"):
        raise ValueError("Clip versions do not support per-clip background music; mix music after assembly")
    spec, fingerprint = _input(plan, scene_id, resolution)
    storage_check(root)
    clips = _directory(root, "clips", _ID)
    scene = _safe_child(clips, scene_id, _ID)
    if not scene.exists() and len(list(clips.iterdir())) >= MAX_SCENES:
        raise ValueError("Workspace scene limit reached")
    scene.mkdir(exist_ok=True)
    if len(list(scene.iterdir())) >= MAX_VERSIONS:
        raise ValueError("Clip version limit reached; archive workspace before continuing")
    version = uuid.uuid4().hex
    folder = _safe_child(scene, version, _VERSION)
    folder.mkdir()
    started_ns = time.time_ns()
    try:
        if layout_variant is not None:
            result=render(spec,folder,resolution,layout_variant=layout_variant)
        else:
            result = (render(spec, folder, resolution, exclude_assets=exclude_assets)
                      if exclude_assets else render(spec, folder, resolution))
        evidence = result["visual_sources"][0]
        record = {"schema_version": 1, "scene_id": scene_id, "version": version,
                  "input_sha256": fingerprint, "resolution": resolution, "evaluation_required": True,
                  "render_started_ns": started_ns,
                  "video_sha256": _sha(folder / "final.mp4"),
                  "captions_sha256": _sha(folder / "captions.srt"),
                  "quality": result["quality"], "visual_source": evidence,
                  "media_request_fulfilled": evidence["media_request_fulfilled"],
                  "credits": result["credits"]}
        # Retain a caption-free video-only plate for new local versions.
        # No extra encode and no copy of the unmastered narration.
        run(["ffmpeg","-v","error","-i",str(folder/"joined.mp4"),"-map","0:v:0",
             "-c:v","copy","-an",str(folder/"clean.mp4")],timeout=120)
        record["clean_video_sha256"] = _sha(folder/"clean.mp4")
        if exclude_assets:
            record["asset_exclusions"] = list(exclude_assets)
        if quality_recovery_from is not None:
            record["quality_recovery_from"] = quality_recovery_from
        if composition_recovery_from is not None:
            record["composition_recovery_from"] = composition_recovery_from
        if layout_variant is not None:
            record["requested_layout_variant"]=layout_variant
        # Keep only review video, captions, result and immutable version metadata.
        for path in folder.iterdir():
            if path.name not in {"final.mp4", "captions.srt", "result.json", "clean.mp4"} and path.is_file():
                path.unlink()
        atomic_json(folder / "clip.json", record)
        from .clip_quality import evaluate_clip
        evaluation = evaluate_clip(plan, root, scene_id, version, resolution)
        return {**record, "evaluation": evaluation}
    except Exception:
        shutil.rmtree(folder)
        raise


def approve_clip(workspace, scene_id, version):
    """Explicit human/operator approval, not a semantic quality certification."""
    root = _workspace(workspace)
    folder, record = _checked(root, scene_id, version)
    if not record["media_request_fulfilled"]:
        raise ValueError("Requested media was not fulfilled; regenerate rather than approve a fallback")
    _enforce_evaluation(folder, record)
    approval = {"scene_id": scene_id, "version": version,
                "input_sha256": record["input_sha256"], "video_sha256": record["video_sha256"],
                "captions_sha256": record["captions_sha256"]}
    if (folder / "approval.json").is_symlink():
        raise ValueError("Workspace symlinks are not supported")
    atomic_json(folder / "approval.json", approval)
    return approval


def _enforce_evaluation(folder, record):
    # Legacy versions can still be reviewed by an operator; newly generated
    # versions always have an evaluation. Never ignore a known blocking issue.
    path = folder / "evaluation.json"
    if not path.exists() and record.get("evaluation_required"):
        raise ValueError("Clip evaluation is missing")
    if path.exists():
        evaluation = _load(path)
        if any(evaluation.get(k) != record[k] for k in
               ("scene_id", "version", "input_sha256", "video_sha256", "captions_sha256")):
            raise ValueError("Clip evaluation is stale")
        if (("composition" in evaluation.get("measurements",{}) or "layout" in evaluation.get("measurements",{}) or "narrative" in evaluation.get("measurements",{}))
                and evaluation.get("clean_video_sha256") != record.get("clean_video_sha256")):
            raise ValueError("Clip composition evaluation is stale")
        if evaluation.get("status") != "review_required":
            raise ValueError("Clip has blocking quality findings")


def _approved(folder, record):
    path = folder / "approval.json"
    if not path.exists():
        return False
    approval = _load(path)
    return all(approval.get(k) == record[k] for k in
               ("scene_id", "version", "input_sha256", "video_sha256", "captions_sha256"))


def clip_status(plan, workspace, resolution=360):
    """List current and stale versions so an operator can select approved clips."""
    root = _workspace(workspace)
    normalized = validate(plan)
    if normalized.get("schema_version") != 1:
        raise ValueError("Clip workspace requires Scene Plan v1")
    result = {}
    clips = _safe_child(root, "clips", _ID)
    for scene in normalized["scenes"]:
        scene_id = scene["scene_id"]
        _, fingerprint = _input(normalized, scene_id, resolution)
        folder = _safe_child(clips, scene_id, _ID)
        rows = []
        if folder.exists():
            for entry in sorted(folder.iterdir()):
                try:
                    path, record = _checked(root, scene_id, entry.name)
                    rows.append({**record, "approved": _approved(path, record),
                                 "matches_plan": record["input_sha256"] == fingerprint})
                except (OSError, ValueError, KeyError):
                    rows.append({"version": entry.name, "approved": False, "matches_plan": False,
                                 "status": "unreadable_or_modified"})
        # Stable generation order for equal-quality versions. UUID sorting
        # alone can replace the retained first fallback on the next run.
        # Legacy records have no timestamp and retain their prior order.
        rows.sort(key=lambda r: r["render_started_ns"] if type(r.get("render_started_ns")) is int else 0)
        result[scene_id] = rows
    return result


def _srt_seconds(value):
    h, m, s = value.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def _shift_captions(text, offset, limit, entries):
    for block in text.strip().split("\n\n"):
        lines = block.splitlines()
        if len(lines) < 3 or " --> " not in lines[1]:
            raise ValueError("Invalid clip captions")
        start, end = map(_srt_seconds, lines[1].split(" --> "))
        if not 0 <= start < end <= limit + .1:
            raise ValueError("Caption timing outside clip")
        entries.append(f"{len(entries)+1}\n{timestamp(offset+start)} --> {timestamp(offset+min(end,limit))}\n" +
                       "\n".join(lines[2:]) + "\n")


def assemble_approved(plan, workspace, versions, resolution=360, *, original_score=False):
    """Assemble only explicitly selected, approved, current versions in plan order."""
    return _assemble(plan, workspace, versions, resolution, draft=False, original_score=original_score)


def assemble_preview(plan, workspace, versions, resolution=360, *, original_score=False):
    """Create a local unapproved review draft without weakening final approval."""
    return _assemble(plan, workspace, versions, resolution, draft=True, original_score=original_score)


def _assemble(plan, workspace, versions, resolution, *, draft, original_score=False):
    if type(original_score) is not bool:
        raise ValueError("original_score must be a boolean")
    root = _workspace(workspace)
    if type(resolution) is not int or resolution not in (360, 720, 1080):
        raise ValueError("Unsupported resolution")
    normalized = validate(plan)
    if normalized.get("schema_version") != 1 or not isinstance(versions, dict):
        raise ValueError("Scene plan and selected versions required")
    if set(versions) != {s["scene_id"] for s in normalized["scenes"]}:
        raise ValueError("Select exactly one approved version per scene")
    style = normalized.get("assembly_style")
    if style == assembly_direction.FRAME_LOCKED and original_score:
        raise ValueError("Frame-locked assembly does not yet support a separate original score")
    if style and not draft:
        raise ValueError("Edited assembly is preview-only; remove assembly_style and production_profile for approved hard cuts")
    selected, entries, cursor = [], [], 0.
    w, h = ((resolution, resolution*16//9) if normalized["format"] == "vertical"
            else (resolution*16//9, resolution))
    w, h = w//2*2, h//2*2
    for scene in normalized["scenes"]:
        scene_id = scene["scene_id"]
        _, fingerprint = _input(normalized, scene_id, resolution)
        folder, record = _checked(root, scene_id, versions[scene_id])
        approved = _approved(folder, record)
        if not draft and not approved:
            raise ValueError(f"Scene {scene_id} is not approved")
        if draft and not (folder / "evaluation.json").is_file():
            raise ValueError(f"Scene {scene_id} needs evaluation before preview")
        _enforce_evaluation(folder, record)
        if record["input_sha256"] != fingerprint or not record["media_request_fulfilled"]:
            raise ValueError(f"Scene {scene_id} approval is stale or media is unfulfilled")
        quality = inspect_export(folder / "final.mp4", w, h)
        frames = None
        if style == assembly_direction.FRAME_LOCKED:
            from .frame_assembly import measure
            frames = measure(folder / "final.mp4")
        seconds = frames / 30 if frames is not None else quality["duration"]
        _shift_captions((folder / "captions.srt").read_text(encoding="utf-8"), cursor, seconds, entries)
        selected.append((folder, {**record, "approved": approved, "start_seconds": round(cursor, 6), "duration_seconds": seconds, **({"assembly_frames":frames} if frames is not None else {})}))
        cursor += seconds
    if cursor >= 599:
        raise ValueError("Combined video exceeds duration limit")
    storage_check(root)
    exports = _directory(root, "previews" if draft else "exports", _ID)
    if len(list(exports.iterdir())) >= MAX_EXPORTS:
        raise ValueError("Workspace export limit reached")
    export_id = uuid.uuid4().hex
    out = _directory(exports, export_id, _VERSION)
    try:
        video_name = "preview.mp4" if draft else "final.mp4"
        names = []
        locked = None
        if style == assembly_direction.FRAME_LOCKED:
            from .frame_assembly import assemble
            locked = assemble([folder/"final.mp4" for folder,_ in selected],out/video_name,w,h,
                              [record["assembly_frames"] for _,record in selected])
        for i, (folder, _) in enumerate(selected if locked is None else []):
            name = f"clip-{i:02}.mp4"
            os.link(folder / "final.mp4", out / name)
            names.append(name)
        if locked is None:
            (out / "concat.txt").write_text("".join(f"file '{name}'\n" for name in names))
            run(["ffmpeg", "-v", "error", "-f", "concat", "-safe", "1", "-i", "concat.txt",
             "-c", "copy", "-movflags", "+faststart", video_name], cwd=out, timeout=180)
        (out / "captions.srt").write_text("\n".join(entries), encoding="utf-8")
        transitions = None
        if style == assembly_direction.CHAPTER_DIP:
            rows = assembly_direction.plan_boundaries(normalized["scenes"], [r for _,r in selected])
            status, applied = assembly_direction.render_preview(out,selected,rows,video_name,w,h,run,theme=normalized.get("visual_theme"))
            transitions = {"style":style,"status":status,"boundaries":rows,"applied":applied,
                           "requires_editorial_review":True,"narration_stream_preserved_before_optional_mix":True}
        soundtrack = None
        if original_score:
            from .audio_mix import finish_original_score
            soundtrack = finish_original_score(out / video_name, w, h)
        quality = inspect_export(out / video_name, w, h)
        # Check full decode, not merely container metadata.
        run(["ffmpeg", "-v", "error", "-xerror", "-i", video_name, "-f", "null", "-"], cwd=out, timeout=180)
        if abs(quality["duration"] - cursor) > max(.15, .05*len(selected)):
            raise RuntimeError("Assembled duration does not match selected clips")
        for name in names + (["concat.txt"] if locked is None else []):
            (out / name).unlink()
        from .caption_audit import audit_captions
        from .editorial import review_shots
        from .quality import inspect_audio
        from .frame_motion import review_export_motion
        result = {"export_id": export_id, "quality": quality, "clips": [r for _, r in selected],
                  "video": video_name, "review_status": "draft_not_approved" if draft else "operator_approved",
                  "video_sha256": _sha(out / video_name), "assembly": ("frame_locked_v1" if locked else "caption_safe_chapter_dips" if transitions and transitions["applied"] else
                      "video_stream_copy_audio_mix" if soundtrack else "stream_copy"),
                  "caption_audit": audit_captions(out / "captions.srt", quality["duration"]),
                  "editorial_review": review_shots([r["visual_source"] for _, r in selected]),
                  "editorially_verified": False,
                  "studio_look_review": review_studio_look([r["visual_source"] for _,r in selected])}
        if normalized.get("pacing_style"):
            result["pacing_review"]={"style":normalized["pacing_style"],"scenes":[{"scene_id":r["scene_id"],"applied":bool(r["visual_source"].get("pacing_direction")), "direction":r["visual_source"].get("pacing_direction")} for _,r in selected],"editorially_verified":False}
        if normalized.get("visual_theme"):
            result["visual_theme_review"]={"id":normalized["visual_theme"],"scenes":[r["visual_source"].get("visual_theme") for _,r in selected],"editorially_verified":False}
        if locked:
            result["frame_locked_assembly"] = locked
        if transitions:
            result["transition_review"] = transitions
        if soundtrack:
            result["soundtrack"] = soundtrack
        timeline = [{**r["visual_source"], "duration_seconds":r["duration_seconds"]}
                    for _,r in selected]
        motion = review_export_motion(out / video_name, timeline, quality["duration"], audit_duplicates=True)
        result["duplicate_review"] = motion.pop("duplicate_review", {"status":"unavailable"})
        result["motion_review"] = motion
        try:
            result["audio_audit"] = inspect_audio(out / video_name)
        except Exception:
            result["audio_audit"] = {"status": "unavailable"}
        atomic_json(out / "result.json", result)
        return result
    except Exception:
        shutil.rmtree(out)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("render", "approve", "assemble", "status"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--workspace", type=Path, required=True)
        if name != "approve":
            cmd.add_argument("--plan", type=Path, required=True)
            cmd.add_argument("--resolution", type=int, choices=[360,720,1080], default=360)
        if name in ("render", "approve"):
            cmd.add_argument("--scene-id", required=True)
        if name == "approve":
            cmd.add_argument("--version", required=True)
        if name == "assemble":
            cmd.add_argument("--versions", type=Path, required=True)
            cmd.add_argument("--original-score", action="store_true")
    args = parser.parse_args()
    if args.command == "approve":
        result = approve_clip(args.workspace, args.scene_id, args.version)
    elif args.command == "render":
        result = render_clip(_load(args.plan), args.workspace, args.scene_id, args.resolution)
    elif args.command == "status":
        result = clip_status(_load(args.plan), args.workspace, args.resolution)
    else:
        result = assemble_approved(_load(args.plan), args.workspace, _load(args.versions), args.resolution,
                                   original_score=args.original_score)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

