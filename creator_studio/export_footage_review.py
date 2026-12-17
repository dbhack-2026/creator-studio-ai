"""Local independent review of final, captioned external-footage pixels.

This is a conservative sampled semantic proxy and provenance cross-check, not
a certificate of relevance, purposeful motion, factual accuracy or licensing.
No network, models downloads or production-profile changes.
"""
import io
import json
import math
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image

from . import web_handoff
from .semantic import assess_editorial_clip

MAX_SHOTS = 8
MAX_AUDIT_SECONDS = 90
MAX_CROP_TILE_ERROR = 32
MIN_CROP_AGREEMENT = .75
FRACTIONS = (.15, .5, .85)
INPUT = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm"]


def _run(args):
    return subprocess.run(args, capture_output=True, check=True, timeout=20).stdout


def _duration(video):
    data = json.loads(_run(["ffprobe", "-v", "error", *INPUT,
                           "-show_entries", "format=duration", "-of", "json", str(video)]))
    value = float(data["format"]["duration"])
    if not math.isfinite(value) or not 0 < value <= 120:
        raise ValueError("Export outside audit duration")
    return value


def _frames(video, start, length, size=None):
    frames = []
    vf = "scale=360:-2" if size is None else (f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,crop={size[0]}:{size[1]}")
    for fraction in FRACTIONS:
        raw = _run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1",
                    *INPUT, "-ss", f"{start + fraction * length:.6f}", "-i", str(video),
                    "-map", "0:v:0", "-frames:v", "1", "-filter_threads", "1",
                    "-vf", vf, "-f", "image2pipe", "-c:v", "png", "-threads", "1", "-"])
        with Image.open(io.BytesIO(raw)) as image:
            frames.append(image.convert("RGB"))
    return frames


def _provenance(shot, scene, entries, credits, frames, length):
    """Match the original admitted handoff independently, including byte hash."""
    key = web_handoff.shot_key(scene["query"], scene["narration"])
    if shot.get("asset_provider") != "web_handoff" or shot.get("shot_key") != key:
        return False
    fields = {"asset_source": "source", "asset_license": "license", "asset_license_url": "license_url",
              "asset_creator": "photographer", "asset_sha256": "asset_sha256",
              "asset_bytes": "asset_bytes", "acquisition": "acquisition", "rights_review": "rights_review"}
    matches = [item for item in entries if item.get("shot_key") == key
               and all(shot.get(a) == item.get(b) and item.get(b) is not None for a, b in fields.items())]
    if len(matches) != 1:
        return False
    item = matches[0]
    if (item.get("acquisition") != "official_download" or item.get("rights_review") != "operator_attested"
            or not web_handoff.source_allowed(item["source"], item["license"], item["license_url"])
            or not any(all(c.get(k) == item[k] for k in ("source", "license", "license_url", "photographer"))
                       for c in credits)):
        return False
    # Re-read the admitted local bytes with the existing symlink/size/digest
    # protections, rather than trusting the renderer's report of verification.
    with tempfile.TemporaryDirectory(prefix="export-source-review-") as folder:
        source = Path(folder) / "verified.mp4"
        web_handoff.copy_verified(item, source)
        offset = shot.get("footage_alternative_decision", {}).get("source_start_seconds", 0)
        if not isinstance(offset, (int, float)) or not math.isfinite(offset) or not 0 <= offset <= 600:
            return False
        originals = _frames(source, offset, length, frames[0].size)
    # Coarse crop correspondence, tolerant of captions and compression. This
    # is a sampled consistency check, not cryptographic proof of derivation.
    agreements = []
    for original, exported in zip(originals, frames):
        a = list(original.resize((12, 12), Image.Resampling.BOX).getdata())
        b = list(exported.resize((12, 12), Image.Resampling.BOX).getdata())
        agreements.append(round(sum(max(abs(x-y) for x, y in zip(p, q)) <= MAX_CROP_TILE_ERROR
                                    for p, q in zip(a, b)) / len(a), 4))
    return agreements


def review_export_footage(video, shots, scenes, entries, credits, verifier):
    report = {"status": "unavailable", "method": "final_export_three_frame_handoff_v1",
              "scope": "local_operator_reviewed_footage_only", "requires_human_review": True,
              "sample_fractions": list(FRACTIONS), "minimum_source_crop_agreement": MIN_CROP_AGREEMENT,
              "confidence": "provisional_sampled_proxy",
              "relevance_verified": False, "rights_verified": False,
              "sampled_pass_screen_fraction": None, "shots": []}
    try:
        duration = _duration(video)
        if len(shots) != len(scenes) or not shots or len(shots) > 30:
            raise ValueError("Invalid timeline")
        lengths = [float(s["duration_seconds"]) for s in shots]
        if (any(not math.isfinite(n) or n <= 0 for n in lengths)
                or abs(sum(lengths) - duration) > .15
                or any(s.get("scene_index") != i for i, s in enumerate(shots))):
            raise ValueError("Timeline does not match export")
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        report["reason"] = "invalid_export_or_timeline"
        return report
    report.update(duration_seconds=duration, external_screen_seconds=0.0)
    passed, start, count = 0.0, 0.0, 0
    seen = set()
    deadline = time.monotonic() + MAX_AUDIT_SECONDS
    for shot, scene, length in zip(shots, scenes, lengths):
        if (shot.get("kind") in ("stock_footage", "licensed_photo")
                or shot.get("asset_license") not in (None, "original")
                or shot.get("asset_provider") == "web_handoff"):
            row = {"scene_index": shot["scene_index"], "start_seconds": round(start, 6),
                   "duration_seconds": length, "status": "unavailable"}
            report["shots"].append(row)
            report["external_screen_seconds"] += length
            count += 1
            if count > MAX_SHOTS or verifier is None or time.monotonic() >= deadline:
                row["reason"] = "audit_budget_or_model_unavailable"
            elif shot.get("asset_provider") != "web_handoff" or shot.get("kind") != "stock_footage":
                row["reason"] = "unsupported_provenance"
            else:
                try:
                    source = shot.get("asset_sha256")
                    frames = _frames(video, start, length)
                    correspondence = _provenance(shot, scene, entries, credits, frames, length)
                    if source in seen or not correspondence:
                        row.update(status="rejected", reason="provenance_mismatch_or_repeat")
                    else:
                        seen.add(source)
                        row["provenance"] = "source_bytes_and_attestation_matched"
                        evidence = assess_editorial_clip(frames,
                                                        scene["query"], scene["narration"], verifier)
                        row["semantic_evidence"] = evidence
                        row["source_crop_agreement"] = correspondence
                        if evidence["accepted"] and min(correspondence) >= MIN_CROP_AGREEMENT:
                            row["status"] = "sampled_pass"
                            passed += length
                        else:
                            row.update(status="rejected", reason="exported_frame_semantic_gate" if not evidence["accepted"] else "source_crop_mismatch")
                except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError):
                    row.update(status="unavailable", reason="source_or_export_review_failed")
        start += length
    report["external_screen_seconds"] = round(report["external_screen_seconds"], 6)
    report["sampled_pass_screen_seconds"] = round(passed, 6)
    report["sampled_pass_screen_fraction"] = round(min(passed, duration) / duration, 6)
    statuses = {row["status"] for row in report["shots"]}
    report["status"] = ("not_applicable" if not statuses else "rejected" if "rejected" in statuses
                        else "incomplete" if "unavailable" in statuses else "sampled_pass")
    return report
