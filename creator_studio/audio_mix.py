"""Local-only operator supplied music, mixed under narration."""
from pathlib import Path
import json

def music_config(root):
    root = Path(root).resolve()
    meta = json.loads((root/"music.json").read_text(encoding="utf-8"))
    path = (root/meta["file"]).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() not in {".wav",".mp3",".flac"} or not path.is_file() or path.stat().st_size > 30*1024*1024:
        raise ValueError("Invalid music file")
    if meta.get("license") not in {"original","CC0","CC-BY-4.0"} or not meta.get("source") or not meta.get("photographer"):
        raise ValueError("Music attribution required")
    return path, {k:meta[k] for k in ("license","source","photographer")}

def mix_filter(seconds):
    fade = min(1.0, seconds/3)
    return ("[0:a]aformat=sample_rates=48000:channel_layouts=mono,asplit=2[voice][key];"
            "[1:a]aformat=sample_rates=48000:channel_layouts=mono,volume=0.16,"
            f"atrim=duration={seconds:.3f},afade=t=in:d={fade:.3f},afade=t=out:st={seconds-fade:.3f}:d={fade:.3f}[bed];"
            "[bed][key]sidechaincompress=threshold=0.025:ratio=6:attack=20:release=350[duck];"
            "[voice][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[out]")


def repair_encoded_peak(final, joined, music, seconds, width, height):
    """One local AAC true-peak repair, only for an otherwise valid loudness.

    AAC encoding can create intersample overshoot after loudnorm. Rebuild the
    audio from the pre-master sources (not a second generation of final AAC),
    apply a conservative oversampled limiter and copy the existing video.
    Never replace the export unless the independently decoded result passes.
    """
    import math
    import subprocess
    import tempfile
    from .quality import inspect_audio, inspect_export

    final, joined = Path(final), Path(joined)
    try:
        before = inspect_audio(final)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return {"before": None, "after": None, "status": "measurement_failed"}
    result = {"before": before, "after": before, "status": "unchanged"}
    peak, loudness = before["true_peak_dbtp"], before["integrated_lufs"]
    if before["passes"]:
        return result
    if (peak is None or loudness is None or peak <= -.5 or
            not -20 <= loudness <= -12 or not math.isfinite(seconds) or
            not 0 < seconds < 600):
        return {**result, "status": "not_eligible"}
    # Loudnorm's dynamic stage outputs 192kHz; ensure this explicitly for
    # the limiter. Disable auto make-up gain and compensate its latency.
    limiter = "aresample=192000,alimiter=limit=0.708:attack=5:release=50:level=false:latency=true"
    with tempfile.TemporaryDirectory(prefix="peak-repair-", dir=final.parent) as tmp:
        audio = Path(tmp)/"master.m4a"
        candidate = Path(tmp)/"candidate.mp4"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-filter_threads", "1",
               "-filter_complex_threads", "1", "-i", str(joined)]
        if music is not None:
            cmd += ["-stream_loop", "-1", "-i", str(music), "-filter_complex",
                    mix_filter(seconds)+";[out]"+limiter+"[master]", "-map", "[master]"]
        else:
            cmd += ["-map", "0:a:0", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,"+limiter]
        cmd += ["-vn", "-c:a", "aac", "-ar", "48000", "-ac", "1", str(audio)]
        try:
            subprocess.run(cmd, check=True, timeout=120)
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(final),
                            "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0",
                            "-c", "copy", "-movflags", "+faststart", str(candidate)],
                           check=True, timeout=120)
            after = inspect_audio(candidate)
            old_quality = inspect_export(final, width, height)
            new_quality = inspect_export(candidate, width, height)
            if (after["passes"] and abs(new_quality["duration"]-old_quality["duration"]) <= .05):
                candidate.replace(final)
                return {"before": before, "after": after, "status": "repaired"}
            return {**result, "status": "repair_rejected", "candidate_audio": after}
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return {**result, "status": "repair_failed"}
