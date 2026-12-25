"""Bounded motion-based recovery of already admitted stock clips.

The metric is a localized pixel-change proxy, not subject understanding or
an aesthetic score. A candidate must preserve the narration and captions.
"""
import json
import math
import subprocess

from .limits import cloud_mode

MOTION_RECOVERY = "motion_recovery_v1"


def validate_recovery(value):
    if value is None:
        return None
    if not isinstance(value,str) or value != MOTION_RECOVERY:
        raise ValueError("Unsupported quality recovery profile")
    if cloud_mode():
        raise ValueError("Quality recovery is local-only")
    return value


def motion_fraction(review):
    measurements=review.get("measurements",{})
    motion=measurements.get("motion",{})
    duration=measurements.get("export",{}).get("duration")
    values=[duration,motion.get("candidate_seconds"),motion.get("sampled_seconds")]
    if (motion.get("status")!="sampled" or motion.get("sample_count",0)<4
            or any(type(x) not in (int,float) or not math.isfinite(x) for x in values)):
        return None
    seconds,candidate,sampled=values
    if seconds<2 or not 0<=candidate<=sampled<=seconds+.01 or sampled/seconds<.65:
        return None
    return min(1.,candidate/seconds)


def _asset(record):
    source=record.get("visual_source",{})
    identity=source.get("asset_identity")
    if (source.get("kind")!="stock_footage" or record.get("media_request_fulfilled") is not True
            or (source.get("semantic_evidence") or {}).get("accepted") is not True
            or source.get("secondary_asset_identity") or source.get("authored_cut_seconds")
            or not isinstance(identity,str) or not 0<len(identity)<=2048):
        return None
    return identity


def _clean_review(review):
    return (review.get("status")=="review_required" and not review.get("retry_preferred_visual")
            and review.get("measurements",{}).get("audio",{}).get("passes") is True)


def refine_motion(plan, root, scene_id, report, used, resolution):
    """One replacement render at most per exact scene fingerprint, ever.

    An attempted render is reserved on disk before invoking the renderer;
    failures or interruptions cannot create endless retries.
    """
    from .clips import (_checked,_input,_directory,_safe_child,clip_status,render_clip,
                        MAX_VERSIONS,_ID)
    from .clip_quality import evaluate_clip
    from .engine import run
    from .assembly_direction import _audio_hash,_audio_clock
    if plan.get("quality_profile")!=MOTION_RECOVERY or not plan.get("stock") or not report.get("selected_version"):
        return report
    result={**report,"reviews":list(report["reviews"])}
    def finish(status, **fields):
        result["motion_recovery"]={"status":status,"requires_editorial_review":True,**fields}
        return result

    if report.get("approved"):
        return finish("approved_preserved")
    original_folder,original=_checked(root,scene_id,report["selected_version"])
    original_id=_asset(original)
    if not original_id:
        return finish("not_verified_single_source_footage")
    original_review=next((r for r in report["reviews"] if r.get("version")==original["version"]),None)
    if original_review is None:
        original_review=evaluate_clip(plan,root,scene_id,original["version"],resolution)
        result["reviews"].append(original_review)
    baseline=motion_fraction(original_review)
    if baseline is None or not _clean_review(original_review):
        return finish("insufficient_baseline_evidence")
    if baseline>.15:
        return finish("motion_not_weak",baseline_fraction=round(baseline,4))
    _,fingerprint=_input(plan,scene_id,resolution)
    rows=clip_status(plan,root,resolution)[scene_id]
    exclusions={original_id,*used}

    def compare(candidate, review):
        candidate_id=_asset(candidate)
        gain=motion_fraction(review)
        if not candidate_id or candidate_id in exclusions or not _clean_review(review):
            return "candidate_not_admitted",gain
        if gain is None or gain<.40 or gain-baseline<.25:
            return "insufficient_motion_gain",gain
        # Never trade away the reviewed subtitle timing or narration bytes.
        if candidate["captions_sha256"]!=original["captions_sha256"]:
            return "caption_timing_changed",gain
        if abs(review["measurements"]["export"]["duration"]-original_review["measurements"]["export"]["duration"])>.10:
            return "duration_changed",gain
        try:
            folder,_=_checked(root,scene_id,candidate["version"])
            a,b=original_folder/"final.mp4",folder/"final.mp4"
            if _audio_hash(a,run)!=_audio_hash(b,run) or _audio_clock(a,run)!=_audio_clock(b,run):
                return "narration_changed",gain
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
            return "narration_evidence_unavailable",gain
        return "improved",gain

    def consider(candidate,review,rendered):
        status,gain=compare(candidate,review)
        result["reviews"].append(review)
        if status=="improved":
            result["selected_version"]=candidate["version"]
        return finish("improved_rendered" if rendered and status=="improved" else
                      "improved_cached" if status=="improved" else status,
                      baseline_fraction=round(baseline,4),
                      candidate_fraction=round(gain,4) if gain is not None else None,
                      baseline_version=original["version"],candidate_version=candidate["version"])

    # Re-evaluate the immutable trial on repeat production, even if the
    # ordinary candidate ordering changed. Rejected trials cannot win the
    # normal selector or silently replace an operator-approved version.
    trials=[r for r in rows if r.get("matches_plan") and r.get("quality_recovery_from")]
    for trial in trials:
        if trial["quality_recovery_from"]==original["version"]:
            review=evaluate_clip(plan,root,scene_id,trial["version"],resolution)
            return consider(trial,review,False)
    attempts_dir=_directory(_directory(root,"quality-attempts",_ID),scene_id,_ID)
    # Fingerprints are hex generated internally, and _safe_child rejects links.
    ledger=_safe_child(attempts_dir,fingerprint,_ID)
    if trials or ledger.exists() or len(rows)>=MAX_VERSIONS:
        return finish("attempt_budget_exhausted",baseline_fraction=round(baseline,4))
    # Exclusive creation is the reservation, even if the process exits
    # before the small JSON body has been completely written.
    try:
        with ledger.open("x",encoding="utf-8") as stream:
            json.dump({"input_sha256":fingerprint,"baseline_version":original["version"],
                       "status":"reserved"},stream)
    except FileExistsError:
        return finish("attempt_budget_exhausted",baseline_fraction=round(baseline,4))
    try:
        candidate=render_clip(plan,root,scene_id,resolution,exclude_assets=tuple(sorted(exclusions)),
                              quality_recovery_from=original["version"])
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
        return finish("replacement_render_failed",baseline_fraction=round(baseline,4),
                      error_type=type(exc).__name__)
    result["new_renders"]+=1
    return consider(candidate,candidate["evaluation"],True)
