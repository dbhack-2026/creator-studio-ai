"""Prepare original assets in a temporary local directory, restoring environment."""
import os
import json
import hashlib
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

def animation_settings(preset):
    """Bounded native render profiles; two seconds unless adaptive draft enabled."""
    profiles = {"draft": (540, 960, 12), "editorial": (720, 1280, 18)}
    if preset not in profiles:
        raise ValueError("Unknown animation profile")
    return profiles[preset]


def replace_animated_asset(items, asset_id, filename, duration, source):
    """Replace exactly one identified asset, preserving order and attribution."""
    matches = [i for i, item in enumerate(items) if item.get("source") == asset_id]
    if len(matches) != 1:
        raise ValueError("Animation requires exactly one matching asset identity")
    result = list(items)
    index = matches[0]
    result[index] = {**items[index], "file": filename, "duration": duration, "source": source}
    return result

def package_animations(studio, fps, shots, *, extended=False):
    """Encode bounded named clips from a renderer manifest, not fixture indices."""
    if (not 1 <= len(shots) <= (4 if extended else 3) or fps not in (12, 18)
            or len(shots) * fps > (48 if extended else 36) or (extended and fps != 12)):
        raise ValueError("Animation batch exceeds frame budget")
    counts = [s.get("frame_count", 2*fps) for s in shots]
    if (any(type(n) is not int or (n != 2*fps and (not extended or not 18 <= n <= 48)) for n in counts)
            or sum(counts) > (96 if extended else 72 if fps == 12 else 108)):
        raise ValueError("Invalid animation frame counts")
    manifest = studio / "manifest.json"
    items = json.loads(manifest.read_text(encoding="utf-8"))
    seen = set()
    prefixes = set()
    for shot, frame_count in zip(shots, counts):
        asset_id, prefix = shot["asset_id"], shot["prefix"]
        if (asset_id in seen or prefix in prefixes or
                not re.fullmatch(r"[a-zA-Z0-9_-]+-", prefix)):
            raise ValueError("Invalid animation identity or prefix")
        seen.add(asset_id)
        prefixes.add(prefix)
        frames = [studio / "animation" / f"{prefix}{i:04d}.png" for i in range(1, frame_count+1)]
        if (not all(p.is_file() for p in frames) or
                len({hashlib.sha256(p.read_bytes()).hexdigest() for p in frames}) <= frame_count//2):
            raise RuntimeError("Invalid original animation frame sequence")
        clip = studio / f"{prefix}motion.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-framerate", str(fps),
                        "-i", str(studio / "animation" / f"{prefix}%04d.png"),
                        "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
                        "-threads", "2", "-t", str(frame_count/fps), str(clip)], check=True, timeout=60)
        items = replace_animated_asset(items, asset_id, clip.name, frame_count/fps, shot.get("motion_source", asset_id + ":motion"))
    manifest.write_text(json.dumps(items), encoding="utf-8")


@contextmanager
def prepare_originals(root: Path, rows=()):
    from .concept_media import generate
    studio = root / "studio"
    concepts = root / "concepts"
    script = Path(__file__).resolve().parents[1] / "tools" / "studio_render.py"
    animate = os.getenv("CREATOR_STUDIO_ANIMATE") == "1"
    batch = animate and os.getenv("CREATOR_SUBJECT_MOTION") == "1"
    extended = batch and os.getenv("CREATOR_STUDIO_EXTENDED_MOTION") == "1"
    width, height, fps = animation_settings(os.getenv("CREATOR_ANIMATION_PROFILE", "draft" if batch else "editorial"))
    if batch and fps != 12:
        raise ValueError("Subject batch requires draft profile")
    command = ["blender", "-b", "--factory-startup", "--python-exit-code", "1",
               "--python", str(script), "--", str(studio)]
    args = ["--animate", str(width), str(height), str(fps)] if animate else []
    if batch:
        args.append("--subject-motion")
    if extended:
        args.append("--extended-motion")
    if extended and rows and os.getenv("CREATOR_STUDIO_ADAPTIVE_DURATION") == "1":
        from tools.studio_fixture_direction import MOTION_ASSETS
        from .animation_budget import plan_from_narration
        plan = plan_from_narration(MOTION_ASSETS, rows)
        print("Original animation frame plan:", plan, flush=True)
        args += ["--frame-plan", json.dumps(plan)]
    subprocess.run(command + args, check=True, timeout=900)
    if animate:
        shots = json.loads((studio / "animation" / "manifest.json").read_text()) if batch else [
            {"asset_id": "original:studio-composition-4", "prefix": "board-",
             "motion_source": "original:studio-board-motion"}]
        package_animations(studio, fps, shots, extended=extended)
    if os.getenv("CREATOR_CHARACTER_MOTION") == "1":
        generate(concepts, animate_characters=True, subjects=[q for _, _, q in rows])
    else:
        generate(concepts)
    values = {"CREATOR_STUDIO_MEDIA": str(studio), "CREATOR_LOCAL_MEDIA": str(concepts)}
    previous = {key: os.environ.get(key) for key in values}
    try:
        os.environ.update(values)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

