"""Bounded continuity policy and independent exported-frame jump diagnostics."""
import math
import statistics
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

MAX_STRETCH = 2.0
SAMPLE_FPS = 12
SIZE = (96, 96)
FRAME_BYTES = SIZE[0] * SIZE[1]
MAX_SHOT_SECONDS = 8.0


def original_playback(source_seconds, edit_seconds):
    """Play once, slow by at most 2x, then hold if narration still continues.

    Holding is intentionally not motion. The final export audit still counts
    only decoded motion; neither retiming nor this plan certifies quality.
    """
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not math.isfinite(v) or v <= 0 for v in (source_seconds, edit_seconds)):
        raise ValueError("Invalid original playback duration")
    stretch = min(MAX_STRETCH, max(1., edit_seconds/source_seconds))
    moving_span = min(edit_seconds, source_seconds*stretch)
    hold = max(0., edit_seconds-moving_span)
    # Tiny pad covers frame-rounding; -t still enforces exact narration length.
    vf = f"setpts={stretch:.8f}*(PTS-STARTPTS),fps=30,tpad=stop_mode=clone:stop_duration={hold+.10:.8f}"
    return vf, {"mode":"single_play_bounded_stretch_hold", "source_seconds":source_seconds,
                "edit_seconds":edit_seconds, "stretch_factor":round(stretch,5),
                "planned_hold_seconds":round(hold,4), "loops":False}


def sample_jumps(video, start, duration, deadline=None):
    """Detect unusual adjacent-frame changes, not semantic proof of a loop."""
    if not (0 <= start < 600 and .8 < duration <= MAX_SHOT_SECONDS):
        return {"status":"unsupported_shot_duration","jump_count":None}
    edge = .1
    cmd = ["ffmpeg","-nostdin","-v","error","-threads","1","-ss",f"{start+edge:.6f}",
           "-i",str(video),"-t",f"{duration-2*edge:.6f}","-an","-sn","-dn",
           "-filter_threads","1","-vf",f"fps={SAMPLE_FPS},scale=96:96:flags=area,format=gray",
           "-frames:v",str(int(MAX_SHOT_SECONDS*SAMPLE_FPS)),"-c:v","rawvideo","-threads","1","-f","rawvideo","pipe:1"]
    try:
        timeout = 8 if deadline is None else min(8,deadline-time.monotonic())
        if timeout <= 0:
            return {"status":"budget_exhausted","jump_count":None}
        out = subprocess.run(cmd,check=True,capture_output=True,timeout=timeout).stdout
    except (OSError,subprocess.SubprocessError):
        return {"status":"decode_failed","jump_count":None}
    if len(out)%FRAME_BYTES or not 3*FRAME_BYTES <= len(out) <= MAX_SHOT_SECONDS*SAMPLE_FPS*FRAME_BYTES:
        return {"status":"insufficient_samples","jump_count":None}
    def body(raw):
        return Image.frombytes("L",SIZE,raw).filter(ImageFilter.GaussianBlur(.8)).crop((14,26,82,70))
    frames = [body(out[i:i+FRAME_BYTES]) for i in range(0,len(out),FRAME_BYTES)]
    deltas = [ImageStat.Stat(ImageChops.difference(a,b)).mean[0] for a,b in zip(frames,frames[1:])]
    median = statistics.median(deltas)
    # Holds and retimed duplicate frames can drive the all-frame median to
    # zero. Calibrate against normal active steps when there are enough.
    # A sparse isolated cut still uses the all-frame baseline.
    active = [d for d in deltas if d >= 1.]
    active_median = statistics.median(active) if len(active)>=4 else median
    threshold = max(7., 4*median+1, 3*active_median+1)
    jumps = [{"seconds_from_shot_start":round(edge+(i+1)/SAMPLE_FPS,3),"raw_mad":round(d,3)}
             for i,d in enumerate(deltas) if d>=threshold]
    return {"status":"sampled","sample_count":len(frames),"median_delta":round(median,3),
            "active_median_delta":round(active_median,3),"threshold":round(threshold,3),"jump_count":len(jumps),"jumps":jumps}


def review_original_continuity(video, shots, export_duration):
    """Audit original motion shots in the finished MP4, not source declarations alone."""
    durations = [s.get("duration_seconds") for s in shots]
    if (not 1 <= len(shots) <= 30 or not isinstance(export_duration,(int,float))
            or not math.isfinite(export_duration) or not 0 < export_duration <= 600
            or any(isinstance(d,bool) or not isinstance(d,(int,float)) or not math.isfinite(d) or d<=0 for d in durations)
            or abs(sum(durations)-export_duration)>max(.25,.03*export_duration)
            or not Path(video).is_file()):
        return {"status":"insufficient_timeline_evidence","jump_count":None,"requires_human_review":True}
    deadline=time.monotonic()+20
    cursor=0.
    records=[]
    for i,(shot,duration) in enumerate(zip(shots,durations)):
        if shot.get("kind")=="original_3d" and shot.get("animated_3d") is True:
            records.append({"scene_index":i,**sample_jumps(video,cursor,min(duration,export_duration-cursor),deadline)})
        cursor+=duration
    sampled=[s for s in records if s["status"]=="sampled"]
    return {"status":("sampled" if len(sampled)==len(records) else "partial_evidence") if sampled else "insufficient_evidence",
            "method":"decoded_export_adjacent_frame_jump_proxy_v1","jump_count":sum(s["jump_count"] for s in sampled) if sampled else None,
            "sampled_shots":len(sampled),"eligible_shots":len(records),"shots":records,
            "requires_human_review":True,"loop_identity_verified":False}
