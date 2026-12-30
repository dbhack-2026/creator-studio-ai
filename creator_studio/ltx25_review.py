"""CPU quality evidence and structured, source-bound editorial review.

Pixel measurements are conservative warning signals. A trusted reviewer must
inspect the actual moving clip and storyboard; a clear technical scan does not
establish action completion, identity, or editorial quality.
"""
import io
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageStat

from . import (generative_shot as worker, ltx25_intake as intake,
               ltx25_production as production, video_asset, visual_asset)

SIZE = (160, 96)
COUNT = 49
CHECKS = ("action_completion", "character_identity", "spatial_continuity",
          "visual_quality", "lighting_and_motion")
METHOD = "ltx25_full_frame_review_v1"


def _mad(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3


def measurements(frames, anchor):
    if len(frames) != COUNT or any(f.size != SIZE or f.mode != "RGB" for f in frames):
        raise ValueError("Expected the complete decoded 49-frame shot")
    steps = [_mad(a, b) for a, b in zip(frames, frames[1:])]
    lumas = [ImageStat.Stat(f.convert("L")).mean[0] for f in frames]
    # Use a low pixel-change threshold for near-still runs. A freeze at the
    # start/end can be intentional and remains a review hold.
    run = longest = 0
    for step in steps:
        run = run + 1 if step < .35 else 0
        longest = max(longest, run)
    flashes = []
    for i in range(1, COUNT-1):
        left, right = lumas[i]-lumas[i-1], lumas[i+1]-lumas[i]
        if (left*right < 0 and min(abs(left), abs(right)) >= 12
                and abs(lumas[i+1]-lumas[i-1]) <= 5):
            flashes.append(i)
    head = _mad(anchor, frames[0])
    flags = []
    if longest >= 12:
        flags.append("near_static_half_second")
    if flashes:
        flags.append("rapid_global_luma_reversal")
    if head >= 25:
        flags.append("large_anchor_to_first_frame_change")
    return {"frames": COUNT, "longest_near_static_intervals": longest,
            "global_flash_frame_indices": flashes,
            "max_adjacent_rgb_mad": round(max(steps), 3),
            "anchor_to_head_rgb_mad": round(head, 3), "warnings": flags}


def assess(direction, bundle, receipt):
    job, ref, *_ = intake._result_for(direction, bundle, receipt)
    data = video_asset._read(video_asset._root()/ref["file"])
    if worker._digest(data) != ref["sha256"]:
        raise ValueError("Source changed during quality assessment")
    with tempfile.TemporaryDirectory(prefix="ltx-review-") as tmp:
        source = Path(tmp)/"source.mp4"
        source.write_bytes(data)
        command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1",
                   "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(source),
                   "-map", "0:v:0", "-an", "-sn", "-dn", "-filter_threads", "1",
                   "-vf", "scale=160:96:flags=area,format=rgb24", "-frames:v", "49",
                   "-c:v", "rawvideo", "-threads", "1", "-f", "rawvideo", "pipe:1"]
        raw = subprocess.run(command, check=True, capture_output=True, timeout=30).stdout
    stride = SIZE[0]*SIZE[1]*3
    if len(raw) != stride*COUNT:
        raise ValueError("Incomplete full-frame quality scan")
    frames = [Image.frombytes("RGB", SIZE, raw[i:i+stride]) for i in range(0,len(raw),stride)]
    anchor_bytes = visual_asset._read(Path(bundle)/(job["anchor_sha256"]+".png"))
    if worker._digest(anchor_bytes) != job["anchor_sha256"]:
        raise ValueError("Anchor changed during quality assessment")
    with Image.open(io.BytesIO(anchor_bytes)) as im:
        anchor = im.convert("RGB").resize(SIZE, Image.Resampling.BOX)
    metrics = measurements(frames, anchor)
    # An image grid shows the chronology and reference without substituting
    # sampled stills for playback. Reviewers must inspect motion as well.
    indices = [0, 8, 16, 24, 32, 40, 47, 48]
    sheet = Image.new("RGB", (SIZE[0]*3, (SIZE[1]+18)*3), "#202020")
    draw = ImageDraw.Draw(sheet)
    for cell, (label, im) in enumerate([("Anchor", anchor)] +
            [(f"Frame {i}", frames[i]) for i in indices]):
        x, y = (cell%3)*SIZE[0], (cell//3)*(SIZE[1]+18)
        sheet.paste(im, (x,y))
        draw.text((x+3, y+SIZE[1]+2), label, fill="white")
    output = io.BytesIO()
    sheet.save(output, format="PNG")
    sheet_bytes = output.getvalue()
    scene = next(s for s in direction["scenes"] if s["scene_id"] == job["scene_id"])
    report = {"method": METHOD, "job_sha256": job["job_sha256"],
              "source_sha256": ref["sha256"], "scene_id": job["scene_id"],
              "scene": scene, "metrics": metrics, "required_checks": list(CHECKS),
              "contact_sheet_sha256": worker._digest(sheet_bytes),
              "automatic_approval": False}
    report["evidence_sha256"] = worker._digest(worker._canonical(report))
    return report, sheet_bytes


def evaluate(report, response):
    """Conservative verdict from an explicitly authorized reviewer response."""
    fields = {"evidence_sha256", "job_sha256", "source_sha256", "checks",
              "evidence", "observed_frames", "reviewed_motion"}
    if not isinstance(response, dict) or set(response) != fields:
        raise ValueError("Incomplete structured editorial response")
    for key in ("evidence_sha256", "job_sha256", "source_sha256"):
        if response[key] != report[key]:
            raise ValueError("Review identity differs from current evidence")
    checks = response["checks"]
    if (not isinstance(checks, dict) or set(checks) != set(CHECKS)
            or any(v not in ("pass", "fail", "uncertain") for v in checks.values())):
        raise ValueError("Provide all five explicit quality judgments")
    observed = response["observed_frames"]
    if (not isinstance(observed,list) or any(type(x) is not int or not 0<=x<COUNT for x in observed)
            or not any(x<8 for x in observed) or not any(x>=40 for x in observed)
            or not any(12<=x<=36 for x in observed) or response["reviewed_motion"] is not True):
        raise ValueError("Review must cover start, middle, end and actual motion")
    evidence = response["evidence"]
    if not isinstance(evidence,str) or not 15<=len(evidence.strip())<=250:
        raise ValueError("Provide specific observed editorial evidence (15–250 characters)")
    if "fail" in checks.values():
        return "REJECTED"
    if "uncertain" in checks.values() or report["metrics"]["warnings"]:
        return "HOLD_FOR_EDITORIAL_REVIEW"
    return "ACCEPTED"


def _preserve(path, data):
    if path.exists() or path.is_symlink():
        if path.is_symlink() or not path.is_file() or path.stat().st_size != len(data) or path.read_bytes()!=data:
            raise ValueError("Existing evidence differs; investigate locally")
    else:
        with path.open("xb") as f:
            f.write(data)


def preserve_response(directory, response):
    data = worker._canonical(response)
    path = Path(directory)/("response-"+worker._digest(data)+".json")
    _preserve(path, data)
    return path


def stage(direction, bundle, receipt, directory):
    report, sheet = assess(direction, bundle, receipt)
    directory = Path(directory)
    directory.mkdir(mode=0o700, exist_ok=True)
    if directory.resolve()!=directory.absolute() or directory.stat().st_mode & 0o077:
        raise ValueError("Unsafe quality evidence directory")
    for name, data in (("evidence.json", worker._canonical(report)), ("frames.png", sheet)):
        _preserve(directory/name, data)
    return report
