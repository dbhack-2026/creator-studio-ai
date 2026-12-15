"""Prepare original assets in a temporary local directory, restoring environment."""
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

def replace_animated_asset(items, asset_id, filename, duration, source):
    """Replace exactly one identified asset, preserving order and attribution."""
    matches = [i for i, item in enumerate(items) if item.get("source") == asset_id]
    if len(matches) != 1:
        raise ValueError("Animation requires exactly one matching asset identity")
    result = list(items)
    index = matches[0]
    result[index] = {**items[index], "file": filename, "duration": duration, "source": source}
    return result

@contextmanager
def prepare_originals(root: Path):
    from .concept_media import generate
    studio = root / "studio"
    concepts = root / "concepts"
    script = Path(__file__).resolve().parents[1] / "tools" / "studio_render.py"
    animate = os.getenv("CREATOR_STUDIO_ANIMATE") == "1"
    command = ["blender", "-b", "--factory-startup", "--python-exit-code", "1",
               "--python", str(script), "--", str(studio)]
    subprocess.run(command + (["--animate"] if animate else []), check=True, timeout=900)
    if animate:
        import json
        import hashlib
        frames = sorted((studio / "animation").glob("board-*.png"))
        if len(frames) != 24 or len({hashlib.sha256(p.read_bytes()).hexdigest() for p in frames}) <= 12:
            raise RuntimeError("Invalid original animation frame sequence")
        clip = studio / "board-motion.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "12",
                        "-i", str(studio / "animation" / "board-%04d.png"),
                        "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
                        "-threads", "2", "-t", "2", str(clip)], check=True, timeout=60)
        manifest = studio / "manifest.json"
        items = json.loads(manifest.read_text(encoding="utf-8"))
        items = replace_animated_asset(items, "original:studio-composition-4", clip.name, 2.0,
                                       "original:studio-board-motion")
        manifest.write_text(json.dumps(items), encoding="utf-8")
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
