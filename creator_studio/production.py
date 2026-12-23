"""One local script-to-preview pipeline using the existing platform components."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .planner import plan_script
from .clip_quality import improve_clip
from .clips import assemble_preview, _workspace
from .engine import atomic_json, validate


def produce_plan(plan, workspace, resolution=360, *, original_score=False):
    if type(original_score) is not bool:
        raise ValueError("original_score must be a boolean")
    root = _workspace(workspace)
    plan = validate(plan)
    if plan.get("schema_version") != 1:
        raise ValueError("Production requires scene plan v1")
    selected, reports = {}, {}
    for scene in plan["scenes"]:
        scene_id = scene["scene_id"]
        report = improve_clip(plan, root, scene_id, resolution)
        reports[scene_id] = report
        if report.get("selected_version"):
            selected[scene_id] = report["selected_version"]
    result = {"status":"blocked", "selected_versions":selected, "scene_reports":reports,
              "new_renders":sum(r["new_renders"] for r in reports.values()),
              "editorially_verified":False, "published":False}
    if len(selected) == len(plan["scenes"]):
        export = assemble_preview(plan, root, selected, resolution, original_score=original_score)
        result.update(status="preview_ready", preview=export,
                      preview_path=f"previews/{export['export_id']}/{export['video']}")
    # The plan and report are for the operator; clips retain independent hashes.
    atomic_json(root / "production-plan.json", plan)
    atomic_json(root / "production-result.json", result)
    return result


def produce_script(title, script, workspace, *, stock=False, tts="espeak",
                   voice="bm_george", format="vertical", resolution=360, original_score=False):
    plan = plan_script(title, script, stock=stock, tts=tts, voice=voice, format=format)
    return produce_plan(plan, workspace, resolution, original_score=original_score)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", required=True)
    parser.add_argument("--script", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--resolution", type=int, choices=[360,720,1080], default=360)
    parser.add_argument("--tts", choices=["espeak","kokoro"], default="espeak")
    parser.add_argument("--voice", default="bm_george")
    parser.add_argument("--format", choices=["vertical","landscape"], default="vertical")
    parser.add_argument("--stock", action="store_true")
    parser.add_argument("--original-score", action="store_true", help="Mix a continuous original score after clip assembly")
    args = parser.parse_args()
    with args.script.open("r", encoding="utf-8") as f:
        script = f.read(9001)
    result = produce_script(args.title, script, args.workspace, stock=args.stock,
                            tts=args.tts, voice=args.voice, format=args.format,
                            resolution=args.resolution, original_score=args.original_score)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["status"] != "preview_ready":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
