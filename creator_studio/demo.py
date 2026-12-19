"""Local-only documentary demo. Run python -m creator_studio.demo OUTPUT_DIR."""
import argparse
import json
import os
import subprocess
from pathlib import Path
from .engine import render
from .limits import cloud_mode, compact_mode

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--multi-shot", action="store_true", help="Use shorter documentary beats")
    parser.add_argument("--finish", action="store_true", help="Apply local Remotion finishing")
    parser.add_argument("--voice", choices=("af_heart", "bm_george"), default="af_heart")
    parser.add_argument("--web-handoff", type=Path, help="Local reviewed web-footage manifest; requires semantic model")
    parser.add_argument("--prepare-originals", action="store_true", help="Generate original studio and concept assets locally before rendering")
    parser.add_argument("--original-score", action="store_true", help="Mix an original ambient score under narration")
    args = parser.parse_args()
    if cloud_mode() or compact_mode():
        parser.error("Demo requires a non-cloud, non-compact local CPU environment")
    if args.web_handoff:
        if not os.getenv("CREATOR_SEMANTIC_MODEL"):
            parser.error("Web handoff requires local semantic verification")
        os.environ["CREATOR_WEB_HANDOFF"] = str(args.web_handoff.resolve())
    if args.output.exists():
        parser.error("Choose a new output directory")
    if args.finish and os.getenv("CREATOR_REMOTION_FREE_LICENSE") != "1":
        parser.error("Remotion requires explicit free-license eligibility opt-in")
    os.environ.setdefault("CREATOR_COMMONS", "1")
    rows = [
        ("A screen-free future", "Imagine leaving your phone at home, yet still finding directions, reading messages, and capturing a moment without reaching into your pocket.", "smart glasses"),
        ("The interface", "Smart glasses could make information available while your hands stay free. But a useful interface must know when to stay quiet.", "augmented reality headset"),
        ("Tiny engineering", "Battery life, heat, display brightness, and comfortable frames all compete for space. A tiny device must balance these demands.", "printed circuit board"),
        ("Privacy by design", "Privacy matters too. A camera worn on your face changes how people around you experience a conversation.", "camera lens"),
        ("What comes next", "Perhaps glasses will not replace every phone. Instead, they could change which tasks need a screen, and which do not.", "smartphone street"),
    ]
    if args.multi_shot:
        from .documentary import beats
        rows = beats()
    from contextlib import ExitStack
    import tempfile
    with ExitStack() as stack:
        if args.original_score:
            from .original_score import generate
            from unittest.mock import patch
            music = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="creator-score-")))
            generate(music)
            stack.enter_context(patch.dict(os.environ, {"CREATOR_LOCAL_MUSIC": str(music)}))
        return prepare_and_render(args, rows)

def prepare_and_render(args, rows):
    if args.prepare_originals:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="creator-originals-") as temp:
            from .local_originals import prepare_originals
            with prepare_originals(Path(temp), rows):
                result = render_demo(args, rows)
    else:
        result = render_demo(args, rows)
    return result

def render_demo(args, rows):
    result = render({"title":"Could glasses replace your phone?", "format":"vertical",
        "tts":"kokoro","voice":args.voice,"stock":True,
        "scenes":[{"heading":h,"narration":n,"query":q} for h,n,q in rows]},
        args.output,1080)
    print(json.dumps(result,indent=2))
    if not 30 <= result["duration"] <= 60:
        raise SystemExit("Preview only: duration gate failed")
    # Finish and measure even when the visual gate will reject the candidate.
    # The workflow still rejects insufficient photographic coverage.
    candidate = args.output / "final.mp4"
    if args.finish:
        worker = Path(__file__).resolve().parents[1] / "remotion-worker" / "render.mjs"
        finished = args.output / "finished.mp4"
        subprocess.run(["node", str(worker), str(candidate.resolve()),
                        str(finished.resolve()), "Could glasses replace your phone?"],
                       check=True, timeout=900)
        if not finished.is_file() or finished.stat().st_size == 0:
            raise RuntimeError("Finishing did not produce an output")
        candidate = finished
    from .quality import inspect_export, inspect_audio, master_export_audio
    if args.finish:
        print(json.dumps({"finished_audio_mastering": master_export_audio(candidate, 1080, 1920)}), flush=True)
    verified = inspect_export(candidate, 1080, 1920)
    audio = inspect_audio(candidate)
    print(json.dumps({"acceptance_duration_seconds": verified["duration"], "acceptance_audio": audio}), flush=True)
    if not 30 <= verified["duration"] <= 60:
        raise RuntimeError("Candidate failed duration gate")
    if not audio["passes"]:
        raise RuntimeError(f"Candidate failed audio gate: {audio}")
    from .demo_acceptance import validate_demo
    validate_demo(result, verified, audio, hybrid=args.multi_shot)
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(candidate),
                    "-f", "null", "-"], check=True, timeout=120)
    # Publish a local acceptance receipt only after every gate and full decode.
    import hashlib
    digest = hashlib.sha256()
    with candidate.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    receipt = {"file": candidate.name, "sha256": digest.hexdigest(),
               "bytes": candidate.stat().st_size, "duration": verified["duration"],
               "width": 1080, "height": 1920, "narration": "kokoro",
               "technical_acceptance": True, "editorial_review_required": True}
    temporary = args.output / ".acceptance.json.tmp"
    temporary.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    temporary.replace(args.output / "acceptance.json")
    print("Technical demo candidate:", candidate)
    print("Review source licenses, narration and visuals manually before use. Nothing uploaded.")

if __name__ == "__main__":
    main()

