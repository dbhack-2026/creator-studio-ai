"""Independent bounded pixel check of declared component reveal regions."""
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


def assess(path, spec, record, seconds):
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
