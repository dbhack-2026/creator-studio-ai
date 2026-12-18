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
    ("recording", "camera", "shield"): "recording camera shield",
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


def circuit_choreography():
    """Fixed illustrative DC choreography, not an electrical simulation.

    Positions are in model units. Supply contacts meet the board at the
    dock frame; conventional-current indicators run in opposite directions.
    The load illuminates only after contact. Nothing here infers a circuit
    from arbitrary narration or treats indicator movement as real footage.
    """
    return {
        "start_y": -3.5, "dock_y": -1.60, "terminal_offset_y": .78,
        "contact_y": -.82, "dock_frame": 31, "end_frame": FRAMES,
        "traces": (
            {"x": -.62, "polarity": "+", "direction": 1,
             "start_y": -.74, "end_y": 1.32},
            {"x": .62, "polarity": "-", "direction": -1,
             "start_y": 1.32, "end_y": -.74},
        ),
    }


def shutter_choreography():
    """Illustrative physical shutter, not a claim about a commercial device."""
    return {"lens_x": -.65, "lens_radius": .68, "open_x": 1.38,
            "closed_x": -.65, "shutter_half_width": .80,
            "start_frame": 5, "closed_frame": 39, "end_frame": FRAMES}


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
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-filter_threads", "2", "-framerate", str(FPS),
                    "-i", str(studio / "frame-%04d.png"), "-frames:v", str(FRAMES*30//FPS),
                    "-vf", "nlmeans=s=5:p=5:r=9,hqdn3d=2:1.5:3:2.5,fps=30,format=yuv420p", "-c:v", "libx264", "-threads", "2",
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

