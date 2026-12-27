"""Exact, local motion-shot intake. No URL fetching, provider invocation or audio reuse."""
import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import stat
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path
from .limits import cloud_mode

MAX_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 512 * 1024 * 1024
ORIGINS = ("operator_original", "authorized_footage", "ai_generated", "local_3d")


def validate_asset(asset):
    if cloud_mode():
        raise ValueError("Provided video is local-only")
    if not isinstance(asset, dict) or set(asset) != {"file", "sha256", "origin", "start_seconds"}:
        raise ValueError("Invalid video asset fields")
    digest = asset["sha256"]
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or asset["file"] != digest + ".mp4":
        raise ValueError("Video requires a content-addressed MP4 basename")
    if asset["origin"] not in ORIGINS:
        raise ValueError("Video must have operator-attested authorized origin")
    start = asset["start_seconds"]
    if type(start) not in (int, float) or not math.isfinite(start) or not 0 <= start <= 28:
        raise ValueError("Invalid video start")
    return {**asset, "start_seconds": float(start)}


def _root():
    if cloud_mode() or not os.getenv("CREATOR_VIDEO_ROOT"):
        raise ValueError("Set a private local CREATOR_VIDEO_ROOT")
    root = Path(os.environ["CREATOR_VIDEO_ROOT"]).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def _read(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Video must be a regular file")
            data = stream.read(MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError("Cannot read local video") from exc
    if not 12 <= len(data) <= MAX_BYTES or data[4:8] != b"ftyp":
        raise ValueError("Expected bounded MP4 data")
    return data


def _probe(path):
    proc = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                          "-f", "mov", "-select_streams", "v:0",
                          "-show_entries", "stream=width,height,avg_frame_rate,duration,codec_name:stream_side_data=rotation",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True, timeout=15)
    try:
        v = json.loads(proc.stdout)["streams"][0]
        w, h = v["width"], v["height"]
        fps = float(Fraction(v["avg_frame_rate"]))
        seconds = float(v["duration"])
        if (v["codec_name"] not in ("h264", "hevc", "av1", "mpeg4")
                or not (256 <= min(w,h) and max(w,h) <= 4096 and w*h <= 9_000_000)
                or not 12 <= fps <= 60 or not 1.5 <= seconds <= 30
                or any(x.get("rotation", 0) for x in v.get("side_data_list", []))):
            raise ValueError("Video geometry, rate or duration outside budget")
    except (KeyError, IndexError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("Missing video stream information") from exc
    return {"source_dimensions": [w,h], "source_fps": fps, "source_seconds": seconds}


def stage(path, origin="operator_original", start_seconds=0):
    """Operator CLI only: hash-pinned source, probe before admitting."""
    data = _read(path)
    digest = hashlib.sha256(data).hexdigest()
    ref = validate_asset({"file": digest + ".mp4", "sha256": digest, "origin": origin,
                          "start_seconds": start_seconds})
    root = _root()
    target = root / ref["file"]
    with tempfile.TemporaryDirectory(prefix="video-admit-", dir=root) as tmp:
        candidate = Path(tmp) / "source.mp4"
        candidate.write_bytes(data)
        info = _probe(candidate)
        if ref["start_seconds"] + 1.5 > info["source_seconds"]:
            raise ValueError("Selected interval too short")
        fd = os.open(root/"admission.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(fd,"r+b") as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                raise ValueError("Invalid video admission lock")
            fcntl.flock(lock, fcntl.LOCK_EX)
            if target.exists() or target.is_symlink():
                if _read(target) != data:
                    raise ValueError("Existing source mismatch")
            else:
                used = sum(p.stat().st_size for p in root.glob("*.mp4") if p.is_file() and not p.is_symlink())
                if used + len(data) > MAX_TOTAL_BYTES:
                    raise ValueError("Local video storage limit reached")
                os.link(candidate, target)
    return ref


def load(asset, output, size, seconds, run):
    """Trim a genuine source stream once. Reject missing/short/weak assets; never loop."""
    ref = validate_asset(asset)
    data = _read(_root() / ref["file"])
    if hashlib.sha256(data).hexdigest() != ref["sha256"]:
        raise ValueError("Video asset SHA-256 mismatch")
    if not 1.5 <= seconds <= 12:
        raise ValueError("Provided shot requires 1.5–12 seconds of narration")
    start = ref["start_seconds"]
    w,h = size
    with tempfile.TemporaryDirectory(prefix="video-shot-", dir=Path(output).parent) as tmp:
        source = Path(tmp) / "source.mp4"
        source.write_bytes(data)
        info = _probe(source)
        sw,sh = info["source_dimensions"]
        if min(min(sw,sh*w/h)/w, min(sh,sw*h/w)/h) < .70:
            raise ValueError("Video crop resolution too low for requested output")
        if start + seconds > info["source_seconds"] + 1e-6:
            raise ValueError("Video does not cover narration: supply longer footage; no looping")
        from .cinematic_preflight import assess
        preflight = assess(source, start, seconds, source_info=info, output_size=size)
        if min(size) >= 720 and preflight["blocking_findings"]:
            raise ValueError("Cinematic source requires native crop of at least 720p; no upscale substitute")
        encoded = Path(tmp) / "normalized.mp4"
        run(["ffmpeg","-y","-v","error","-xerror","-protocol_whitelist","file,pipe","-f","mov",
             "-threads","2","-ss",f"{start:.6f}","-i",str(source),"-map","0:v:0","-an","-sn","-dn",
             "-filter_threads","1","-vf",f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps=30",
             "-t",f"{seconds:.6f}","-c:v","libx264","-preset","veryfast","-threads","2","-pix_fmt","yuv420p",str(encoded)],timeout=120)
        from .audio_mix import video_stream_timing
        timing = video_stream_timing(encoded)
        if abs(timing["duration_seconds"]-seconds) > 1/30 + 1e-6 or abs(timing["frames"]-round(seconds*30)) > 1:
            raise ValueError("Decoded video does not cover the requested interval")
        from .frame_motion import sample_shot
        motion = sample_shot(encoded, 0, seconds)
        if motion.get("status") != "sampled" or motion.get("candidate_seconds",0) < seconds*.15:
            # Camera-only motion and cuts are not accepted as evidence by this proxy.
            raise ValueError("Insufficient localized motion proxy; supply a different shot")
        encoded.replace(output)
    return {**info, "sha256":ref["sha256"],"origin":ref["origin"],"start_seconds":start,
            "selected_seconds":seconds,"source_audio_used":False,"looped":False,
            "rights":"operator_attested_authorized","motion_proxy":{k:v for k,v in motion.items() if k!="pairs"},
            "cinematic_preflight":preflight,
            "subject_motion_verified":False,"requires_human_review":True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("path",type=Path)
    p.add_argument("--origin",choices=ORIGINS,default="operator_original")
    p.add_argument("--start",type=float,default=0)
    a=p.parse_args()
    print(json.dumps(stage(a.path,a.origin,a.start),indent=2))


if __name__ == "__main__":
    main()
