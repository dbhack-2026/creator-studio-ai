"""One local script-to-preview pipeline using the existing platform components."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .planner import plan_script
from .clip_quality import improve_clip, evaluate_clip
from .clips import assemble_preview, _workspace, _checked, clip_status, render_clip, MAX_VERSIONS
from .engine import atomic_json, validate
from .direction_profile import INTEGRATED
from .assembly_direction import CHAPTER_DIP
from .visual_theme import THEMES
from .pacing_direction import EDITORIAL_BEATS
from .quality_recovery import MOTION_RECOVERY, refine_motion
from .production_profile import EDITORIAL, review as review_production
from . import causal_direction, quantitative_direction, component_direction


def _asset(record):
    identity = record.get("visual_source", {}).get("asset_identity")
    return identity if isinstance(identity, str) and 0 < len(identity) <= 2048 else None


def _asset_ids(record):
    source=record.get("visual_source", {})
    return {v for v in (_asset(record),source.get("secondary_asset_identity"))
            if isinstance(v,str) and 0<len(v)<=2048}


def _diversify(plan, root, scene_id, report, used, resolution):
    """Prefer a distinct source of the same media kind without modifying any clip.

    One extra render per scene/input at most; no automatic approval and no
    fallback downgrade just to improve diversity. Source IDs are not proof
    that decoded content is different; the export duplicate audit remains.
    """
    version = report.get("selected_version")
    if not version or not used:
        return report
    _, current = _checked(root, scene_id, version)
    if not (_asset_ids(current) & used):
        return report
    result = {**report, "asset_continuity": "repeat_retained"}
    if report.get("approved"):
        result["asset_continuity"] = "approved_repeat_preserved"
        return result

    def eligible(row):
        old_source = current["visual_source"]
        new_source = row.get("visual_source", {})
        old_verified = (old_source.get("semantic_evidence") or {}).get("accepted") is True
        new_verified = (new_source.get("semantic_evidence") or {}).get("accepted") is True
        return (row.get("matches_plan", True) and not row.get("quality_recovery_from") and not row.get("composition_recovery_from") and _asset(row) is not None
                and not (_asset_ids(row) & used) and row.get("media_request_fulfilled") is True
                and new_source.get("kind") == old_source.get("kind")
                and (not old_verified or new_verified))

    def selected(row, review, status):
        return {**result, "selected_version": row["version"],
                "reviews": [*result["reviews"], review], "asset_continuity": status}

    rows = clip_status(plan, root, resolution)[scene_id]
    for row in rows:
        if not eligible(row):
            continue
        review = evaluate_clip(plan, root, scene_id, row["version"], resolution)
        if review["status"] == "review_required" and not review.get("retry_preferred_visual"):
            return selected(row, review, "distinct_cached_source")

    # A previous diversity attempt for this exact input consumes the budget
    # even if it failed to find replacement footage. Never loop paid/remote
    # searches or repeatedly generate the same fallback.
    if len(rows) >= MAX_VERSIONS or any(row.get("matches_plan") and row.get("asset_exclusions") for row in rows):
        return result
    row = render_clip(plan, root, scene_id, resolution, exclude_assets=tuple(sorted(used)))
    result["new_renders"] += 1
    review = row["evaluation"]
    if eligible(row) and review["status"] == "review_required" and not review.get("retry_preferred_visual"):
        return selected(row, review, "distinct_rendered_source")
    result["reviews"] = [*result["reviews"], review]
    return result


def review_direction(plan, export):
    """Report intended fallback vs actual selected visual; never quality approval."""
    profile=plan.get("direction_profile")
    rows=[]
    for scene,clip in zip(plan["scenes"],export["clips"]):
        source=clip["visual_source"]
        method=source.get("composition_method")
        if not method or method=="unknown":
            method=source.get("kind") or "unknown"
        chart=quantitative_direction.plan(scene, profile)
        causal=causal_direction.plan(scene, profile)
        graphic=scene.get("graphic") or {}
        if chart is not None:
            expected="animated_quantitative_comparison"
        elif causal is not None:
            expected="animated_conditional_"+causal["mode"]
        elif component_direction.plan(scene,profile) is not None:
            expected="animated_component_breakdown"
        elif graphic.get("render_style")=="studio_3d":
            expected="studio_3d"
        elif graphic.get("motion"):
            expected="schematic_"+graphic["motion"]
        else:
            expected=None
        if source.get("kind")=="stock_footage" and (source.get("semantic_evidence") or {}).get("accepted") is True:
            status="admitted_moving_media"
        elif source.get("kind")=="provided_motion_video":
            status="provided_native_video_review"
        elif source.get("kind")=="provided_original_image":
            status="provided_image_review"
        elif source.get("kind")=="licensed_photo":
            status="contextual_still_review"
        elif expected=="studio_3d":
            status="planned_treatment_rendered" if source.get("schematic_render_actual")=="studio_3d" else "fallback_review"
        elif expected:
            status="planned_treatment_rendered" if method==expected else "fallback_review"
        else:
            status="existing_treatment_review"
        rows.append({"scene_id":scene["scene_id"],"planned_fallback":expected,
                     "actual_method":method,
                     "actual_kind":source.get("kind"),"status":status,
                     "speech_timing":(source.get("narration_asset_evidence") or {}).get("timing_origin")
                                     or (source.get("speech_beat_evidence") or {}).get("method"),
                     "reason": (source.get("causal_direction") or {}).get("reason")
                            or (source.get("quantitative_direction") or {}).get("reason")
                            or (source.get("component_direction") or {}).get("reason")
                            or source.get("schematic_render_reason") or source.get("strategy_reason")})
    return {"profile":profile,"scenes":rows,
            "actual_method_counts":{method:sum(r["actual_method"]==method for r in rows)
                                    for method in sorted({r["actual_method"] for r in rows})},
            "requires_editorial_review":True,"professional_quality_verified":False}


def produce_plan(plan, workspace, resolution=360, *, original_score=False):
    if type(original_score) is not bool:
        raise ValueError("original_score must be a boolean")
    root = _workspace(workspace)
    plan = validate(plan)
    if plan.get("schema_version") != 1:
        raise ValueError("Production requires scene plan v1")
    selected, reports, used = {}, {}, set()
    from .narrative_sequence import roles,refine_bookend
    bookends=roles(plan) if plan.get("production_profile") else {}
    previous=None
    for scene in plan["scenes"]:
        scene_id = scene["scene_id"]
        report = improve_clip(plan, root, scene_id, resolution)
        if plan.get("quality_profile"):
            report = refine_motion(plan,root,scene_id,report,used,resolution)
        if plan.get("production_profile"):
            from .composition_recovery import refine_composition
            report=refine_composition(plan,root,scene_id,report,resolution)
        if plan["stock"]:
            report = _diversify(plan, root, scene_id, report, used, resolution)
        if plan.get("production_profile"):
            from .layout_diversity import refine_layout
            report=refine_bookend(plan,root,scene_id,report,resolution,bookends.get(scene_id))
            report=refine_layout(plan,root,scene_id,report,previous,resolution)
        previous=(scene_id,report) if report.get("selected_version") else None
        reports[scene_id] = report
        if report.get("selected_version"):
            selected[scene_id] = report["selected_version"]
            if plan["stock"]:
                _, record = _checked(root, scene_id, selected[scene_id])
                used.update(_asset_ids(record))
    result = {"status":"blocked", "selected_versions":selected, "scene_reports":reports,
              "new_renders":sum(r["new_renders"] for r in reports.values()),
              "editorially_verified":False, "published":False}
    if len(selected) == len(plan["scenes"]):
        export = assemble_preview(plan, root, selected, resolution, original_score=original_score)
        result.update(status="preview_ready", preview=export,
                      preview_path=f"previews/{export['export_id']}/{export['video']}")
        if plan.get("direction_profile")==INTEGRATED:
            result["direction_review"]=review_direction(plan,export)
    if plan.get("production_profile"):
        caption_path=(root / result["preview_path"]).with_name("captions.srt") if result.get("preview_path") else None
        result["production_review"]=review_production(plan,result,caption_path)
    # The plan and report are for the operator; clips retain independent hashes.
    atomic_json(root / "production-plan.json", plan)
    atomic_json(root / "production-result.json", result)
    return result


def produce_script(title, script, workspace, *, stock=False, tts="espeak",
                   voice="bm_george", format="vertical", resolution=360, original_score=False, direction_profile=None, assembly_style=None, visual_theme=None, pacing_style=None, quality_profile=None, production_profile=None):
    plan = plan_script(title, script, stock=stock, tts=tts, voice=voice, format=format,
                       direction_profile=direction_profile,production_profile=production_profile)
    if assembly_style is not None:
        plan = validate({**plan,"assembly_style":assembly_style})
    if visual_theme is not None:
        plan = validate({**plan,"visual_theme":visual_theme})
    if pacing_style is not None:
        plan = validate({**plan,"pacing_style":pacing_style})
    if quality_profile is not None:
        plan = validate({**plan,"quality_profile":quality_profile})
    return produce_plan(plan, workspace, resolution, original_score=original_score)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True)
    parser.add_argument("--script", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--resolution", type=int, choices=[360,720,1080], default=360)
    parser.add_argument("--tts", choices=["espeak","kokoro"], default="espeak")
    parser.add_argument("--voice", default="bm_george")
    parser.add_argument("--format", choices=["vertical","landscape"], default="vertical")
    parser.add_argument("--stock", action="store_true")
    parser.add_argument("--direction-profile", choices=[INTEGRATED],
                        help="Persist integrated local narration and visual direction in the scene plan")
    parser.add_argument("--production-profile",choices=[EDITORIAL],help="Unified local editorial preview and quality review")
    parser.add_argument("--quality-profile",choices=[MOTION_RECOVERY],help="Bounded verified-footage motion recovery")
    parser.add_argument("--pacing-style",choices=[EDITORIAL_BEATS],help="Narrated context/detail/question/takeaway emphasis")
    parser.add_argument("--visual-theme",choices=list(THEMES),help="Shared editorial colors and caption styling")
    parser.add_argument("--assembly-style",choices=[CHAPTER_DIP],help="Preview caption-safe chapter transitions")
    parser.add_argument("--original-score", action="store_true", help="Mix a continuous original score after clip assembly")
    args = parser.parse_args()
    with args.script.open("r", encoding="utf-8") as f:
        script = f.read(9001)
    result = produce_script(args.title, script, args.workspace, stock=args.stock,
                            tts=args.tts, voice=args.voice, format=args.format,
                            resolution=args.resolution, original_score=args.original_score,
                            direction_profile=args.direction_profile,assembly_style=args.assembly_style,visual_theme=args.visual_theme,pacing_style=args.pacing_style,quality_profile=args.quality_profile,production_profile=args.production_profile)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["status"] != "preview_ready":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
