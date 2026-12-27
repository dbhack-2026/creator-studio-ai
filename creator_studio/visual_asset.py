"""Local, exact-scene handoff for operator/ChatGPT-created image keyframes.

No network, external API, arbitrary paths from MCP or text-card fallback.
Camera treatment and directed region effects are not independent semantic verification or physical simulation.
"""
import base64
import binascii
import hashlib
import io
import os
import re
import stat
from pathlib import Path

from PIL import Image, ImageOps
from .limits import cloud_mode

MAX_BYTES = 8 * 1024 * 1024
MAX_TOTAL_BYTES = 128 * 1024 * 1024
MAX_PIXELS = 12_000_000
CAMERAS = ("push", "pull", "fixed")


def validate_asset(asset):
    if cloud_mode():
        raise ValueError("Provided images are local-only")
    if not isinstance(asset, dict) or not {"file", "sha256", "origin", "camera"} <= set(asset) or set(asset) - {"file","sha256","origin","camera","motion"}:
        raise ValueError("Invalid visual asset fields")
    name, digest = asset["file"], asset["sha256"]
    if not isinstance(name, str) or not re.fullmatch(r"[0-9a-f]{64}\.(png|jpg)", name):
        raise ValueError("Visual asset must be a content-addressed PNG/JPG basename")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or not name.startswith(digest + "."):
        raise ValueError("Visual asset digest and filename must agree")
    if asset["origin"] not in ("chatgpt_generated", "operator_original"):
        raise ValueError("Only operator-attested original images are admitted")
    if asset["camera"] not in CAMERAS:
        raise ValueError("Unsupported keyframe camera treatment")
    result = dict(asset)
    if "motion" in asset:
        from .image_motion import validate_motion
        result["motion"] = validate_motion(asset["motion"])
        report=result["motion"].get("semantic_map")
        if report and report["source_sha256"]!=digest:
            raise ValueError("Semantic map must match the primary visual asset")
    return result


def _root():
    if cloud_mode():
        raise ValueError("Provided images are local-only")
    root = os.getenv("CREATOR_VISUAL_ROOT")
    if not root:
        raise ValueError("Set CREATOR_VISUAL_ROOT to a dedicated image directory")
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _decode(data):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Image exceeds size limit")
    with Image.open(io.BytesIO(data)) as im:
        if im.format not in ("PNG", "JPEG") or getattr(im, "n_frames", 1) != 1:
            raise ValueError("Only still PNG and JPEG files are supported")
        if im.width * im.height > MAX_PIXELS or min(im.size) < 256:
            raise ValueError("Image dimensions outside budget")
        ext = "png" if im.format == "PNG" else "jpg"
        im.load()
        im = ImageOps.exif_transpose(im).convert("RGB")
    return im, ext


def _read(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as f:
            if path.is_symlink() or not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise ValueError("Visual asset must be a regular non-symlink file")
            return f.read(MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError("Cannot open visual asset") from exc


def stage(data, origin="chatgpt_generated", camera="push"):
    """Bound and decode original bytes; no provider API or paid request."""
    root = _root()
    _, ext = _decode(data)
    digest = hashlib.sha256(data).hexdigest()
    ref = validate_asset(dict(file=f"{digest}.{ext}", sha256=digest, origin=origin, camera=camera))
    path = root / ref["file"]
    if path.exists() or path.is_symlink():
        if _read(path) != data:
            raise ValueError("Existing content-addressed image does not match")
        return ref
    used = sum(p.stat().st_size for p in root.iterdir() if p.is_file() and not p.is_symlink())
    if used + len(data) > MAX_TOTAL_BYTES:
        raise ValueError("Local visual asset storage limit reached")
    try:
        with path.open("xb") as f:
            f.write(data)
    except FileExistsError:
        if _read(path) != data:
            raise ValueError("Concurrent visual asset mismatch")
    return ref


def stage_base64(encoded, origin="chatgpt_generated", camera="push"):
    if not isinstance(encoded, str) or len(encoded) > 4 * ((MAX_BYTES + 2) // 3):
        raise ValueError("Invalid or oversized image payload")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid base64 image") from exc
    return stage(data, origin, camera)


def read_image(asset):
    """Decode and verify an original asset before use in the render."""
    ref = validate_asset(asset)
    data = _read(_root() / ref["file"])
    if hashlib.sha256(data).hexdigest() != ref["sha256"]:
        raise ValueError("Visual asset SHA-256 mismatch")
    image, ext = _decode(data)
    if not ref["file"].endswith("." + ext):
        raise ValueError("Visual asset extension mismatch")
    return image


def load(asset, output, size):
    """Fail closed: missing, changed, or unusable keyframes never become cards."""
    ref = validate_asset(asset)
    image = read_image(ref)
    w, h = size
    cropped_w = min(image.width, image.height * w / h)
    cropped_h = min(image.height, image.width * h / w)
    if min(cropped_w / w, cropped_h / h) < .70:
        raise ValueError("Visual asset crop resolution too low")
    image.save(output, format="PNG")
    return {"sha256": ref["sha256"], "origin": ref["origin"],
            "camera": ref["camera"], "source_dimensions": list(image.size),
            "rights": "operator_attested_original", "semantic_verified": False,
            "subject_motion_verified": False, "requires_human_review": True}


def briefs(plan):
    """Create scene-bound requests for ChatGPT; no image is generated here."""
    from .engine import validate
    p = validate(plan)
    if p.get("schema_version") != 1:
        raise ValueError("Provide Scene Plan v1")
    orientation = "vertical 9:16" if p["format"] == "vertical" else "horizontal 16:9"
    return [{"scene_id": s["scene_id"], "narration": s["narration"],
             "subject": s["subject"], "action": s["action"], "setting": s["setting"],
             "image_brief": f"Create an original cinematic {orientation} documentary illustration of "
                            f"{s['subject']}, {s['action']}, in {s['setting']}. "
                            "Use recognizable objects, clear visual depth, and coherent lighting. "
                            "No text, logos or watermarks; keep the lower 20 percent caption-safe. "
                            "Do not invent factual details; conceptual depictions must remain illustrative.",
             "camera_suggestion": "push", "review_required": True}
            for s in p["scenes"]]


def main():
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--origin", choices=["chatgpt_generated","operator_original"], default="chatgpt_generated")
    parser.add_argument("--camera", choices=CAMERAS, default="push")
    args = parser.parse_args()
    print(json.dumps(stage(_read(args.image), args.origin, args.camera), indent=2))


if __name__ == "__main__":
    main()
