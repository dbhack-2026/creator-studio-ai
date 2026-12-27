"""Versioned local production bundle and selected-export execution receipt."""
import re
from pathlib import Path

from .limits import cloud_mode
from .direction_profile import INTEGRATED
from .assembly_direction import CHAPTER_DIP
from .pacing_direction import EDITORIAL_BEATS
from .quality_recovery import MOTION_RECOVERY

EDITORIAL = "editorial_v1"
DEFAULTS = {
    "direction_profile": INTEGRATED,
    "visual_theme": "midnight_teal",
    "pacing_style": EDITORIAL_BEATS,
    "quality_profile": MOTION_RECOVERY,
    "assembly_style": CHAPTER_DIP,
}


def expand(plan):
    """Resolve a bundle before planning/validation; never turn on stock or TTS."""
    profile=plan.get("production_profile")
    if profile is None:
        return plan
    if not isinstance(profile,str) or profile!=EDITORIAL:
        raise ValueError("Unsupported production profile")
    if cloud_mode():
        raise ValueError("Production profiles are local-only")
    return {**DEFAULTS, **{k:v for k,v in plan.items() if k not in DEFAULTS or v is not None}}


def caption_content_matches(plan, path):
    """Compare actual emitted SRT to sanitized script, ignoring line wrapping.

    This checks literal content loss/reordering, not timing or glyph pixels.
    """
    from .caption_audit import MAX_SRT_BYTES
    from .storycraft import caption_text
    try:
        with Path(path).open("rb") as stream:
            data=stream.read(MAX_SRT_BYTES+1)
        if not data or len(data)>MAX_SRT_BYTES:
            return False
        parts=[]
        for block in re.split(r"\n\s*\n",data.decode("utf-8").replace("\r\n","\n").strip()):
            lines=block.splitlines()
            if len(lines)<3 or not lines[0].isdigit() or " --> " not in lines[1]:
                return False
            parts.extend(lines[2:])
        expected=caption_text(" ".join(s["narration"] for s in plan["scenes"]).split())
        strip=lambda value: "".join(value.split())
        return strip(" ".join(parts))==strip(expected)
    except (OSError,ValueError,UnicodeError):
        return False


def review(plan, result, captions=None):
    """Selected-version evidence, not scores for rejected render attempts."""
    from .editorial import assess_presentation
    selected=result["selected_versions"]
    reports=result["scene_reports"]
    export=result.get("preview")
    clips={c["scene_id"]:c for c in (export or {}).get("clips",[])}
    boundaries={b["to_scene"]:b for b in ((export or {}).get("transition_review") or {}).get("boundaries",[])}
    technical=[]
    editorial=[]
    rows=[]
    for scene in plan["scenes"]:
        sid=scene["scene_id"]
        version=selected.get(sid)
        report=reports.get(sid,{})
        clip=clips.get(sid,{})
        source=clip.get("visual_source",{})
        # Verify review bindings to the actual selected version and immutable
        # file hashes; discarded alternatives must not dominate the receipt.
        evidence=next((r for r in reversed(report.get("reviews",[]))
                       if r.get("version")==version and clip
                       and all(r.get(k)==clip.get(k) for k in
                               ("input_sha256","video_sha256","captions_sha256"))
                       and (not any(k in r.get("measurements",{}) for k in ("composition","layout","narrative")) or
                            r.get("clean_video_sha256")==clip.get("clean_video_sha256"))),None)
        if not version:
            technical.append({"scene_id":sid,"code":"no_selected_clip"})
        elif export and (clip.get("version")!=version or not evidence or evidence.get("status")!="review_required"):
            technical.append({"scene_id":sid,"code":"selected_clip_review_missing_or_failed"})
        elif evidence:
            editorial.extend({"scene_id":sid,"code":i["code"]} for i in evidence.get("issues",[])
                             if i["severity"]=="review")
        component_evidence=source.get("component_direction")
        if component_evidence and component_evidence.get("applied") is not True:
            editorial.append({"scene_id":sid,"code":"component_breakdown_fallback"})
        narration=source.get("narration_asset_evidence") or {}
        composition_recovery=report.get("composition_recovery") or {}
        composition_measurement=(evidence or {}).get("measurements",{}).get("composition")
        motion_recovery=report.get("motion_recovery") or {}
        recovery_selected=motion_recovery.get("candidate_version")==version and bool(version) and motion_recovery.get("status","").startswith("improved_")
        rows.append({"scene_id":sid,"selected_version":version,
                     "clip_review_status":evidence.get("status") if evidence else None,
                     "narration_engine":source.get("narration_engine"),
                     "narration_timing":narration.get("timing_origin") or (source.get("speech_beat_evidence") or {}).get("method"),
                     "visual_kind":source.get("kind"),"composition_method":source.get("composition_method"),
                     "provided_visual":source.get("provided_visual"),
                     "provided_video":source.get("provided_video"),
                     "cinematic_scene":source.get("cinematic_scene"),
                     "theme_evidence":source.get("visual_theme"),
                     "component_direction":component_evidence,
                     "composition_measurement":composition_measurement,
                     "composition_recovery":composition_recovery,
                     "layout_measurement":(evidence or {}).get("measurements",{}).get("layout"),
                     "layout_recovery":report.get("layout_recovery"),
                     "layout_variant":source.get("layout_variant"),
                     "narrative_measurement":(evidence or {}).get("measurements",{}).get("narrative"),
                     "bookend_direction":report.get("bookend_direction"),
                     "pacing_applied":bool(source.get("pacing_direction")),
                     "motion_recovery_status":motion_recovery.get("status"),
                     "recovered_version_selected":recovery_selected,
                     "incoming_transition":boundaries.get(sid),
                     "new_renders":report.get("new_renders",0)})
    from .layout_diversity import summarize
    layout_review=summarize(rows)
    if layout_review["similar_pair_count"]:
        editorial.append({"code":"similar_generic_framing_candidates"})
    from .narrative_sequence import summarize as summarize_narrative
    narrative_review=summarize_narrative(plan,rows)
    for entry in narrative_review["ordered_scenes"]:
        if entry["explicit_bookend"] and not entry["treatment_measured"]:
            editorial.append({"scene_id":entry["scene_id"],"code":"explicit_bookend_emphasis_review_required"})
    coverage=None
    presentation=None
    if export:
        audit=export.get("caption_audit",{})
        coverage=caption_content_matches(plan,captions) if captions is not None else False
        if not coverage:
            technical.append({"code":"caption_content_mismatch_or_unavailable"})
        if audit.get("status")!="measured" or audit.get("overlap_count") or audit.get("out_of_bounds_count"):
            technical.append({"code":"caption_timeline_attention"})
        if any(audit.get(k,0)>0 for k in ("short_cue_count","over_speed_count","over_line_count")):
            editorial.append({"code":"caption_readability_proxy_attention"})
        if (export.get("audio_audit") or {}).get("passes") is not True:
            technical.append({"code":"export_audio_mastering_attention"})
        repeat_count=(export.get("duplicate_review") or {}).get("repeat_candidate_count")
        if type(repeat_count) is int and repeat_count>0:
            editorial.append({"code":"duplicate_visual_candidates"})
        elif repeat_count is None and len(export.get("clips",[]))>1:
            editorial.append({"code":"duplicate_visual_evidence_unavailable"})
        timeline=[{**c.get("visual_source",{}),"duration_seconds":c.get("duration_seconds")}
                  for c in export["clips"]]
        engines={s.get("narration_engine") or "unknown" for s in timeline}
        engine=next(iter(engines)) if len(engines)==1 else "mixed"
        presentation=assess_presentation(timeline,narration_engine=engine,frame_motion=export.get("motion_review"))
        editorial.extend({"code":c,"source":"presentation_proxy"} for c in presentation.get("blockers",[]))
    status=("incomplete" if not export else "technical_attention_required" if technical else "editorial_review_required")
    return {"profile":plan["production_profile"],"resolved_settings":{k:plan.get(k) for k in DEFAULTS},
            "stock_opt_in":plan["stock"],"requested_tts":plan["tts"],
            "status":status,"selected_scenes":rows,"technical_findings":technical,
            "editorial_findings":editorial,"caption_content_matches_script":coverage,
            "presentation_proxy":presentation,"layout_review":layout_review,"narrative_review":narrative_review,"requires_human_review":True,
            "professional_quality_verified":False,"release_ready":False,"automatic_approval":False}
