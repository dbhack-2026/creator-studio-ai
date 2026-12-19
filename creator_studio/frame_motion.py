"""Bounded independent pixel-motion diagnostics for local rendered MP4s.

Translation/scale registration is a conservative heuristic, not optical-flow,
object tracking, or proof of purposeful subject movement. Nothing is uploaded.
"""
import math
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat, ImageFilter
from .duplicate_review import fingerprints, assess_duplicates

SIZE = (96, 96)
FRAME_BYTES = SIZE[0] * SIZE[1]
MAX_FRAMES = 12
MAX_SHOTS = 30


def _body(frame):
    # Exclude caption and annotation bands, and edges exposed by camera motion.
    return frame.crop((14, 26, 82, 70))


def _difference(left, right):
    return ImageChops.difference(_body(left), _body(right))


def _shift(frame, scale, dx, dy):
    cx, cy = SIZE[0]/2, SIZE[1]/2
    return frame.transform(SIZE, Image.Transform.AFFINE,
                           (scale, 0, cx*(1-scale)+dx, 0, scale, cy*(1-scale)+dy),
                           resample=Image.Resampling.BILINEAR)


def _mean(delta):
    return ImageStat.Stat(delta).mean[0]


def compare_frames(left, right):
    """Classify residual after approximate camera registration; cuts are not motion."""
    left=left.filter(ImageFilter.GaussianBlur(.8))
    right=right.filter(ImageFilter.GaussianBlur(.8))
    raw = _mean(_difference(left, right))
    if raw < 1.8:
        return {"kind":"static", "raw_mad":round(raw,3), "residual_mad":round(raw,3)}
    best = (raw, 1., 0, 0)
    # Small search at 96px, bounded regardless of source resolution.
    for scale in (.88,.94,1.,1.06,1.12):
        for dx in (-8,-4,0,4,8):
            for dy in (-8,-4,0,4,8):
                value = _mean(_difference(left, _shift(right,scale,dx,dy)))
                if value < best[0]:
                    best = (value,scale,dx,dy)
    _, scale, dx, dy = best
    for s in (scale-.02,scale,scale+.02):
        for x in (dx-2,dx,dx+2):
            for y in (dy-2,dy,dy+2):
                value = _mean(_difference(left, _shift(right,s,x,y)))
                if value < best[0]:
                    best = (value,s,x,y)
    _, scale, dx, dy = best
    for s in (scale-.01,scale,scale+.01):
        for x in (dx-1,dx-.5,dx,dx+.5,dx+1):
            for y in (dy-1,dy-.5,dy,dy+.5,dy+1):
                value = _mean(_difference(left,_shift(right,s,x,y)))
                if value < best[0]:
                    best = (value,s,x,y)
    residual, scale, dx, dy = best
    delta = _difference(left,_shift(right,scale,dx,dy))
    hist = delta.histogram()
    changed = sum(hist[18:])/sum(hist)
    if residual < 3.5 or changed < .025:
        kind = "camera_or_static"
    elif changed > .55 or residual > 30:
        kind = "global_change_or_cut"
    else:
        kind = "localized_change_candidate"
    return {"kind":kind, "raw_mad":round(raw,3), "residual_mad":round(residual,3),
            "changed_fraction":round(changed,4)}


def sample_shot(video, start, duration, *, deadline=None, output_size=None, crop_anchor=.5, collect_duplicates=False, authored_cut_seconds=None):
    """Decode <=12 small gray samples from the actual final export."""
    if duration <= .8:
        return {"status":"insufficient_duration","sample_count":0,"candidate_seconds":0.0}
    if authored_cut_seconds is not None and (isinstance(authored_cut_seconds,bool) or
            not isinstance(authored_cut_seconds,(float,int)) or not 0<authored_cut_seconds<duration):
        return {"status":"invalid_authored_cut","sample_count":0,"candidate_seconds":0.0}
    edge = min(.12, duration*.05)
    span = duration-2*edge
    fps = min(2., (MAX_FRAMES-1)/span)
    # A seek/timestamp cadence approximates sample intervals. Do not credit
    # unsampled duration or a cut between different declared shots.
    crop=""
    if output_size is not None:
        w,h=output_size
        # Center crop matching the actual edit before resizing the sample.
        # The numeric ratio is generated internally, never user filter text.
        ratio=w/h
        if crop_anchor not in (0., .5, 1.) or isinstance(crop_anchor,bool):
            raise ValueError("Unsupported horizontal frame composition")
        crop=f"crop=w='min(iw,ih*{ratio:.8f})':h='min(ih,iw/{ratio:.8f})':x='(iw-ow)*{crop_anchor:.1f}':y='(ih-oh)/2',"
    cmd = ["ffmpeg","-nostdin","-v","error","-threads","1","-ss",f"{start+edge:.6f}",
           "-i",str(video),"-t",f"{span:.6f}","-an","-sn","-dn","-filter_threads","1",
           "-vf",f"fps={fps:.8f},{crop}scale={SIZE[0]}:{SIZE[1]}:flags=area,format=gray",
           "-frames:v",str(MAX_FRAMES),"-c:v","rawvideo","-threads","1","-f","rawvideo","pipe:1"]
    try:
        remaining = 20 if deadline is None else min(20, deadline-time.monotonic())
        if remaining <= 0:
            return {"status":"budget_exhausted","sample_count":0,"candidate_seconds":0.0}
        output = subprocess.run(cmd,check=True,capture_output=True,timeout=remaining).stdout
    except (OSError,subprocess.SubprocessError):
        return {"status":"decode_failed","sample_count":0,"candidate_seconds":0.0}
    if len(output)%FRAME_BYTES or len(output)>MAX_FRAMES*FRAME_BYTES:
        return {"status":"invalid_samples","sample_count":0,"candidate_seconds":0.0}
    frames=[Image.frombytes("L",SIZE,output[i:i+FRAME_BYTES]) for i in range(0,len(output),FRAME_BYTES)]
    if len(frames)<2:
        return {"status":"insufficient_samples","sample_count":len(frames),"candidate_seconds":0.0}
    pairs=[]
    cut_guard_pairs=0
    for i,(a,b) in enumerate(zip(frames,frames[1:])):
        if deadline is not None and time.monotonic() >= deadline:
            return {"status":"budget_exhausted","sample_count":len(frames),"candidate_seconds":0.0}
        # Cadence/seek rounding is approximate. Exclude the containing pair
        # and neighboring pairs within a full sample interval of the cut.
        # No motion credit for any of those, even if pixels changed greatly.
        if authored_cut_seconds is not None and abs(authored_cut_seconds-(edge+(i+.5)/fps))<=1.5/fps:
            pairs.append({"kind":"authored_cut_guard"})
            cut_guard_pairs+=1
        else:
            pairs.append(compare_frames(a,b))
    # A single transition/reveal is not sustained motion. Require >=2 adjacent
    # candidate intervals; never credit a whole shot from one active interval.
    active=[p["kind"]=="localized_change_candidate" for p in pairs]
    sustained=sum(value and ((i>0 and active[i-1]) or (i+1<len(active) and active[i+1]))
                  for i,value in enumerate(active))
    return {"status":"sampled","sample_count":len(frames),"interval_seconds":round(1/fps,4),
            "sampled_seconds":round(min(span,len(pairs)/fps),4),
            "candidate_seconds":round(min(span,sustained/fps),4),"pairs":pairs,
            **({"authored_cut_guard_pairs":cut_guard_pairs} if authored_cut_seconds is not None else {}),
            **({"_duplicate_frames":fingerprints(frames)} if collect_duplicates else {})}


def review_export_motion(video, shots, export_duration, *, audit_duplicates=False):
    """Audit actual export with measured segment boundaries; keep denominator fixed."""
    durations=[s.get("duration_seconds") for s in shots]
    if (not 1 <= len(shots) <= MAX_SHOTS or not isinstance(export_duration,(float,int))
            or not math.isfinite(export_duration) or export_duration<=0 or export_duration>600
            or any(not isinstance(d,(float,int)) or isinstance(d,bool) or not math.isfinite(d) or d<=0 for d in durations)
            or abs(sum(durations)-export_duration) > max(.25,.03*export_duration)):
        return {"status":"insufficient_timeline_evidence","candidate_screen_fraction":None,
                "requires_human_review":True}
    if not Path(video).is_file():
        return {"status":"export_unavailable","candidate_screen_fraction":None,"requires_human_review":True}
    deadline=time.monotonic()+45
    cursor=0.
    records=[]
    duplicate_samples={}
    candidate=0.
    explainer_candidate=0.
    explainer_sampled=0.
    sampled=0.
    for i,(shot,duration) in enumerate(zip(shots,durations)):
        # Preserve provenance eligibility, but NEVER use type as proof of motion.
        eligible=(shot.get("kind")=="original_3d" and shot.get("animated_3d") is True
            or shot.get("kind")=="stock_footage" and (shot.get("semantic_evidence") or {}).get("accepted") is True)
        actual=min(duration,max(0.,export_duration-cursor))
        evidence=sample_shot(video,cursor,actual,deadline=deadline,collect_duplicates=audit_duplicates,
                             authored_cut_seconds=shot.get("authored_cut_seconds"))
        if audit_duplicates:
            duplicate_samples[i]=evidence.pop("_duplicate_frames",[])
        sampled+=evidence.get("sampled_seconds",0.)
        if eligible:
            candidate+=evidence["candidate_seconds"]
        if shot.get("kind")=="original_animated_explainer":
            explainer_candidate+=evidence["candidate_seconds"]
            explainer_sampled+=evidence.get("sampled_seconds",0.)
        records.append({"scene_index":i,"duration_seconds":duration,"provenance_eligible":eligible,**evidence})
        cursor+=duration
    return {"status":("sampled" if all(s["status"]=="sampled" for s in records) else "partial_evidence") if sampled>0 else "insufficient_pixel_evidence",
            "method":"decoded_final_export_gray_translation_scale_residual_v1",
            "candidate_screen_fraction":round(min(1.,candidate/export_duration),4),
            "sampled_screen_fraction":round(min(1.,sampled/export_duration),4),
            "candidate_seconds":round(candidate,3),"export_duration_seconds":export_duration,
            **({"explainer_candidate_seconds":round(explainer_candidate,3),"explainer_sampled_seconds":round(explainer_sampled,3)} if any(s.get("kind")=="original_animated_explainer" for s in shots) else {}),
            "shots":records,"requires_human_review":True,"purposeful_motion_verified":False,
            **({"duplicate_review":assess_duplicates(duplicate_samples,len(shots))} if audit_duplicates else {})}

