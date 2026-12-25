"""Local generic-graphic framing audit and one immutable variation trial."""
import json
import math
import subprocess
import time
from pathlib import Path

VARIANT="asymmetric_statement_v1"
METHOD="clean_plate_text_focal_centroid_v1"


def measure(path,spec,record,seconds):
    from .direction_profile import INTEGRATED
    from .composition_review import _sample
    from .visual_theme import palette
    source=record["visual_source"]
    if (spec.get("direction_profile")!=INTEGRATED or source.get("composition_method")!="kinetic_narration"
            or source.get("kind")!="original_motion_graphic" or source.get("pacing_direction")):
        return None
    result={"method":METHOD,"status":"unavailable",
            "layout":source.get("layout_variant") or "centered_statement",
            "artistic_quality_verified":False,"label_readability_verified":False}
    starts=(source.get("graphic_beat_schedule") or {}).get("starts_seconds")
    clean=Path(path)
    if (not record.get("clean_video_sha256") or not clean.is_file() or clean.is_symlink()
            or not isinstance(starts,list) or len(starts)<2
            or any(type(t) not in (int,float) or not math.isfinite(t) for t in [*starts,seconds])
            or starts[0]!=0 or not .65<=starts[1]<seconds):
        return result
    at=min(.65,starts[1]-.15)
    size=(90,160) if spec["format"]=="vertical" else (160,90)
    try:
        frame=_sample(clean,at,size,time.monotonic()+5.)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,TimeoutError):
        return result
    white=palette(spec.get("visual_theme"))["white"]
    w,h=size
    # Exclude header, bottom captions, accent bars and darker panel fill.
    points=[x for y in range(round(h*.22),round(h*.60)) for x in range(round(w*.06),round(w*.94))
            if sum(abs(a-b) for a,b in zip(frame.getpixel((x,y)),white))<=100]
    if len(points)<10:
        return result
    result.update(status="measured",sample_seconds=round(at,3),text_pixel_count=len(points),
                  focal_x=round(sum(points)/len(points)/w,4))
    return result


def _evidence(report):
    v=report.get("selected_version")
    return next((r for r in reversed(report.get("reviews",[])) if r.get("version")==v),{})


def refine_layout(plan,root,scene_id,report,previous,resolution):
    """Only vary repeated centered generic layouts, never approved or stock scenes."""
    if not previous or not report.get("selected_version"):
        return report
    from .clips import (_checked,_input,_directory,_safe_child,clip_status,render_clip,MAX_VERSIONS,_ID)
    from .clip_quality import evaluate_clip
    from .assembly_direction import _audio_hash,_audio_clock
    from .engine import run
    prev_id,prev_report=previous
    old=_evidence(prev_report);base=_evidence(report)
    left=old.get("measurements",{}).get("layout")
    right=base.get("measurements",{}).get("layout")
    if not left or not right:
        return report
    result={**report,"reviews":list(report["reviews"])}
    def finish(status,**fields):
        result["layout_recovery"]={"status":status,"previous_scene":prev_id,**fields}
        return result
    if left.get("status")!="measured" or right.get("status")!="measured":
        return finish("insufficient_framing_evidence")
    baseline_gap=abs(left["focal_x"]-right["focal_x"])
    if left["layout"]!="centered_statement" or right["layout"]!="centered_statement" or baseline_gap>.09:
        return finish("no_measured_centered_repeat",baseline_gap=round(baseline_gap,4))
    if report.get("approved"):
        return finish("approved_repeat_preserved",baseline_gap=round(baseline_gap,4))
    if plan.get("stock"):
        return finish("stock_project_review_only",baseline_gap=round(baseline_gap,4))
    version=report["selected_version"]
    folder,original=_checked(root,scene_id,version)
    _,prior=_checked(root,prev_id,prev_report["selected_version"])
    def bound(r,e):
        return (e.get("status")=="review_required" and e.get("measurements",{}).get("audio",{}).get("passes") is True
                and all(e.get(k)==r.get(k) and r.get(k) for k in
                        ("input_sha256","video_sha256","captions_sha256","clean_video_sha256")))
    if not bound(original,base) or not bound(prior,old):
        return finish("insufficient_bound_evidence")
    _,fingerprint=_input(plan,scene_id,resolution)
    rows=clip_status(plan,root,resolution)[scene_id]
    trials=[r for r in rows if r.get("matches_plan") and r.get("requested_layout_variant")==VARIANT]
    def consider(candidate,review,rendered):
        result["reviews"].append(review)
        m=review.get("measurements",{}).get("layout",{})
        gap=abs(left["focal_x"]-m["focal_x"]) if m.get("status")=="measured" else None
        status="insufficient_framing_gain"
        src=candidate.get("visual_source",{}); original_src=original["visual_source"]
        if (bound(candidate,review) and candidate.get("input_sha256")==fingerprint and candidate.get("media_request_fulfilled") is True
                and src.get("layout_variant")==VARIANT and m.get("layout")==VARIANT and gap is not None
                and gap>=.12 and gap-baseline_gap>=.08 and right["focal_x"]-m["focal_x"]>=.08
                and src.get("graphic_labels")==original_src.get("graphic_labels")
                and src.get("graphic_beat_schedule")==original_src.get("graphic_beat_schedule")):
            if candidate["captions_sha256"]!=original["captions_sha256"]:
                status="caption_timing_changed"
            elif abs(review["measurements"]["export"]["duration"]-base["measurements"]["export"]["duration"])>.10:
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
                except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
                    status="narration_evidence_unavailable"
        return finish(status,baseline_version=version,candidate_version=candidate["version"],
                      baseline_gap=round(baseline_gap,4),candidate_gap=round(gap,4) if gap is not None else None)
    for trial in trials:
        if trial.get("composition_recovery_from")==version:
            return consider(trial,evaluate_clip(plan,root,scene_id,trial["version"],resolution),False)
    ledger=_safe_child(_directory(_directory(root,"layout-attempts",_ID),scene_id,_ID),fingerprint,_ID)
    if trials or ledger.exists() or len(rows)>=MAX_VERSIONS:
        return finish("attempt_budget_exhausted")
    try:
        with ledger.open("x",encoding="utf-8") as stream:
            json.dump({"input_sha256":fingerprint,"baseline_version":version,"status":"reserved"},stream)
    except FileExistsError:
        return finish("attempt_budget_exhausted")
    try:
        candidate=render_clip(plan,root,scene_id,resolution,composition_recovery_from=version,layout_variant=VARIANT)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        return finish("variant_render_failed",error_type=type(exc).__name__)
    result["new_renders"]+=1
    return consider(candidate,candidate["evaluation"],True)


def summarize(rows):
    pairs=[]
    for a,b in zip(rows,rows[1:]):
        left,right=a.get("layout_measurement"),b.get("layout_measurement")
        if not left or not right:
            continue
        if left.get("status")!="measured" or right.get("status")!="measured":
            pairs.append({"from_scene":a["scene_id"],"to_scene":b["scene_id"],"status":"unavailable"})
            continue
        gap=abs(left["focal_x"]-right["focal_x"])
        pairs.append({"from_scene":a["scene_id"],"to_scene":b["scene_id"],"focal_gap":round(gap,4),
                      "status":"similar_framing_candidate" if gap<=.09 else "different_framing_candidate"})
    return {"method":METHOD,"adjacent_generic_pairs":pairs,
            "similar_pair_count":sum(p["status"]=="similar_framing_candidate" for p in pairs),
            "requires_human_review":True,"artistic_quality_verified":False}
