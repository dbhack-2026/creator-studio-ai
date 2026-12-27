"""Bounded decoded-video exposure/contrast warning, never semantic approval."""
import math
import subprocess

from PIL import Image

METHOD = "decoded_luma_quantile_drift_v1"
SIZE = (160, 90)
FRAME_BYTES = SIZE[0] * SIZE[1]


def _quantiles(raw):
    hist = Image.frombytes("L", SIZE, raw).histogram()
    result = []
    for fraction in (.1, .5, .9):
        threshold = fraction * FRAME_BYTES
        count = 0
        for value, frequency in enumerate(hist):
            count += frequency
            if count >= threshold:
                result.append(value)
                break
    return result


def assess_video(path, start, seconds, source_fps):
    """Detect global tonal changes; intentional lighting remains an editorial decision."""
    base = {"method": METHOD, "requires_human_review": True, "quality_verified": False}
    if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (start, seconds, source_fps))
            or not 0 <= start <= 28 or not 1.5 <= seconds <= 8 or not 4 <= source_fps <= 60):
        return {**base,"status":"evidence_unavailable"}
    fps = min(12, source_fps)
    cmd = ["ffmpeg","-nostdin","-v","error","-protocol_whitelist","file,pipe",
           "-f","mov","-threads","1","-ss",f"{start:.6f}","-i",str(path),"-t",f"{seconds:.6f}",
           "-map","0:v:0","-an","-sn","-dn","-filter_threads","1",
           "-vf",f"fps={fps:.6f},scale=160:90:flags=area,format=gray",
           "-frames:v",str(math.ceil(seconds*fps)),"-c:v","rawvideo","-threads","1","-f","rawvideo","pipe:1"]
    try:
        raw = subprocess.run(cmd,check=True,capture_output=True,timeout=15).stdout
    except (OSError,subprocess.SubprocessError):
        return {**base,"status":"evidence_unavailable"}
    count=len(raw)//FRAME_BYTES
    if len(raw)%FRAME_BYTES or count < max(4,math.floor(seconds*fps)-1) or count > math.ceil(seconds*fps):
        return {**base,"status":"evidence_unavailable"}
    qs = [_quantiles(raw[i:i+FRAME_BYTES]) for i in range(0,len(raw),FRAME_BYTES)]
    middle=[q[1] for q in qs]
    contrast=[q[2]-q[0] for q in qs]
    median_range=max(middle)-min(middle)
    contrast_range=max(contrast)-min(contrast)
    largest_step=max(abs(a-b) for a,b in zip(middle,middle[1:]))
    flags=[]
    if median_range >= 30:
        flags.append("median_luma_range")
    if contrast_range >= 30 and contrast_range/max(1,contrast[0]) >= .25:
        flags.append("contrast_span_change")
    if largest_step >= 20:
        flags.append("adjacent_luma_jump")
    return {**base,"status":"review_candidate" if flags else "not_flagged",
            "samples":count,"sample_fps":fps,"median_luma_range":median_range,
            "contrast_span_range":contrast_range,"max_adjacent_median_step":largest_step,
            "first_luma_quantiles":qs[0],"last_luma_quantiles":qs[-1],"findings":flags,
            "note":"Global tone proxy only: intentional scene/camera/lighting changes may flag."}
