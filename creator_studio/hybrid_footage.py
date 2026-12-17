"""Bounded, local, cleared-footage alternatives to authored animation.

Only shot-bound operator-reviewed handoffs enter this path. Pixel scores and
motion residuals are provisional signals; neither proves real-world footage,
rights, factual accuracy, or purposeful motion.
"""
import json
import math
import subprocess
import tempfile
import requests
from pathlib import Path

from PIL import Image
from . import web_handoff, commons_reference
from .frame_motion import sample_shot
from .quality import scene_filter, caption_filter
from .caption_placement import plan_caption_placement
from .semantic import assess_editorial_clip
from .visual_plan import contextual_rank

INPUT_OPTIONS = ["-protocol_whitelist", "file,pipe", "-format_whitelist", "mov,matroska,webm"]
MAX_ATTEMPTS = 2
MAX_SECONDS = 8
MAX_SEGMENTS = 2


def _run(args, timeout=20):
    return subprocess.run(args, check=True, capture_output=True, timeout=timeout).stdout


def _probe(path):
    return json.loads(_run(["ffprobe", "-v", "error", *INPUT_OPTIONS,
        "-select_streams", "v:0", "-show_entries",
        "stream=width,height,codec_name,duration,nb_frames:format=duration",
        "-of", "json", str(path)], 10))


def _segment_starts(duration, seconds):
    # Keep the successful initial edit unchanged. A second non-overlapping
    # window when possible, otherwise the latest complete window, is tried
    # only on editorial failure. Quantize to output-frame boundaries.
    if not math.isfinite(duration) or not seconds <= duration < 600:
        raise ValueError("Footage outside admitted duration")
    # Leave 150 ms of decode headroom: container duration can exceed
    # usable video time at a fractional frame rate. Never pad an edit.
    latest = math.floor((duration - seconds - .15) * 30) / 30
    return [0.0, latest] if latest >= 1.0 else [0.0]


def _prepare(source, edit, seconds, size, start=0.0):
    info = _probe(source)
    stream = info["streams"][0]
    width, height = stream["width"], stream["height"]
    duration = float(info["format"]["duration"])
    if (stream["codec_name"] not in ("h264", "hevc", "vp8", "vp9", "av1")
            or not 480 <= min(width, height) <= max(width, height) <= 3840
            or not seconds <= duration < 600
            or not math.isfinite(start) or not 0 <= start <= duration - seconds + 1e-8):
        raise ValueError("Footage outside admitted dimensions or duration")
    # Decode only the exact selected edit, strip every other stream, and
    # normalize the real output crop before semantic and motion verification.
    _run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", "-threads", "1",
          *INPUT_OPTIONS, "-ss", f"{start:.6f}", "-i", str(source), "-map", "0:v:0", "-an", "-sn", "-dn",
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


def captioned_evidence(edit, seconds, size, caption_lines, subject_safe, scene, verifier):
    """Predict final subtitle appearance on a bounded decoded candidate.

    Use the renderer's internal cue generator and the same libass styles.
    This is preflight, not proof of the final timeline: the export audit
    independently checks actual committed frames after concatenation.
    """
    with tempfile.TemporaryDirectory(prefix="footage-caption-check-", dir=Path(edit).resolve().parent) as tmp:
        root = Path(tmp)
        segment = root / "segment-01.mp4"
        # No untrusted filter paths: all subtitle filenames are fixed and
        # created inside our private temporary directory.
        segment.hardlink_to(Path(edit).resolve())
        (root / "captions.srt").write_text("\n".join(caption_lines), encoding="utf-8")
        vf = caption_filter(size[1] > size[0])
        if subject_safe and size[1] > size[0]:
            placement = plan_caption_placement(root, [segment.name], [seconds])
            if placement["status"] == "positioned":
                vf = "ass=captions_positioned.ass"
        output = root / "captioned.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                        "-threads", "1", *INPUT_OPTIONS, "-i", segment.name,
                        "-map", "0:v:0", "-an", "-sn", "-dn", "-filter_threads", "1",
                        "-vf", vf, "-frames:v", str(round(seconds*30)),
                        "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                        "-crf", "22", "-fs", str(web_handoff.MAX_BYTES), output.name],
                       cwd=root, check=True, capture_output=True, timeout=60)
        result = _probe(output)["streams"][0]
        if int(result["nb_frames"]) != round(seconds*30):
            raise ValueError("Incomplete caption preflight")
        return assess_editorial_clip(_frames(output, seconds, root / "sample.png"),
                                    scene["query"], scene["narration"], verifier)


def choose_footage(entries, scene, verifier, used, fallback, output, seconds, size, cut_seconds=None, *, reference_discovery=None, caption_lines=None, subject_safe=False):
    """Return (chosen match, semantic evidence, audit), with fail-closed fallback.

    Only the existing exact-reference API may acquire external bytes.
    Never fetch an extracted URL, loop short clips, or replace a stronger motion proxy.
    Source identities are consumed by the caller only after selection.
    """
    report = {"method": "shot_bound_cropped_handoff_segments_v3", "chosen": "explainer",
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
            duration = float(_probe(source)["format"]["duration"])
            attempt["segments"] = []
            for offset in _segment_starts(duration, seconds)[:MAX_SEGMENTS]:
                segment = {"start_seconds": round(offset, 6), "duration_seconds": seconds}
                attempt["segments"].append(segment)
                try:
                    stage = "normalize"
                    _prepare(source, output, seconds, size, offset)
                    stage = "semantics"
                    evidence = assess_editorial_clip(_frames(output, seconds, scratch),
                                                      scene["query"], scene["narration"], verifier)
                    segment["semantic_evidence"] = evidence
                    if not evidence["accepted"]:
                        raise ValueError("Rejected cropped frames")
                    stage = "motion"
                    motion = sample_shot(output, 0, seconds)
                    segment["candidate_seconds"] = motion["candidate_seconds"]
                    attempt["candidate_seconds"] = motion["candidate_seconds"]
                    if (motion["status"] != "sampled"
                            or motion["candidate_seconds"] < .60 * seconds
                            or motion["candidate_seconds"] < baseline["candidate_seconds"]):
                        raise ValueError("Insufficient decoded motion evidence")
                    if caption_lines is not None:
                        stage = "caption_semantics"
                        captioned = captioned_evidence(output, seconds, size, caption_lines,
                                                      subject_safe, scene, verifier)
                        segment["captioned_semantic_evidence"] = captioned
                        if not captioned["accepted"]:
                            raise ValueError("Rejected captioned candidate")
                    selected = True
                    segment["status"] = "selected"
                    attempt["status"] = "selected"
                    report["chosen"] = "footage"
                    report["source_start_seconds"] = round(offset, 6)
                    report["source_end_seconds"] = round(offset + seconds, 6)
                    return match, evidence, report
                except (ValueError, RuntimeError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
                    segment.update(status="rejected", stage=stage)
                    output.unlink(missing_ok=True)
                    # Invalid media or decoding failure is not an invitation
                    # for additional expensive probes.
                    if stage == "normalize":
                        raise
            raise ValueError("No source window passed")
        except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, subprocess.SubprocessError, requests.RequestException):
            attempt.update(status="rejected", stage=stage)
        finally:
            source.unlink(missing_ok=True)
            if not selected:
                output.unlink(missing_ok=True)
    report["reason"] = "no_candidate_passed"
    return None, None, report
