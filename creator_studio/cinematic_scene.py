"""Bounded local full-frame scene animation, with authored geometry and two shots.

Only built-in procedural scene presets are admitted. The caller cannot submit
Blender code, textures, paths or arbitrary objects in a scene plan.
"""
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path

from .limits import cloud_mode

MODELS = ("pipe_flow",)
FPS = 12
SHORT_EDGE = 360


def validate_direction(value):
    if cloud_mode():
        raise ValueError("Cinematic scenes require a local renderer")
    if not isinstance(value, dict) or set(value) != {"model", "flow_speed", "cut_fraction"}:
        raise ValueError("Invalid cinematic scene direction")
    if value["model"] not in MODELS:
        raise ValueError("Unknown cinematic scene model")
    for name, low, high in (("flow_speed", .5, 2.), ("cut_fraction", .3, .7)):
        v = value[name]
        if type(v) not in (float, int) or not math.isfinite(v) or not low <= v <= high:
            raise ValueError("Cinematic scene direction outside bounds")
    return {"model": value["model"], "flow_speed": float(value["flow_speed"]),
            "cut_fraction": float(value["cut_fraction"])}


def identity(direction):
    return "cinematic-scene-v1:" + hashlib.sha256(json.dumps(
        validate_direction(direction), sort_keys=True).encode()).hexdigest()


def render(target, size, seconds, direction, run):
    """Render actual dynamic meshes and camera poses, or fail; no still fallback."""
    direction = validate_direction(direction)
    if not 1.5 <= seconds <= 8:
        raise ValueError("Cinematic scene requires 1.5–8 seconds of narration")
    blender = shutil.which("blender")
    if not blender:
        raise RuntimeError("Local Blender executable unavailable")
    w, h = size
    if w <= 0 or h <= 0 or max(w,h)/min(w,h) > 2:
        raise ValueError("Unsupported cinematic scene aspect")
    scale = SHORT_EDGE/min(w,h)
    native = (round(w*scale/2)*2, round(h*scale/2)*2)
    frames = math.ceil(seconds*FPS)
    target = Path(target)
    with tempfile.TemporaryDirectory(prefix="cinematic-scene-", dir=target.parent) as tmp:
        root = Path(tmp).resolve()
        job = root/"job.json"
        job.write_text(json.dumps({**direction,"size":native,"fps":FPS,"seconds":seconds,
                                   "frames":frames,"output":str(root)}))
        run([blender,"-b","--factory-startup","--disable-autoexec","-t","6",
             "--python-exit-code","1","-P",str(Path(__file__).with_name("cinematic_scene_worker.py").resolve()),
             "--",str(job)],timeout=480)
        if any(not (root/f"frame-{i:04}.png").is_file() for i in range(frames)):
            raise RuntimeError("Incomplete cinematic scene frame sequence")
        encoded = root/"encoded.mp4"
        encode_frames(root, encoded, seconds, run)
        encoded.replace(target)
    return {"model":direction["model"],"method":"full_frame_animated_3d_scene",
            "native_size":list(native),"native_fps":FPS,"native_frames":frames,
            "cut_seconds":math.ceil(seconds*direction["cut_fraction"]*FPS)/FPS,
            "animated_geometry":True,"physical_simulation":False,
            "subject_motion_verified":False,"requires_human_review":True}


def encode_frames(root, target, seconds, run):
    # No denoising dependency in headless Blender builds. Temporal/spatial
    # filtering reduces low-sample rendering grain; 30fps export repeats samples.
    run(["ffmpeg","-y","-v","error","-framerate",str(FPS),"-i",str(root/"frame-%04d.png"),
         "-vf","hqdn3d=3:3:5:5,fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p",
         "-an","-c:v","libx264","-preset","veryfast","-threads","2","-crf","18",
         "-t",f"{seconds:.6f}",str(target)],timeout=90)
    run(["ffmpeg","-v","error","-xerror","-i",str(target),"-f","null","-"],timeout=30)
