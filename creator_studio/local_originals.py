"""Prepare original assets in a temporary local directory, restoring environment."""
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

@contextmanager
def prepare_originals(root: Path):
    from .concept_media import generate
    studio = root / "studio"
    concepts = root / "concepts"
    script = Path(__file__).resolve().parents[1] / "tools" / "studio_render.py"
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1",
                    "--python", str(script), "--", str(studio)], check=True, timeout=900)
    if os.getenv("CREATOR_STUDIO_ANIMATE") == "1":
        import json
        subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1",
                        "--python", str(script), "--", str(studio), "--animate"],
                       check=True, timeout=900)
        clip = studio / "board-motion.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", "12",
                        "-i", str(studio / "animation" / "board-%04d.png"),
                        "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
                        "-threads", "2", "-t", "2", str(clip)], check=True, timeout=60)
        manifest = studio / "manifest.json"
        items = json.loads(manifest.read_text(encoding="utf-8"))
        items[4] = {**items[4], "file": clip.name, "duration": 2.0,
                    "source": "original:studio-board-motion"}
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
