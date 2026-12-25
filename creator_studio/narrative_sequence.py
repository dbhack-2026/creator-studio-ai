"""Explicit project bookends, literal text treatments and bounded selection."""
import json
import math
import re
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw

OPENING="opening_question_v1"
CLOSING="closing_takeaway_v1"
VARIANTS=(OPENING,CLOSING)
_TAKEAWAY=re.compile(r"^(?:remember\b|in summary\b|the main point\b|(?:the )?key takeaway\b)",re.I)


def cue(scene):
    """A short literal question or explicit closing statement, no invented copy."""
    text=scene["narration"].strip()
    if not (scene.get("media_strategy")=="adaptive" and scene.get("visual_goal")!="compare"
            and not (scene.get("graphic") or {}).get("motion")
            and 4<=len(text.split())<=13 and len(text)<=85):
        return None
    if text.endswith("?") and not any(c in text[:-1] for c in ".!?;"):
        return OPENING
    if _TAKEAWAY.match(text) and not any(c in text.rstrip(".") for c in ".!?;"):
        return CLOSING
    return None


def roles(plan):
    scenes=plan["scenes"]
    if len(scenes)<2:
        return {}
    return {s["scene_id"]:role for s,role in ((scenes[0],OPENING),(scenes[-1],CLOSING)) if cue(s)==role}


def marker(size,role):
    w,h=size
    return (round(w*.12),round(h*.22),round(w*.39),round(h*.25)) if role==OPENING else (
        round(w*.12),round(h*.63),round(w*.88),round(h*.66))


def prepare(text,role,size,font,fit,colors):
    w,h=size; u=min(w,h)
    plate=Image.new("RGBA",(round(w*.76),round(h*.32)))
    fit(ImageDraw.Draw(plate),text,(0,0,plate.width,plate.height),font,
        color=colors["white"],max_size=round(u*(.103 if role==OPENING else .09)),center=True)
    return plate


def draw(image,plate,role,progress,colors):
    w,h=image.size
    d=ImageDraw.Draw(image)
    # The whole question is visible from its opening beat. The closing
    # sentence is only shown at the final narrated beat.
    if role==CLOSING:
        d.rounded_rectangle((round(w*.08),round(h*.25),round(w*.92),round(h*.68)),
                            radius=max(4,min(w,h)//30),fill=colors["outline"])
    bounds=marker(image.size,role)
    d.rectangle((bounds[0],bounds[1],round(bounds[0]+(bounds[2]-bounds[0])*progress),bounds[3]),
                fill=colors["accent"])
    y=round(h*.43-plate.height/2+(1-progress)*min(w,h)*.025)
    image.paste(plate,((w-plate.width)//2,y),plate)


def measure(path,spec,record,seconds):
    from .composition_review import _sample
    from .visual_theme import palette
    from .direction_profile import INTEGRATED
    role=cue(spec["scenes"][0]) if spec.get("direction_profile")==INTEGRATED else None
    if not role or record["visual_source"].get("composition_method")!="kinetic_narration":
        return None
    result={"method":"clean_plate_bookend_marker_v1","role":role,"status":"unavailable",
            "literal_text_verified_by_ocr":False,"engagement_verified":False}
    src=record["visual_source"]
    starts=(src.get("graphic_beat_schedule") or {}).get("starts_seconds")
    clean=Path(path)
    if (not record.get("clean_video_sha256") or not clean.is_file() or clean.is_symlink()
            or not isinstance(starts,list) or len(starts)<2
            or any(type(t) not in (int,float) or not math.isfinite(t) for t in [*starts,seconds])
            or starts[0]!=0 or any(b-a<.65 for a,b in zip(starts,[*starts[1:],seconds]))):
        return result
    start=0. if role==OPENING else starts[-1]
    end=starts[1] if role==OPENING else seconds
    at=min(start+.48,end-.15)
    if at-start<.38:
        return result
    size=(90,160) if spec["format"]=="vertical" else (160,90)
    try:
        frame=_sample(clean,at,size,time.monotonic()+5.)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,TimeoutError):
        return result
    colors=palette(spec.get("visual_theme")); x0,y0,x1,y1=marker(size,role)
    # Inner marker region avoids edge aliasing. Separate bright-text check
    # keeps a marker-only frame from passing.
    crop=frame.crop((x0+1,y0+1,x1,y1))
    count=sum(sum(abs(a-b) for a,b in zip(pixel,colors["accent"]))<=100 for pixel in crop.getdata())
    fraction=count/(crop.width*crop.height)
    w,h=size
    text=frame.crop((round(w*.12),round(h*.28),round(w*.88),round(h*.60)))
    text_pixels=sum(sum(abs(a-b) for a,b in zip(pixel,colors["white"]))<=100 for pixel in text.getdata())
    result.update(status="measured",sample_seconds=round(at,3),marker_fraction=round(fraction,4),
                  text_pixel_count=text_pixels,marker_detected=fraction>=.65 and text_pixels>=12)
    return result


def refine_bookend(plan,root,scene_id,report,resolution,role):
    if not role or not report.get("selected_version"):
        return report
    from .clips import (_checked,_input,_directory,_safe_child,clip_status,render_clip,MAX_VERSIONS,_ID)
    from .clip_quality import evaluate_clip
    from .assembly_direction import _audio_hash,_audio_clock
    from .engine import run
    version=report["selected_version"]
    baseline=next((r for r in reversed(report["reviews"]) if r.get("version")==version),{})
    m=baseline.get("measurements",{}).get("narrative")
    result={**report,"reviews":list(report["reviews"])}
    def finish(status,**fields):
        result["bookend_direction"]={"role":role,"status":status,**fields}
        return result
    if report.get("approved"):
        return finish("approved_preserved")
    if plan.get("stock"):
        return finish("stock_project_review_only")
    if not m or m.get("role")!=role or m.get("status")!="measured" or m["marker_fraction"]>.20:
        return finish("insufficient_or_already_emphasized")
    folder,original=_checked(root,scene_id,version)
    def bound(r,e):
        return (e.get("status")=="review_required" and e.get("measurements",{}).get("audio",{}).get("passes") is True
                and all(e.get(k)==r.get(k) and r.get(k) for k in ("input_sha256","video_sha256","captions_sha256","clean_video_sha256")))
    if not bound(original,baseline):
        return finish("insufficient_bound_evidence")
    _,fingerprint=_input(plan,scene_id,resolution)
    rows=clip_status(plan,root,resolution)[scene_id]
    trials=[r for r in rows if r.get("matches_plan") and r.get("requested_layout_variant")==role]
    def consider(candidate,review,rendered):
        result["reviews"].append(review)
        actual=review.get("measurements",{}).get("narrative",{})
        src=candidate.get("visual_source",{}); prior=original["visual_source"]
        status="candidate_emphasis_not_verified"
        if (bound(candidate,review) and candidate.get("input_sha256")==fingerprint and candidate.get("media_request_fulfilled") is True
                and src.get("layout_variant")==role and src.get("narrative_bookend",{}).get("text")==next(s["narration"] for s in plan["scenes"] if s["scene_id"]==scene_id)
                and actual.get("role")==role and actual.get("marker_detected") is True
                and actual.get("marker_fraction",0)-m["marker_fraction"]>=.45
                and src.get("graphic_labels")==prior.get("graphic_labels")
                and src.get("graphic_beat_schedule")==prior.get("graphic_beat_schedule")):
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
                      baseline_marker_fraction=m["marker_fraction"],candidate_marker_fraction=actual.get("marker_fraction"))
    for trial in trials:
        if trial.get("composition_recovery_from")==version:
            return consider(trial,evaluate_clip(plan,root,scene_id,trial["version"],resolution),False)
    ledger=_safe_child(_directory(_directory(root,"bookend-attempts",_ID),scene_id,_ID),fingerprint,_ID)
    if trials or ledger.exists() or len(rows)>=MAX_VERSIONS:
        return finish("attempt_budget_exhausted")
    try:
        with ledger.open("x",encoding="utf-8") as stream:
            json.dump({"input_sha256":fingerprint,"role":role,"baseline_version":version,"status":"reserved"},stream)
    except FileExistsError:
        return finish("attempt_budget_exhausted")
    try:
        candidate=render_clip(plan,root,scene_id,resolution,composition_recovery_from=version,layout_variant=role)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        return finish("variant_render_failed",error_type=type(exc).__name__)
    result["new_renders"]+=1
    return consider(candidate,candidate["evaluation"],True)


def summarize(plan,rows):
    targets=roles(plan)
    ordered=[]
    for index,row in enumerate(rows):
        target=targets.get(row["scene_id"])
        measured=row.get("narrative_measurement") or {}
        applied=bool(target and row.get("layout_variant")==target and measured.get("role")==target and measured.get("marker_detected"))
        ordered.append({"scene_id":row["scene_id"],"position":"opening" if index==0 else "closing" if index==len(rows)-1 else "body",
                        "explicit_bookend":target,"treatment_measured":applied,
                        "composition_method":row.get("composition_method")})
    return {"ordered_scenes":ordered,"explicit_bookend_count":len(targets),
            "measured_bookend_count":sum(r["treatment_measured"] for r in ordered),
            "engagement_verified":False,"requires_human_review":True}
