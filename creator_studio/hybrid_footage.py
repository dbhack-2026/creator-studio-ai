"""Bounded, local, cleared-footage alternatives to authored animation.

Only shot-bound operator-reviewed handoffs enter this path. Pixel scores and
motion residuals are provisional signals; neither proves real-world footage,
rights, factual accuracy, or purposeful motion.
"""
import json
import math
import subprocess
import requests
from pathlib import Path

from PIL import Image
from . import web_handoff, commons_reference
from .frame_motion import sample_shot
from .quality import scene_filter
from .semantic import assess_editorial_clip
from .visual_plan import contextual_rank

INPUT_OPTIONS = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm"]
MAX_ATTEMPTS = 2
MAX_SECONDS = 8


def _run(args, timeout=20):
    return subprocess.run(args, check=True, capture_output=True, timeout=timeout).stdout


def _probe(path):
    return json.loads(_run(["ffprobe", "-v", "error", *INPUT_OPTIONS,
        "-select_streams", "v:0", "-show_entries",
        "stream=width,height,codec_name,duration,nb_frames:format=duration",
        "-of", "json", str(path)], 10))


def _prepare(source, edit, seconds, size):
    info = _probe(source)
    stream = info["streams"][0]
    width, height = stream["width"], stream["height"]
    duration = float(info["format"]["duration"])
    if (stream["codec_name"] not in ("h264", "hevc", "vp8", "vp9", "av1")
            or not 480 <= min(width, height) <= max(width, height) <= 3840
            or not seconds <= duration < 600):
        raise ValueError("Footage outside admitted dimensions or duration")
    # Decode only the exact initial edit, strip every other stream, and
    # normalize the real output crop before semantic and motion verification.
    _run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", "-threads", "1",
          *INPUT_OPTIONS, "-i", str(source), "-map", "0:v:0", "-an", "-sn", "-dn",
          "-filter_threads", "1", "-vf", scene_filter(*size, animated=False),
          "-frames:v", str(round(seconds * 30)), "-c:v", "libx264",
          "-threads", "2", "-preset", "veryfast", "-crf", "23", "-fs", str(web_handoff.MAX_BYTES), str(edit)], 60)
    result = _probe(edit)["streams"][0]
    if (int(result["nb_frames"]) != round(seconds * 30)
            or abs(float(result["duration"]) - seconds) > .01
            or (result["width"], result["height"]) != size
            or not 0 < edit.stat().st_size <= web_handoff.MAX_BYTES):
        raise ValueError("Incomplete normalized edit")


def _frames(edit, seconds, scratch):
    frames = []
    try:
        for fraction in (.15, .5, .85):
            scratch.unlink(missing_ok=True)
            _run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-threads", "1",
                  "-ss", f"{seconds*fraction:.6f}", "-i", str(edit),
                  "-frames:v", "1", "-vf", "scale=360:-2", str(scratch)])
            with Image.open(scratch) as frame:
                frames.append(frame.convert("RGB"))
        return frames
    finally:
        scratch.unlink(missing_ok=True)


def choose_footage(entries, scene, verifier, used, fallback, output, seconds, size, cut_seconds=None, *, reference_discovery=None):
    """Return (chosen match, semantic evidence, audit), with fail-closed fallback.

    Only the existing exact-reference API may acquire external bytes.
    Never fetch an extracted URL, loop short clips, or replace a stronger motion proxy.
    Source identities are consumed by the caller only after selection.
    """
    report = {"method": "shot_bound_cropped_handoff_v1", "chosen": "explainer",
              "attempts": [], "requires_human_review": True,
              "purposeful_motion_verified": False}
    if verifier is None or not (entries or reference_discovery) or not math.isfinite(seconds) or not .8 <= seconds <= MAX_SECONDS:
        report["reason"] = "no_admitted_handoff_or_verifier"
        return None, None, report
    matches = [m for m in web_handoff.candidates(entries, scene["query"], scene["narration"])
               if m["source"] not in used]
    # Local handoffs retain priority. Exact-reference discovery is already
    # shot-bound, bounded render-wide, and rights-checked by the official API.
    if reference_discovery is not None and len(matches) < MAX_ATTEMPTS:
        matches.extend(m for m in reference_discovery.discover(scene["query"], scene["narration"])
                       if m["source"] not in used and m.get("acquisition") == "commons_exact_reference")
    if not matches:
        report["reason"] = "no_unused_shot_bound_handoff"
        return None, None, report
    baseline = sample_shot(fallback, 0, seconds, authored_cut_seconds=cut_seconds)
    report["baseline_candidate_seconds"] = baseline["candidate_seconds"]
    if baseline["status"] != "sampled":
        report["reason"] = "fallback_motion_unavailable"
        return None, None, report
    source = output.with_suffix(".input.mp4")
    scratch = output.with_suffix(".frame.png")
    selected = False
    ranked = (contextual_rank([m for m in matches if m.get("provider") == "web_handoff"], scene["query"], scene["narration"])
              + contextual_rank([m for m in matches if m.get("provider") == "commons"], scene["query"], scene["narration"]))
    for match in ranked[:MAX_ATTEMPTS]:
        stage = "integrity"
        attempt = {k:match[k] for k in ("asset_sha256","provider_sha1","acquisition") if k in match}
        report["attempts"].append(attempt)
        try:
            if match.get("provider") == "commons" and match.get("acquisition") == "commons_exact_reference":
                commons_reference.download_verified(match, source)
                attempt["asset_sha256"] = match["asset_sha256"]
            else:
                web_handoff.copy_verified(match, source)
            stage = "normalize"
            _prepare(source, output, seconds, size)
            stage = "semantics"
            evidence = assess_editorial_clip(_frames(output, seconds, scratch),
                                              scene["query"], scene["narration"], verifier)
            if not evidence["accepted"]:
                raise ValueError("Rejected cropped frames")
            stage = "motion"
            motion = sample_shot(output, 0, seconds)
            attempt["candidate_seconds"] = motion["candidate_seconds"]
            if (motion["status"] != "sampled"
                    or motion["candidate_seconds"] < .60 * seconds
                    or motion["candidate_seconds"] < baseline["candidate_seconds"]):
                raise ValueError("Insufficient decoded motion evidence")
            selected = True
            attempt["status"] = "selected"
            report["chosen"] = "footage"
            return match, evidence, report
        except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, subprocess.SubprocessError, requests.RequestException):
            attempt.update(status="rejected", stage=stage)
        finally:
            source.unlink(missing_ok=True)
            if not selected:
                output.unlink(missing_ok=True)
    report["reason"] = "no_candidate_passed"
    return None, None, report
