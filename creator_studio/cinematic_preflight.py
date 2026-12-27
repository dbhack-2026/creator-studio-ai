"""Bounded native-pixel diagnostics; never a certification of cinematic quality."""
import argparse
import json
import statistics
import subprocess
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat


def _frame_grain(frame):
    # Do not measure edges or high-detail textures as grain. The median
    # residual is a proxy for high-frequency variation, not a noise estimate
    # in physical units. Keep the native pixels: downsampling hides grain.
    smooth = frame.filter(ImageFilter.GaussianBlur(3))
    residual = ImageChops.difference(frame, frame.filter(ImageFilter.MedianFilter(3)))
    w, h = frame.size
    values = []
    for y in range(16, h - 32, 32):
        for x in range(16, w - 32, 32):
            rect = (x, y, x + 32, y + 32)
            stats = ImageStat.Stat(smooth.crop(rect))
            if 16 <= stats.mean[0] <= 239 and stats.stddev[0] <= 6:
                values.append(ImageStat.Stat(residual.crop(rect)).median[0])
    return {"flat_tiles": len(values),
            "median_abs_residual_8bit": statistics.median(values) if len(values) >= 4 else None}


def assess(path, start=0., seconds=None, *, source_info=None, output_size=None):
    from .video_asset import _probe
    info = source_info if source_info is not None else _probe(path)
    w, h = info["source_dimensions"]
    seconds = info["source_seconds"] - start if seconds is None else seconds
    if not 0 <= start < info["source_seconds"] or not 0 < seconds <= info["source_seconds"] - start + 1e-6:
        raise ValueError("Invalid cinematic inspection interval")
    cropped_short = min(w, h)
    if output_size:
        ow, oh = output_size
        cropped_short = min(w, h*ow/oh, h, w*oh/ow)
    blockers = ["native_resolution_below_720p"] if cropped_short < 720 else []
    reports = []
    # Centered native-pixel crop capped at 1280x720, no scaling; avoids
    # decoding giant byte buffers or falsely smoothing noisy low-res footage.
    cw, ch = min(w, 1280), min(h, 720)
    cw, ch = cw//2*2, ch//2*2
    for f in (.15, .5, .85):
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
               "-f", "mov", "-threads", "1", "-ss", f"{start+seconds*f:.6f}", "-i", str(path),
               "-map", "0:v:0", "-an", "-sn", "-dn", "-filter_threads", "1",
               "-vf", f"crop={cw}:{ch},format=gray", "-frames:v", "1",
               "-c:v", "rawvideo", "-threads", "1", "-f", "rawvideo", "pipe:1"]
        try:
            raw = subprocess.run(cmd, capture_output=True, check=True, timeout=15).stdout
            if len(raw) != cw*ch:
                continue
        except (OSError, subprocess.SubprocessError):
            continue
        reports.append(_frame_grain(Image.frombytes("L", (cw,ch), raw)))
    valid = [r["median_abs_residual_8bit"] for r in reports if r["median_abs_residual_8bit"] is not None]
    grain = ("evidence_unavailable" if len(valid) < 2 else
             "high_frequency_candidate" if sum(v >= 3 for v in valid) >= 2 else "not_flagged")
    return {"method": "native_flat_tile_median_residual_v1", "source_dimensions": [w,h],
            "effective_crop_short_side": round(cropped_short,1),
            "blocking_findings": blockers, "grain_signal": grain, "frame_samples": reports,
            "status": "blocked" if blockers else "review_required",
            "professional_quality_verified": False, "requires_human_review": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    print(json.dumps(assess(args.path), indent=2))


if __name__ == "__main__":
    main()
