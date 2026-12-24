"""Hash-pinned local voice recordings, with optional operator-supplied phrase timing."""
import hashlib
import io
import os
import re
import stat
import wave
from pathlib import Path

from .limits import cloud_mode

MAX_BYTES = 4 * 1024 * 1024


def validate_asset(asset, narration):
    if cloud_mode():
        raise ValueError("Recorded narration is local-only")
    if not isinstance(asset, dict) or set(asset) - {"file", "sha256", "chunks"}:
        raise ValueError("Invalid narration asset fields")
    name, digest = asset.get("file"), asset.get("sha256")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.wav", name):
        raise ValueError("Narration asset must be a WAV basename")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Narration asset requires lowercase SHA-256")
    result = {"file": name, "sha256": digest}
    if "chunks" in asset:
        chunks = asset["chunks"]
        if not isinstance(chunks, list) or not 2 <= len(chunks) <= 42:
            raise ValueError("Narration timing requires 2–42 chunks")
        normalized = []
        for chunk in chunks:
            if not isinstance(chunk, dict) or set(chunk) != {"text", "samples"}:
                raise ValueError("Invalid narration timing chunk")
            text, samples = chunk["text"], chunk["samples"]
            if (not isinstance(text, str) or not text.strip() or len(text) > 350
                    or any(ord(c) < 32 for c in text)
                    or type(samples) is not int or not 1 <= samples <= 1440000):
                raise ValueError("Invalid narration timing chunk")
            normalized.append({"text": " ".join(text.split()), "samples": samples})
        if " ".join(c["text"] for c in normalized) != narration:
            raise ValueError("Narration timing text must exactly cover scene narration")
        result["chunks"] = normalized
    return result


def load(asset, narration, output):
    """Read once, validate immutable bytes, then snapshot. Never fall back to TTS."""
    asset = validate_asset(asset, narration)
    root = os.getenv("CREATOR_NARRATION_ROOT")
    if not root:
        raise ValueError("Set CREATOR_NARRATION_ROOT for recorded narration")
    path = Path(root).resolve() / asset["file"]
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            if path.is_symlink() or not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Narration asset must be a regular non-symlink file")
            data = stream.read(MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError("Cannot open narration asset") from exc
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != asset["sha256"]:
        raise ValueError("Narration asset size or SHA-256 mismatch")
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            rate, frames = wav.getframerate(), wav.getnframes()
            if (wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != "NONE"
                    or not 16000 <= rate <= 48000 or not .65 <= frames/rate <= 30):
                raise ValueError("Narration requires mono PCM16 WAV, 16–48 kHz, .65–30 seconds")
            pcm = wav.readframes(frames)
            if len(pcm) != frames * 2 or not any(pcm):
                raise ValueError("Narration asset has truncated or silent PCM")
    except (wave.Error, EOFError) as exc:
        raise ValueError("Invalid WAV narration") from exc
    chunks = asset.get("chunks", [])
    if chunks and sum(c["samples"] for c in chunks) != frames:
        raise ValueError("Narration timing sample counts must cover the WAV exactly")
    timings = [(c["text"], c["samples"]/rate) for c in chunks]
    output.write_bytes(data)
    return timings, {"source": "operator_recorded_wav", "sha256": asset["sha256"],
                     "sample_rate": rate, "sample_frames": frames, "duration_seconds": frames/rate,
                     "timing_origin": "operator_supplied_sample_map" if chunks else "estimated_within_recording",
                     "spoken_text_verified": False, "word_alignment_verified": False}
