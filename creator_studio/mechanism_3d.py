"""Explicit local-only original mechanism footage; no topic inference."""
import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

RECIPES = {
    ("power", "battery", "chip"): "battery power chip",
    ("power", "battery", "bulb"): "battery power bulb",
    ("rail", "train", "station"): "rail train station",
}
FRAMES = 48
FPS = 12


def recipe(plan):
    if not isinstance(plan, dict) or set(plan) != {"mechanism", "subject", "target"}:
        raise ValueError("Explicit mechanism, subject and target required")
    key = tuple(plan[k] for k in ("mechanism", "subject", "target"))
    if not all(type(x) is str for x in key) or key not in RECIPES:
        raise ValueError("Unsupported original mechanism")
    return key, RECIPES[key]


def package_mechanism(studio, plan):
    """Encode exactly one complete bounded frame sequence."""
    key, query = recipe(plan)
    studio = Path(studio)
    expected = {f"frame-{i:04d}.png" for i in range(1, FRAMES+1)}
    if {p.name for p in studio.glob("frame-*.png") if p.is_file()} != expected:
        raise ValueError("Incomplete original mechanism frame sequence")
    clip = studio / "mechanism.mp4"
    if clip.exists() or (studio / "manifest.json").exists():
        raise ValueError("Fresh mechanism output required")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-framerate", str(FPS),
                    "-i", str(studio / "frame-%04d.png"), "-frames:v", str(FRAMES*30//FPS),
                    "-vf", "hqdn3d=4:3:6:4.5,fps=30,format=yuv420p", "-c:v", "libx264", "-threads", "2",
                    str(clip)], check=True, timeout=60)
    for p in studio.glob("frame-*.png"):
        p.unlink()
    (studio / "manifest.json").write_text(json.dumps([{
        "file": clip.name, "tags": query.split(), "source": "original:mechanism-"+"-".join(key),
        "photographer": "Creator Studio original illustration", "license": "original",
        "visual_type": "studio_3d", "duration": FRAMES/FPS,
    }]), encoding="utf-8")
    return clip


@contextmanager
def prepare_mechanism(root, plan):
    from .limits import cloud_mode, compact_mode
    key, _ = recipe(plan)
    if cloud_mode() or compact_mode():
        raise ValueError("Mechanism rendering is local development only")
    studio = Path(root) / "mechanism"
    studio.mkdir()
    script = Path(__file__).resolve().parents[1] / "tools" / "render_mechanism_3d.py"
    subprocess.run(["blender", "-b", "--factory-startup", "--python-exit-code", "1",
                    "--python", str(script), "--", str(studio), *key],
                   check=True, timeout=600)
    package_mechanism(studio, plan)
    previous = os.environ.get("CREATOR_STUDIO_MEDIA")
    os.environ["CREATOR_STUDIO_MEDIA"] = str(studio)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("CREATOR_STUDIO_MEDIA", None)
        else:
            os.environ["CREATOR_STUDIO_MEDIA"] = previous
