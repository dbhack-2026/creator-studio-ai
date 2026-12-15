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
