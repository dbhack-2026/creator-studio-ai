"""Hash-pinned local voice recordings, with optional operator-supplied phrase timing."""
import base64
import binascii
import fcntl
import tempfile
import hashlib
import io
import os
import re
import stat
import wave
from pathlib import Path

from .limits import cloud_mode

MAX_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 128 * 1024 * 1024
ORIGINS = ('operator_recorded', 'operator_supplied', 'chatgpt_generated')


def validate_asset(asset, narration):
    if cloud_mode():
        raise ValueError("Recorded narration is local-only")
    if not isinstance(asset, dict) or set(asset) - {"file", "sha256", "chunks", "origin"}:
        raise ValueError("Invalid narration asset fields")
    name, digest = asset.get("file"), asset.get("sha256")
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.wav", name):
        raise ValueError("Narration asset must be a WAV basename")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("Narration asset requires lowercase SHA-256")
    result = {"file": name, "sha256": digest}
    if "origin" in asset:
        if asset["origin"] not in ORIGINS:
            raise ValueError("Unsupported narration origin")
        result["origin"] = asset["origin"]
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


def _root():
    if cloud_mode():
        raise ValueError("Recorded narration is local-only")
    root = os.getenv("CREATOR_NARRATION_ROOT")
    if not root:
        raise ValueError("Set CREATOR_NARRATION_ROOT for recorded narration")
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _read(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            if path.is_symlink() or not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("Narration asset must be a regular non-symlink file")
            return stream.read(MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError("Cannot open narration asset") from exc


def _decode(data, chunks):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Narration asset size outside budget")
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
    if chunks and sum(c["samples"] for c in chunks) != frames:
        raise ValueError("Narration timing sample counts must cover the WAV exactly")
    return rate, frames


def stage(data, narration, *, origin="operator_supplied", chunks=None):
    """Stage immutable exact bytes under their digest, not a caller path."""
    from .scene_contract import _text
    narration = _text(narration, "narration", 350)
    root = _root()
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Narration asset size outside budget")
    digest = hashlib.sha256(data).hexdigest()
    asset = validate_asset({"file":digest+".wav","sha256":digest,"origin":origin,
                            **({"chunks":chunks} if chunks is not None else {})}, narration)
    _decode(data, asset.get("chunks", []))
    path = root / asset["file"]
    fd = os.open(root / ".stage.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if path.exists() or path.is_symlink():
            if _read(path) != data:
                raise ValueError("Existing content-addressed narration does not match")
            return asset
        used = sum(p.stat().st_size for p in root.iterdir() if p.is_file() and not p.is_symlink())
        if used + len(data) > MAX_TOTAL_BYTES:
            raise ValueError("Local narration asset storage limit reached")
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as temp:
            temp_path = Path(temp.name)
            try:
                temp.write(data)
                temp.flush()
                os.fsync(temp.fileno())
                os.link(temp_path, path, follow_symlinks=False)
            finally:
                temp_path.unlink(missing_ok=True)
    return asset


def stage_base64(encoded, narration, *, origin="operator_supplied", chunks=None):
    if not isinstance(encoded,str) or len(encoded)>4*((MAX_BYTES+2)//3):
        raise ValueError("Narration base64 outside budget")
    try:
        data=base64.b64decode(encoded, validate=True)
    except (ValueError,binascii.Error) as exc:
        raise ValueError("Invalid narration base64") from exc
    return stage(data,narration,origin=origin,chunks=chunks)


def load(asset, narration, output):
    """Read once, validate immutable bytes, then snapshot. Never fall back to TTS."""
    asset = validate_asset(asset, narration)
    path = _root() / asset["file"]
    data = _read(path)
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != asset["sha256"]:
        raise ValueError("Narration asset size or SHA-256 mismatch")
    rate, frames = _decode(data, asset.get("chunks", []))
    chunks = asset.get("chunks", [])
    timings = [(c["text"], c["samples"]/rate) for c in chunks]
    output.write_bytes(data)
    return timings, {"source": {"chatgpt_generated":"chatgpt_generated_wav","operator_supplied":"operator_supplied_wav"}.get(asset.get("origin"),"operator_recorded_wav"), "sha256": asset["sha256"],
                     "sample_rate": rate, "sample_frames": frames, "duration_seconds": frames/rate,
                     "timing_origin": "operator_supplied_sample_map" if chunks else "estimated_within_recording",
                     "spoken_text_verified": False, "word_alignment_verified": False}
