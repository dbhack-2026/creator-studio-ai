"""Bounded, topic-independent editorial diagnostics; not semantic certification."""
from collections import Counter
import re

def tokens(value):
    return set(re.findall(r"[^\W_]+", value.casefold())) - {"a","an","the","of","in","on","and","with","for","to"}

def review_shots(shots):
    """Review declared shot subjects and identities, never infer pixel content."""
    findings = []
    seen = Counter()
    for i, shot in enumerate(shots):
        expected = tokens(shot.get("query") or "")
        observed = tokens(shot.get("asset_subject") or "")
        identity = shot.get("asset_identity")
        if identity:
            seen[identity] += 1
            if seen[identity] > 1:
                findings.append({"scene_index": i, "code": "repeated_asset"})
        if expected and not observed:
            findings.append({"scene_index": i, "code": "subject_unverified"})
        elif expected and not expected <= observed:
            findings.append({"scene_index": i, "code": "subject_metadata_mismatch"})
    # Composition metadata is optional; absence is not evidence of variety.
    compositions = [shot.get("composition_id") for shot in shots]
    declared = sum(bool(c) for c in compositions)
    for i in range(1, len(compositions)):
        if compositions[i] and compositions[i] == compositions[i-1]:
            findings.append({"scene_index": i, "code": "adjacent_composition_repeat"})
    unique = len({c for c in compositions if c})
    external = [s for s in shots if s.get("kind") in ("licensed_photo", "stock_footage")]
    verified = sum((s.get("semantic_evidence") or {}).get("accepted") is True for s in external)
    return {"verified_external_shots": verified, "external_shots": len(external),
            "verified_external_coverage": verified / len(shots) if shots else 0.0,
            "method": "metadata_only", "findings": findings,
            "composition_coverage": declared / len(shots) if shots else 0.0,
            "composition_diversity": unique / declared if declared else None,
            "requires_human_review": True, "semantic_verified": False}


def assess_presentation(shots, *, narration_engine, frame_motion=None, continuity=None):
    """Measured screen-time policy, not pixel or voice-naturalness certification."""
    import math
    durations = [s.get("duration_seconds") for s in shots]
    if not durations or any(not isinstance(d,(float,int)) or isinstance(d,bool) or not math.isfinite(d) or d <= 0 for d in durations):
        return {"status":"insufficient_evidence","blockers":["missing_measured_shot_durations"],"requires_human_review":True}
    total = sum(durations)
    slide_kinds = {"original_motion_graphic","editorial_illustration"}
    slide_seconds = sum(d for s,d in zip(shots,durations) if s.get("kind") in slide_kinds)
    motion_seconds = sum(d for s,d in zip(shots,durations) if (s.get("kind")=="stock_footage" and
                         (s.get("semantic_evidence") or {}).get("accepted") is True)
                         or (s.get("kind")=="original_3d" and s.get("animated_3d") is True))
    supplied_motion_seconds = sum(d for s,d in zip(shots,durations) if s.get("kind") == "provided_motion_video"
                                   and (s.get("provided_video") or {}).get("looped") is False)
    longest = max(durations)
    blockers = []
    if narration_engine in ("recorded", "mixed"):
        blockers.append("recorded_voice_unreviewed")
    if narration_engine not in ("kokoro", "recorded", "mixed") or any(s.get("narration_engine") == "espeak" for s in shots):
        blockers.append("non_neural_preview_voice")
    if slide_seconds / total > .10:
        blockers.append("standalone_slide_dominance")
    if supplied_motion_seconds:
        blockers.append("provided_video_naturalness_and_rights_unreviewed")
    if (motion_seconds + supplied_motion_seconds) / total < .60:
        blockers.append("insufficient_verified_footage_or_animated_3d")
    # A declared media type alone cannot establish a candidate. Keep the proxy
    # separately for baseline comparisons; require sampled residual evidence.
    fraction = (frame_motion or {}).get("candidate_screen_fraction")
    if (frame_motion or {}).get("status") != "sampled" or not isinstance(fraction,(float,int)) or isinstance(fraction,bool) or not math.isfinite(fraction) or not 0 <= fraction <= 1:
        blockers.append("missing_independent_frame_motion_evidence")
    elif fraction < .60:
        blockers.append("insufficient_localized_frame_motion_candidate")
    if longest > 8:
        blockers.append("long_uninterrupted_shot")
    if continuity is not None and any(s.get("kind")=="original_3d" and s.get("animated_3d") is True for s in shots):
        if continuity.get("status") != "sampled":
            blockers.append("missing_original_motion_continuity_evidence")
        elif (continuity.get("jump_count") or 0)>0:
            # Candidate discontinuities need review; this is not proof of loops.
            blockers.append("original_motion_continuity_review_required")
    return {"status":"needs_editorial_work" if blockers else "candidate_pending_human_review",
            "blockers":blockers,"requires_human_review":True,"method":"measured_segment_durations_declared_media_and_optional_decoded_frame_residual",
            "frame_motion_candidate_fraction":fraction,"purposeful_motion_verified":False,
            "provided_motion_screen_fraction":round(supplied_motion_seconds/total,4),
            "duration_seconds":round(total,3),"slide_screen_fraction":round(slide_seconds/total,4),
            "motion_screen_fraction":round(motion_seconds/total,4),"declared_motion_screen_fraction":round(motion_seconds/total,4),"longest_shot_seconds":round(longest,3)}


def require_preview_visual_milestone(report, *, internet_first=False):
    """Gate an internal preview, not publication or human editorial approval.

    External footage is optional in the standard preview. A caller explicitly
    asking for an internet-first editorial candidate retains the stricter
    real-world-media requirement. Rights and semantic admission are unchanged.
    """
    import math
    shots = report["visual_sources"]
    realistic = sum(s.get("kind") in ("licensed_photo", "stock_footage") for s in shots)
    studio = sum(s.get("kind") == "original_3d" for s in shots)
    if not all((s.get("semantic_evidence") or {}).get("accepted") is True
               for s in shots if s.get("kind") in ("licensed_photo", "stock_footage")):
        raise ValueError("Unverified external media")
    if len(shots) < 10:
        raise ValueError("Insufficient shot variety")
    if (realistic + studio) * 5 < len(shots) * 3:
        raise ValueError("Hybrid preview requires 60% photographic or original 3D coverage")
    if internet_first:
        if (report.get("presentation_review") or {}).get("status") != "candidate_pending_human_review":
            raise ValueError("Presentation screen-time gate failed")
        if realistic * 2 <= len(shots):
            raise ValueError("Editorial candidate requires majority verified real-world media")
    else:
        motion = report.get("frame_motion_review") or {}
        seconds = motion.get("candidate_seconds")
        if (motion.get("status") != "sampled" or not isinstance(seconds, (float, int))
                or isinstance(seconds, bool) or not math.isfinite(seconds) or seconds < 7):
            raise ValueError("No material decoded motion gain")

