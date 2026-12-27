"""Local, content-addressed visual continuity evidence for adjacent generated shots.

This is an editorial review aid, not an identity classifier or approval gate.
No provider invocation, retries, media downloads, or publishing.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageOps, ImageStat

from . import generative_shot as worker, video_asset
from .scene_direction import prepare

METHOD = "decoded_adjacent_shot_boundary_v1"
CHECKLIST = [
    "Same intended character, wardrobe, props and environment across the cut?",
    "Does the second action logically follow the first and preserve spatial direction?",
    "Are lighting, weather, palette and camera scale intentional and coherent?",
    "Is the transition free of morphing, frozen motion, flicker and decoder corruption?",
]


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _frame(path, timestamp, size):
    w, h = size
    command = ["ffmpeg", "-nostdin", "-v", "error", "-xerror",
               "-protocol_whitelist", "file,pipe", "-f", "mov", "-threads", "1",
               "-ss", f"{timestamp:.6f}", "-i", str(path), "-map", "0:v:0",
               "-an", "-sn", "-dn", "-filter_threads", "1",
               "-vf", f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},format=rgb24",
               "-frames:v", "1", "-c:v", "rawvideo", "-threads", "1", "-f", "rawvideo", "pipe:1"]
    try:
        raw = subprocess.run(command, check=True, capture_output=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("Could not decode transition evidence") from exc
    if len(raw) != w*h*3:
        raise ValueError("Missing transition frame")
    return Image.frombytes("RGB", size, raw)


def _shot(direction, bundle, receipt, tmp_path, size):
    job = worker.load_job(bundle)
    binding = worker.binding_for(direction, bundle, receipt)
    ref = binding["video_asset"]
    if ref["origin"] != "ai_generated" or ref["start_seconds"] != 0:
        raise ValueError("Expected an untrimmed generated-shot receipt")
    data = video_asset._read(video_asset._root()/ref["file"])
    if _sha(data) != ref["sha256"]:
        raise ValueError("Generated source changed after receipt validation")
    tmp_path.write_bytes(data)
    info = video_asset._probe(tmp_path)
    if info["source_seconds"] + 1e-6 < job["seconds"]:
        raise ValueError("Missing directed interval")
    margin = max(.12, 2/info["source_fps"])
    times = {"start": margin, "middle": job["seconds"]/2, "end": job["seconds"]-margin}
    frames = {name:_frame(tmp_path,t,size) for name,t in times.items()}
    keyframe = (Path(bundle)/"keyframe.png").read_bytes()
    if _sha(keyframe) != job["keyframe_sha256"]:
        raise ValueError("Keyframe changed during review")
    # Decode the verified job PNG; the job loader has already bounded its size.
    import io
    with Image.open(io.BytesIO(keyframe)) as im:
        frames["keyframe"] = ImageOps.fit(im.convert("RGB"),size)
    return {"scene_id":job["scene_id"], "job_sha256":job["job_sha256"],
            "keyframe_sha256":job["keyframe_sha256"], "source_sha256":ref["sha256"],
            "sample_times_seconds":times, "source_info":info}, frames


def _difference(a,b):
    return round(sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3,3)


def review(direction, first_bundle, first_receipt, second_bundle, second_receipt, destination):
    """Read exact staged sources; emit a bounded contact sheet and non-approval report."""
    d = prepare(direction)
    first, second = worker.load_job(first_bundle), worker.load_job(second_bundle)
    ids = [s["scene_id"] for s in d["scenes"]]
    if not any((a,b)==(first["scene_id"],second["scene_id"]) for a,b in zip(ids,ids[1:])):
        raise ValueError("Review requires two consecutive scenes in narrative order")
    size = (384,216) if d["format"] == "landscape" else (216,384)
    destination = Path(destination)
    destination.mkdir(mode=0o700, exist_ok=False)
    try:
        with tempfile.TemporaryDirectory(prefix="transition-review-") as tmp:
            a, af = _shot(d,first_bundle,first_receipt,Path(tmp)/"first.mp4",size)
            b, bf = _shot(d,second_bundle,second_receipt,Path(tmp)/"second.mp4",size)
        if a["source_sha256"] == b["source_sha256"]:
            raise ValueError("Adjacent scenes must have distinct generated footage")
        w,h = size
        rows = [("Boundary: outgoing end",af["end"],"Boundary: incoming start",bf["start"]),
                ("Outgoing anchor",af["keyframe"],"Incoming anchor",bf["keyframe"]),
                ("Outgoing start",af["start"],"Incoming end",bf["end"]),
                ("Outgoing middle",af["middle"],"Incoming middle",bf["middle"])]
        gap, label = 12, 26
        sheet = Image.new("RGB",(2*w+3*gap,len(rows)*(h+label+gap)+gap),(22,24,27))
        draw = ImageDraw.Draw(sheet)
        for i,(al,ai,bl,bi) in enumerate(rows):
            y = gap+i*(h+label+gap)
            for j,(title,frame) in enumerate(((al,ai),(bl,bi))):
                x = gap+j*(w+gap)
                draw.text((x,y+4),title,fill=(235,238,241))
                sheet.paste(frame,(x,y+label))
        sheet_path = destination/"transition.png"
        sheet.save(sheet_path)
        report = {"version":1,"method":METHOD,"direction_sha256":first["direction_sha256"],
                  "outgoing":a,"incoming":b,
                  "boundary_rgb_mean_absolute_difference":_difference(af["end"],bf["start"]),
                  "outgoing_anchor_rgb_difference":_difference(af["keyframe"],af["start"]),
                  "incoming_anchor_rgb_difference":_difference(bf["keyframe"],bf["start"]),
                  "contact_sheet_sha256":_sha(sheet_path.read_bytes()),
                  "checklist":CHECKLIST,"status":"awaiting_visual_review",
                  "requires_human_review":True,"approved":False,
                  "identity_verified":False,"causal_continuity_verified":False,
                  "metric_note":"Pixel differences are descriptive only; a deliberate camera cut may differ greatly."}
        worker._write(destination/"transition.json",report)
        return report
    except BaseException:
        shutil.rmtree(destination)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("direction","first_bundle","first_receipt","second_bundle","second_receipt","destination"):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    print(json.dumps(review(worker._json(args.direction),args.first_bundle,args.first_receipt,
                            args.second_bundle,args.second_receipt,args.destination),indent=2))


if __name__ == "__main__":
    main()
