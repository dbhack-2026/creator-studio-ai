"""Optional scene-local narration beats measured from existing TTS PCM output."""
import re
import subprocess
import tempfile
import wave
from pathlib import Path

from .direction_profile import feature
from .still_direction import requested_camera
from . import causal_direction

# Commas alone often occur in lists. Split only at explicit discourse cues,
# or an independently recognized context/detail pair. Semicolons are stronger.
_BOUNDARY = re.compile(r"[,;]\s+")
_CUE = re.compile(r"^(?:then|next|finally|afterwards?|meanwhile|whereas|in contrast|as a result|however)\b", re.I)
_MAX_BEATS = 3
_MAX_SECONDS = 30


def enabled(scene, profile=None):
    return (scene.get("media_strategy") == "adaptive"
            and feature(profile, "CREATOR_MEASURED_BEATS"))


def plan_beats(text, profile=None):
    """Return complete, ordered spoken phrases or no safe proposed split."""
    text = " ".join(text.split())
    if not 6 <= len(text.split()) <= 42 or len(text) > 350:
        return []
    if causal_direction.enabled(profile) and (direction := causal_direction.parse(text)):
        parts = direction["phrases"]
        if all(len(part.split()) >= 3 for part in parts) and " ".join(parts) == text:
            return parts
    cuts = []
    for boundary in _BOUNDARY.finditer(text):
        end = boundary.start() + 1
        left, right = text[:end], text[boundary.end():]
        context_detail = (
            requested_camera({"narration": left}, 3, False) == ("pull", "explicit_context")
            and requested_camera({"narration": right}, 3, False) == ("push", "explicit_detail"))
        if boundary.group()[0] == ";" or _CUE.match(right) or context_detail:
            cuts.append(end)
    if not 1 <= len(cuts) < _MAX_BEATS:
        return []
    parts = [text[a:b].strip() for a, b in zip([0, *cuts], [*cuts, len(text)])]
    if any(len(part.split()) < 3 for part in parts):
        return []
    if " ".join(parts) != text:
        return []
    return parts


def synthesize(text, output, speak, profile=None):
    """Use existing TTS per declared beat; join unmodified mono PCM samples.

    The callback writes an ordinary PCM WAV. No new model or voice is used.
    The entire proposal is discarded on failed synthesis/format/length checks.
    Return (timings, evidence); callers retain the original whole-scene path
    when no measured proposal succeeds.
    """
    parts = plan_beats(text, profile)
    if not parts:
        return None, {"method": "unchanged", "reason": "no_safe_clause_split"}
    output = Path(output)
    try:
        with tempfile.TemporaryDirectory(prefix="speech-beats-", dir=output.parent) as folder:
            folder = Path(folder)
            params = None
            frames, timings, total = [], [], 0.
            for i, part in enumerate(parts):
                chunk = folder / f"beat-{i}.wav"
                speak(part, chunk)
                with wave.open(str(chunk), "rb") as source:
                    current = (source.getnchannels(), source.getsampwidth(),
                               source.getframerate(), source.getcomptype())
                    count = source.getnframes()
                    if (current[0:2] != (1, 2) or not 16000 <= current[2] <= 48000
                            or current[3] != "NONE" or (params is not None and params != current)):
                        raise ValueError("Unsupported or inconsistent speech PCM")
                    seconds = count / current[2]
                    if seconds < .65 or total + seconds > _MAX_SECONDS:
                        raise ValueError("Beat duration outside budget")
                    data = source.readframes(count)
                    if len(data) != count * 2 or not any(data):
                        raise ValueError("Truncated or silent speech PCM")
                    params = current
                    frames.append(data)
                    timings.append((part, seconds))
                    total += seconds
            combined = folder / "combined.wav"
            with wave.open(str(combined), "wb") as target:
                target.setnchannels(1)
                target.setsampwidth(2)
                target.setframerate(params[2])
                target.writeframes(b"".join(frames))
            combined.replace(output)
        return timings, {"method": "measured_independent_clause_pcm",
                         "beat_count": len(timings),
                         "beat_seconds": [round(seconds, 6) for _, seconds in timings],
                         "word_alignment_verified": False}
    except (OSError, ValueError, RuntimeError, wave.Error, EOFError, subprocess.SubprocessError):
        return None, {"method": "unchanged", "reason": "clause_synthesis_unavailable"}
