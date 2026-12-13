"""Pure render settings and export checks for the local CPU pipeline."""
import json
import math
import subprocess
from pathlib import Path


def frame_duration(seconds: float, fps: int = 30) -> float:
    if not math.isfinite(seconds) or seconds <= 0 or fps <= 0:
        raise ValueError("Invalid media duration or frame rate")
    return max(1.0, math.ceil(seconds * fps) / fps)


def scene_filter(width: int, height: int, animated: bool) -> str:
    base = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    if animated:
        # Oversample before zooming to reduce integer-position jitter.
        base += (f",scale={width*2}:{height*2},zoompan=z='min(1.06,1+on*0.00035)':"
                 f"x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={width}x{height}:fps=30")
    return base + ",setsar=1,fps=30,format=yuv420p"


def caption_filter(vertical: bool) -> str:
    # libass scales style to the video. Keep captions clear of Shorts UI.
    margin = 70 if vertical else 30
    size = 15 if vertical else 20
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
