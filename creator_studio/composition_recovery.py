"""One immutable repair trial for a measured authored composition defect."""
import json
import subprocess


def refine_composition(plan, root, scene_id, report, resolution):
    from .clips import (_checked,_input,_directory,_safe_child,clip_status,render_clip,MAX_VERSIONS,_ID)
    from .clip_quality import evaluate_clip
    from .assembly_direction import _audio_hash,_audio_clock
    from .engine import run
    version=report.get("selected_version")
    if not version:
        return report
    baseline=next((r for r in reversed(report["reviews"]) if r.get("version")==version),{})
    evidence=baseline.get("measurements",{}).get("composition")
    if not evidence:
        return report
    result={**report,"reviews":list(report["reviews"])}
    def finish(status, **fields):
        result["composition_recovery"]={"status":status,"requires_editorial_review":True,**fields}
        return result
    if report.get("approved"):
        return finish("approved_preserved")
    if evidence.get("status")!="missing_reveal_candidate":
        return finish("no_measured_missing_reveal")
    folder,original=_checked(root,scene_id,version)
    def bound(record,review):
        return (review.get("status")=="review_required"
                and review.get("measurements",{}).get("audio",{}).get("passes") is True
                and all(review.get(k)==record.get(k) and record.get(k)
                        for k in ("input_sha256","video_sha256","captions_sha256","clean_video_sha256")))
    if not bound(original,baseline):
        return finish("insufficient_baseline_evidence")
    _,fingerprint=_input(plan,scene_id,resolution)
    rows=clip_status(plan,root,resolution)[scene_id]
    trials=[r for r in rows if r.get("matches_plan") and r.get("composition_recovery_from")]

    def consider(candidate,review,rendered):
        result["reviews"].append(review)
        status="candidate_reveal_not_recovered"
        measured=review.get("measurements",{}).get("composition",{})
        # Never sacrifice narration/captions or treat a changed plan as recovery.
        if (bound(candidate,review) and candidate.get("input_sha256")==fingerprint
                and measured.get("status")=="all_reveals_detected"
                and measured.get("method")==evidence.get("method")
                and measured.get("expected_count")==evidence.get("expected_count")
                and measured.get("detected_count")==measured.get("expected_count")
                and candidate.get("media_request_fulfilled") is True):
            if candidate["captions_sha256"]!=original["captions_sha256"]:
                status="caption_timing_changed"
            elif abs(review["measurements"]["export"]["duration"]-baseline["measurements"]["export"]["duration"])>.10:
                status="duration_changed"
            else:
                try:
                    other,_=_checked(root,scene_id,candidate["version"])
                    a,b=folder/"final.mp4",other/"final.mp4"
                    if _audio_hash(a,run)==_audio_hash(b,run) and _audio_clock(a,run)==_audio_clock(b,run):
                        result["selected_version"]=candidate["version"]
                        status="improved_rendered" if rendered else "improved_cached"
                    else:
                        status="narration_changed"
                except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                    status="narration_evidence_unavailable"
        return finish(status,baseline_version=version,candidate_version=candidate["version"],
                      baseline_detected=evidence.get("detected_count"),candidate_detected=measured.get("detected_count"),
                      expected_count=evidence.get("expected_count"))

    for trial in trials:
        if trial["composition_recovery_from"]==version:
            return consider(trial,evaluate_clip(plan,root,scene_id,trial["version"],resolution),False)
    ledger=_safe_child(_directory(_directory(root,"composition-attempts",_ID),scene_id,_ID),fingerprint,_ID)
    if trials or ledger.exists() or len(rows)>=MAX_VERSIONS:
        return finish("attempt_budget_exhausted")
    try:
        with ledger.open("x",encoding="utf-8") as stream:
            json.dump({"input_sha256":fingerprint,"baseline_version":version,"status":"reserved"},stream)
    except FileExistsError:
        return finish("attempt_budget_exhausted")
    try:
        candidate=render_clip(plan,root,scene_id,resolution,composition_recovery_from=version)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        return finish("replacement_render_failed",error_type=type(exc).__name__)
    result["new_renders"]+=1
    return consider(candidate,candidate["evaluation"],True)
