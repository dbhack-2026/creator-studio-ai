"""Pure render settings and export checks for the local CPU pipeline."""
import json
import math
import subprocess
from pathlib import Path
from .still_direction import CAMERAS, ZOOM


def frame_duration(seconds: float, fps: int = 30) -> float:
    if not math.isfinite(seconds) or seconds <= 0 or fps <= 0:
        raise ValueError("Invalid media duration or frame rate")
    return max(1.0, math.ceil(seconds * fps) / fps)


def scene_filter(width: int, height: int, animated: bool, variant: int = 0, seconds: float = 6.0, *, crop_anchor: float = .5, still_camera=None) -> str:
    base = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    if crop_anchor not in (0., .5, 1.) or isinstance(crop_anchor, bool):
        raise ValueError("Unsupported horizontal frame composition")
    if crop_anchor != .5:
        base += f":x=(iw-ow)*{crop_anchor:.1f}:y=(ih-oh)/2"
    if still_camera is not None:
        if still_camera not in CAMERAS or crop_anchor != .5:
            raise ValueError("Unsupported directed still camera")
        animated = still_camera != "fixed"
    if animated:
        # Oversample before zooming to reduce integer-position jitter.
        frames = max(1, round(frame_duration(seconds) * 30) - 1)
        # Smoothstep gives camera motion zero velocity at both ends.
        t = f"min(1,on/{frames})"
        p = f"(({t})*({t})*(3-2*({t})))"
        center = "iw/2-iw/zoom/2"
        zoom, x = (
            (f"1.02+0.06*{p}", center),
            (f"1.08-0.06*{p}", center),
            ("1.08", f"(iw-iw/zoom)*(0.15+0.70*{p})"),
            ("1.08", f"(iw-iw/zoom)*(0.85-0.70*{p})"),
        )[variant % 4]
        if still_camera == "push":
            zoom, x = f"1+{ZOOM-1:.2f}*{p}", center
        elif still_camera == "pull":
            zoom, x = f"{ZOOM:.2f}-{ZOOM-1:.2f}*{p}", center
        base += (f",scale={width*2}:{height*2},zoompan=z='{zoom}':"
                 f"x='{x}':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30")
    return base + ",setsar=1,fps=30,format=yuv420p"


def caption_filter(vertical: bool, style: str = "editorial", theme=None) -> str:
    # libass scales style to the video. Keep captions clear of Shorts UI.
    margin = 48 if vertical else 30
    size = 11 if vertical else 20
    if style not in ("editorial", "outline"):
        raise ValueError("Unknown caption style")
    if style == "editorial":
        from .visual_theme import palette, ass_bgr
        text = ass_bgr(palette(theme)["white"]) if theme else "FFFFFF"
        panel = ass_bgr(palette(theme)["caption_bg"]) if theme else "121A24"
        return ("subtitles=captions.srt:force_style='FontName=DejaVu Sans,"
                f"FontSize={13 if vertical else 22},Bold=0,BorderStyle=3,Outline=3,Shadow=0,"
                f"Alignment=2,MarginV={margin},MarginL=32,MarginR=32,"
                f"PrimaryColour=&H00{text},OutlineColour=&H40{panel},BackColour=&H40{panel}'")
    return ("subtitles=captions.srt:force_style='FontName=DejaVu Sans,"
            f"FontSize={size},Bold=1,Outline=2,Shadow=0,Alignment=2,MarginV={margin},"
            "MarginL=32,MarginR=32,PrimaryColour=&H00FFFFFF,OutlineColour=&H00121A24'")


def inspect_export(path: Path, width: int, height: int) -> dict:
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                            "-of", "json", str(path)], check=True, capture_output=True,
                           text=True, timeout=30)
    info = json.loads(probe.stdout)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), {})
    seconds = float(info["format"]["duration"])
    if (video.get("width"), video.get("height"), video.get("codec_name"), audio.get("codec_name")) != (width, height, "h264", "aac"):
        raise RuntimeError("Export failed resolution/codec validation")
    if not math.isfinite(seconds) or not 0 < seconds < 600:
        raise RuntimeError("Export failed duration validation")
    return {"video_codec": "h264", "audio_codec": "aac", "pixel_format": video.get("pix_fmt"),
            "duration": seconds, "bytes": path.stat().st_size}


def inspect_audio(path: Path) -> dict:
    """Measure actual exported audio, rather than assuming mastering succeeded."""
    import re
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
                           "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True,
                          check=True, timeout=120)
    matches = re.findall(r"\{[^{}]*\}", proc.stderr)
    if not matches:
        raise RuntimeError("Audio measurement unavailable")
    report = json.loads(matches[-1])
    loudness = float(report["input_i"])
    peak = float(report["input_tp"])
    valid = math.isfinite(loudness) and math.isfinite(peak)
    return {"integrated_lufs": loudness if valid else None,
            "true_peak_dbtp": peak if valid else None,
            "passes": valid and -20 <= loudness <= -12 and peak <= -0.5}


def master_export_audio(path: Path, width: int, height: int) -> dict:
    """Measure encoded AAC and make at most one audio-only correction.

    AAC encoding can introduce peaks beyond a pre-encode limiter. Keep
    extra headroom on the correction, preserve the encoded video stream,
    and replace the original only upon independently measured acceptance.
    """
    import tempfile
    from .audio_mix import MASTER_FILTER

    path = Path(path)
    before = inspect_audio(path)
    result = {"status": "passed" if before["passes"] else "unrepairable",
              "before": before, "after": before, "attempted": False}
    if before["passes"] or before["integrated_lufs"] is None or before["true_peak_dbtp"] is None:
        return result

    original = inspect_export(path, width, height)
    with tempfile.TemporaryDirectory(prefix="audio-master-", dir=path.parent) as temp:
        candidate = Path(temp) / "corrected.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-xerror", "-i", str(path),
                        "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                        "-af", MASTER_FILTER, "-c:a", "aac", "-ar", "48000",
                        "-movflags", "+faststart", str(candidate)],
                       check=True, capture_output=True, text=True, timeout=180)
        measured = inspect_audio(candidate)
        corrected = inspect_export(candidate, width, height)
        result.update(attempted=True, candidate=measured, status="correction_rejected")
        # Do not accept duration changes or a failed loudness/peak check.
        if measured["passes"] and abs(corrected["duration"] - original["duration"]) <= 0.1:
            candidate.replace(path)
            result.update(status="corrected", after=measured)
    return result
