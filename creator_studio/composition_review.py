"""Independent bounded clean-plate checks of supported declared compositions."""
import math
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat
from .component_direction import component_boxes, plan

METHOD = "clean_plate_component_reveal_v1"


def _sample(path, at, size, deadline):
    w,h=size
    remaining=deadline-time.monotonic()
    if remaining<=0:
        raise TimeoutError("Composition sample budget exhausted")
    raw=subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-threads","1",
                        "-ss",f"{at:.6f}","-i",str(path),"-an","-sn","-dn",
                        "-frames:v","1","-filter_threads","1",
                        "-vf",f"scale={w}:{h}:flags=area,format=rgb24",
                        "-c:v","rawvideo","-threads","1","-f","rawvideo","pipe:1"],
                       check=True,capture_output=True,timeout=min(5.,remaining)).stdout
    if len(raw)!=w*h*3:
        raise ValueError("Missing decoded frame")
    return Image.frombytes("RGB",size,raw)


def _assess_components(path, spec, record, seconds):
    """Return evidence only when a declared component treatment is expected.

    Compare the actual caption-free plate in the intended region before and
    after each reveal; visual change is not OCR or semantic verification.
    """
    expected=plan(spec["scenes"][0],spec.get("direction_profile"))
    if expected is None:
        return None
    source=record["visual_source"]
    detail=source.get("component_direction") or {}
    result={"method":METHOD,"status":"unavailable","beats":[],"requires_human_review":True,
            "semantic_verified":False,"label_readability_verified":False}
    if detail.get("applied") is not True or source.get("composition_method")!="animated_component_breakdown":
        return {**result,"status":"preferred_treatment_not_rendered"}
    starts=(detail.get("timing") or {}).get("starts_seconds")
    items=expected["components"]
    if (detail.get("components")!=items or detail.get("whole")!=expected["whole"]
            or not isinstance(starts,list) or len(starts)!=len(items)+1
            or any(type(t) not in (int,float) or not math.isfinite(t) for t in [*starts,seconds])
            or starts[0]!=0 or any(b-a<.50 for a,b in zip(starts,[*starts[1:],seconds]))):
        return {**result,"reason":"missing_or_invalid_schedule"}
    clean=Path(path)
    if not record.get("clean_video_sha256") or not clean.is_file() or clean.is_symlink():
        return {**result,"reason":"immutable_clean_plate_unavailable"}
    size=(90,160) if spec["format"]=="vertical" else (160,90)
    boxes=component_boxes(size,len(items))
    deadline=time.monotonic()+15.
    try:
        for i,(label,box) in enumerate(zip(items,boxes)):
            start=starts[i+1]
            before=start-.20
            # Sample before next reveal and before the end of the clean video;
            # avoid the small muxed audio-padding tail.
            next_start=starts[i+2] if i+2<len(starts) else seconds
            after=min(start+.36,next_start-.14,seconds-.18)
            if after-start<.18:
                return {**result,"reason":"insufficient_reveal_window","beats":[]}
            bounds=tuple(map(round,box))
            first=_sample(clean,before,size,deadline).crop(bounds)
            second=_sample(clean,after,size,deadline).crop(bounds)
            delta=ImageChops.difference(first,second)
            mad=sum(ImageStat.Stat(delta).mean)/3
            changed=sum(max(rgb)>=12 for rgb in delta.getdata())/(delta.width*delta.height)
            detected=mad>=3. and changed>=.08
            result["beats"].append({"label":label,"before_seconds":round(before,3),
                                    "after_seconds":round(after,3),"mean_rgb_difference":round(mad,3),
                                    "changed_pixel_fraction":round(changed,4),"change_detected":detected})
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,TimeoutError):
        return {**result,"reason":"decode_or_sample_budget_unavailable","beats":[]}
    result["status"]="all_reveals_detected" if all(b["change_detected"] for b in result["beats"]) else "missing_reveal_candidate"
    result["detected_count"]=sum(b["change_detected"] for b in result["beats"])
    result["expected_count"]=len(items)
    return result


QUANT_METHOD = "clean_plate_quantitative_geometry_v1"
CAUSAL_METHOD = "clean_plate_causal_geometry_v1"


def _near(pixel,color,tolerance):
    return sum(abs(a-b) for a,b in zip(pixel,color))<=tolerance


def _bar_measure(frame,index,ratio,colors):
    """Check the actual filled prefix and track, including genuine zero bars."""
    w,h=frame.size
    x0,x1=round(w*.10),round(w*.90)
    width=x1-x0
    y=round(h*(.32+.21*index))+round(min(w,h)*.062)//2
    # Majority across three central scanlines to ignore isolated codec noise.
    def has(x,key,tolerance):
        return sum(_near(frame.getpixel((x,y+dy)),colors[key],tolerance) for dy in (-1,0,1))>=2
    fill={x-x0 for x in range(x0,x1) if has(x,"accent",85)}
    track=sum(1 for x in range(x0,x1) if x-x0 in fill or has(x,"outline",27))
    target=round(width*ratio)
    mismatch=len(fill.symmetric_difference(range(target)))
    passed=track/width>=.88 and mismatch<=max(2,round(width*.04))
    return {"expected_fraction":round(ratio,4),"observed_fraction":round(len(fill)/width,4),
            "track_fraction":round(track/width,4),"prefix_mismatch_pixels":mismatch,
            "change_detected":passed}


def _body(frame,colors):
    w,h=frame.size
    points=[(x,y) for y in range(round(h*.29),round(h*.64))
            for x in range(round(w*.24),round(w*.76))
            if _near(frame.getpixel((x,y)),colors["accent"],85)]
    if not points:
        return None
    xs,ys=zip(*points)
    return {"center_x":(min(xs)+max(xs))/2,"center_y":(min(ys)+max(ys))/2,
            "width":max(xs)-min(xs)+1,"height":max(ys)-min(ys)+1}


def _state_measure(first,last,mode,colors):
    from .causal_direction import pose
    size=first.size
    a,b=_body(first,colors),_body(last,colors)
    w,h=size; u=min(size)
    if a is None or b is None:
        return {"before_body":a,"after_body":b,"change_detected":False}
    expected=[pose(mode,p,size) for p in (0.,1.)]
    def matches(body,target):
        x,y,r=target
        return (abs(body["center_x"]-x)<=max(3,u*.02)
                and abs(body["center_y"]-y)<=max(3,u*.02)
                and abs(body["width"]-2*r)<=max(4,u*.035)
                and abs(body["height"]-2*r)<=max(4,u*.035))
    field="width" if mode in ("expansion","contraction") else "center_y"
    delta=b[field]-a[field]
    signed=delta if mode in ("expansion","fall") else -delta
    required=u*.05 if field=="width" else h*.075
    return {"before_body":a,"after_body":b,"mode":mode,"observed_delta_pixels":round(delta,3),
            "measured_axis":field,"change_detected":matches(a,expected[0]) and matches(b,expected[1]) and signed>=required}


def _geometry(path,spec,record,seconds,expected,kind):
    from .visual_theme import palette
    method=QUANT_METHOD if kind=="quantitative" else CAUSAL_METHOD
    result={"method":method,"status":"unavailable","beats":[],"requires_human_review":True,
            "semantic_verified":False,"label_readability_verified":False}
    source=record["visual_source"]
    detail=source.get(kind+"_direction") or {}
    expected_method="animated_quantitative_comparison" if kind=="quantitative" else "animated_conditional_"+expected["mode"]
    if detail.get("applied") is not True or source.get("composition_method")!=expected_method:
        return {**result,"status":"preferred_treatment_not_rendered"}
    keys=("rows","scale_max","phrases","zero_origin") if kind=="quantitative" else ("mode","subject","effect","phrases","trigger")
    starts=(detail.get("timing") or {}).get("starts_seconds")
    if (any(expected.get(k)!=detail.get(k) for k in keys) or not isinstance(starts,list)
            or len(starts)!=2 or any(type(t) not in (int,float) or not math.isfinite(t) for t in [*starts,seconds])
            or starts[0]!=0 or not .65<=starts[1]<=seconds-.78):
        return {**result,"reason":"missing_or_insufficient_settled_schedule"}
    clean=Path(path)
    if not record.get("clean_video_sha256") or not clean.is_file() or clean.is_symlink():
        return {**result,"reason":"immutable_clean_plate_unavailable"}
    size=(180,320) if spec["format"]=="vertical" else (320,180)
    deadline=time.monotonic()+15.
    before=starts[1]-.20
    after=min(starts[1]+.62,seconds-.16)
    colors=palette(spec.get("visual_theme"))
    try:
        first=_sample(clean,before,size,deadline)
        last=_sample(clean,after,size,deadline)
        if kind=="quantitative":
            ratios=[r["value"]/expected["scale_max"] for r in expected["rows"]]
            # Do not claim precision for positive values below two sampled pixels.
            if any(0<r*(round(size[0]*.90)-round(size[0]*.10))<2 for r in ratios):
                return {**result,"reason":"bar_below_sample_resolution"}
            for i,(row,ratio) in enumerate(zip(expected["rows"],ratios)):
                measured=_bar_measure(last,i,ratio,colors)
                if i==0:
                    earlier=_bar_measure(first,i,ratio,colors)
                    measured["before_observed_fraction"]=earlier["observed_fraction"]
                    measured["change_detected"]=measured["change_detected"] and earlier["change_detected"]
                else:
                    # The second row must not be filled or tracked before its beat.
                    premature=_bar_measure(first,i,0.,colors)
                    measured["before_track_fraction"]=premature["track_fraction"]
                    measured["change_detected"]=measured["change_detected"] and premature["track_fraction"]<.20
                result["beats"].append({"label":row["label"],**measured})
        else:
            result["beats"].append({"label":expected["effect"],**_state_measure(first,last,expected["mode"],colors)})
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,TimeoutError):
        return {**result,"reason":"decode_or_sample_budget_unavailable","beats":[]}
    result.update(status="all_reveals_detected" if all(b["change_detected"] for b in result["beats"]) else "missing_reveal_candidate",
                  expected_count=len(result["beats"]),detected_count=sum(b["change_detected"] for b in result["beats"]),
                  before_seconds=round(before,3),after_seconds=round(after,3))
    return result


def assess(path,spec,record,seconds):
    from .direction_profile import INTEGRATED
    from . import quantitative_direction,causal_direction
    if spec.get("direction_profile")==INTEGRATED:
        scene=spec["scenes"][0]
        for kind,planner in (("quantitative",quantitative_direction.plan),("causal",causal_direction.plan)):
            expected=planner(scene,INTEGRATED)
            if expected is not None:
                return _geometry(path,spec,record,seconds,expected,kind)
    return _assess_components(path,spec,record,seconds)
