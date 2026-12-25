"""Route local jobs through the selected production engine and expose previews."""
import argparse
import json
import os
import shutil
from pathlib import Path

from .engine import atomic_json, render, validate
from .production_profile import EDITORIAL
from .production import produce_plan


def _preview_file(root, path):
    if not isinstance(path, str) or Path(path).is_absolute():
        raise RuntimeError("Invalid production preview path")
    candidate = root / path
    if not candidate.resolve().is_relative_to(root.resolve()) or not candidate.is_file():
        raise RuntimeError("Production preview missing or outside workspace")
    if candidate.is_symlink() or not candidate.stat().st_size:
        raise RuntimeError("Production preview empty or unsafe")
    return candidate


def render_job(spec, folder):
    """Shared local worker entry point; legacy jobs keep their existing renderer."""
    spec = validate(spec)
    if spec.get("production_profile") != EDITORIAL:
        return render(spec, folder)
    folder = Path(folder)
    root = folder / "production"
    report = produce_plan(spec, root, 1080, original_score=False)
    if report.get("status") != "preview_ready":
        raise RuntimeError("Editorial production blocked; inspect production/production-result.json")
    video = _preview_file(root, report.get("preview_path"))
    captions = _preview_file(root, str(video.with_name("captions.srt").relative_to(root)))
    try:
        for source, name in [(video, "final.mp4"), (captions, "captions.srt")]:
            staging = folder / (name + ".partial")
            shutil.copyfile(source, staging)
            os.replace(staging, folder / name)
        result = {**report["preview"], "video":"final.mp4", "captions":"captions.srt",
                  "production_profile":EDITORIAL, "production_report":"production/production-result.json",
                  "production_review":report["production_review"],
                  "selected_versions":report["selected_versions"],
                  "editorially_verified":False, "published":False}
        atomic_json(folder / "result.json", result)
    except Exception:
        for name in ("final.mp4", "captions.srt", "final.mp4.partial", "captions.srt.partial"):
            (folder / name).unlink(missing_ok=True)
        raise
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    spec = validate(json.loads(args.plan.read_text(encoding="utf-8")))
    if spec.get("production_profile") != EDITORIAL:
        parser.error("Supply an editorial_v1 plan")
    workspace = args.workspace.resolve()
    workspace.mkdir(parents=True, exist_ok=False)
    atomic_json(workspace / "spec.json", spec)
    result = render_job(spec, workspace)
    print(json.dumps({"video":result["video"],"production_review":result["production_review"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
