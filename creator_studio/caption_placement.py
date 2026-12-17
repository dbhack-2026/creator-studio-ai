"""Bounded local portrait caption placement using decoded pre-caption pixels.

A quiet-band heuristic, not subject recognition. It can abstain; it never
certifies absence of collisions. Plain SRT text/timing remains authoritative.
"""
import math
import re
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

from .caption_audit import MAX_SRT_BYTES, _milliseconds

SIZE = (160, 284)
FRAME_BYTES = SIZE[0] * SIZE[1] * 3
SAMPLES = 5
MAX_SHOTS = 12
# Calibrated against actual libass portrait glyph bounds with margin 22/48.
BANDS = {"top": (.07, .20), "bottom": (.72, .86)}
ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 384
PlayResY: 288
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Bottom,DejaVu Sans,13,&H00FFFFFF,&H00FFFFFF,&H40121A24,&H40121A24,0,0,0,0,100,100,0,0,3,3,0,2,32,32,48,1
Style: Top,DejaVu Sans,13,&H00FFFFFF,&H00FFFFFF,&H40121A24,&H40121A24,0,0,0,0,100,100,0,0,3,3,0,8,32,32,22,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def band_scores(frames):
    """Worst sampled local contrast/texture plus temporal change, in pixel units."""
    if not 3 <= len(frames) <= SAMPLES:
        raise ValueError("Insufficient or excessive frame samples")
    images = [f.convert("RGB").resize(SIZE, Image.Resampling.BILINEAR) for f in frames]
    scores = {}
    for name, (lo, hi) in BANDS.items():
        # Include the maximum expected two-line caption/background region.
        box = (round(SIZE[0]*.08), round(SIZE[1]*lo),
               round(SIZE[0]*.92), round(SIZE[1]*hi))
        crops = [im.crop(box) for im in images]
        contrast = max(max(ImageStat.Stat(c).stddev) for c in crops)
        texture = max(max(ImageStat.Stat(ImageChops.difference(
            im, im.filter(ImageFilter.GaussianBlur(1.2))).crop(box)).mean) for im in images)
        change = max(max(ImageStat.Stat(ImageChops.difference(a,b)).mean)
                     for a,b in zip(crops,crops[1:]))
        scores[name] = round(.6*contrast + 1.2*texture + change, 3)
    return scores


def decide(scores):
    """Prefer stable lower captions; move only on a substantial quiet-band margin."""
    top, bottom = scores["top"], scores["bottom"]
    if bottom >= 12 and top <= 11 and bottom-top >= 7:
        return "top", "large_quiet_band_advantage"
    if bottom <= 11:
        return "bottom", "lower_band_low_activity"
    return "bottom", "no_clear_alternative"


def sample_segment(path, seconds, deadline):
    if not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or not .5 <= seconds <= 60:
        return None
    against = min(5., deadline-time.monotonic())
    if against <= 0:
        return None
    cmd = ["ffmpeg","-nostdin","-v","error","-threads","1","-i",str(path),
           "-an","-sn","-dn","-filter_threads","1","-vf",
           f"fps={SAMPLES/seconds:.8f},scale={SIZE[0]}:{SIZE[1]}:flags=area,format=rgb24",
           "-frames:v",str(SAMPLES),"-c:v","rawvideo","-threads","1","-f","rawvideo","pipe:1"]
    try:
        raw = subprocess.run(cmd,check=True,capture_output=True,timeout=against).stdout
    except (OSError,subprocess.SubprocessError):
        return None
    if len(raw)%FRAME_BYTES or not 3*FRAME_BYTES <= len(raw) <= SAMPLES*FRAME_BYTES:
        return None
    return [Image.frombytes("RGB",SIZE,raw[i:i+FRAME_BYTES]) for i in range(0,len(raw),FRAME_BYTES)]


def _ass_stamp(ms):
    cs = round(ms/10)
    h,cs=divmod(cs,360000)
    m,cs=divmod(cs,6000)
    s,cs=divmod(cs,100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def write_positioned_ass(srt, output, rows):
    """Convert trusted plain captions only; no arbitrary subtitle directives."""
    with Path(srt).open("rb") as stream:
        data=stream.read(MAX_SRT_BYTES+1)
    if len(data)>MAX_SRT_BYTES:
        raise ValueError("Caption file too large")
    text=data.decode("utf-8").strip().replace("\r\n","\n")
    if not text:
        raise ValueError("No cues")
    events=[]
    moved=0
    for block in re.split(r"\n\s*\n",text):
        lines=block.splitlines()
        if len(lines)<3 or not lines[0].isdigit():
            raise ValueError("Invalid plain cue")
        start,end=map(_milliseconds,lines[1].split(" --> "))
        content=lines[2:]
        if not 0<=start<end or round(start/10)>=round(end/10) or not all(line.strip() for line in content):
            raise ValueError("Invalid cue interval")
        if any(c in line for line in content for c in "{}\\<>"):
            raise ValueError("Subtitle control characters")
        # Abstain for cues crossing shot boundaries, except centisecond rounding.
        matching=[r for r in rows if start>=r["start_ms"]-10 and end<=r["end_ms"]+10]
        top=len(matching)==1 and matching[0]["placement"]=="top"
        moved+=int(top)
        events.append(f"Dialogue: 0,{_ass_stamp(start)},{_ass_stamp(end)},{'Top' if top else 'Bottom'},,0,0,0,,"+r"\N".join(content))
    if moved:
        Path(output).write_text(ASS_HEADER+"\n".join(events)+"\n",encoding="utf-8")
    return moved


def plan_caption_placement(folder, segments, durations):
    """Analyze at most 12 local pre-caption segment files; never change the SRT."""
    base={"method":"decoded_pre_caption_quiet_band_proxy_v1","requires_human_review":True,
          "subject_collision_verified":False,"moved_cues":0,"shots":[]}
    if not 1<=len(segments)==len(durations)<=MAX_SHOTS:
        return {**base,"status":"outside_budget"}
    if any(isinstance(d,bool) or not isinstance(d,(float,int)) or not math.isfinite(d) or not .5<=d<=60 for d in durations):
        return {**base,"status":"invalid_timeline"}
    # Internal renderer generates segment names; reject any external path.
    if any(not isinstance(s,str) or not re.fullmatch(r"segment-[0-9]{2}\.mp4",s) for s in segments):
        return {**base,"status":"invalid_segment"}
    deadline=time.monotonic()+20
    cursor=0.
    rows=[]
    for name,seconds in zip(segments,durations):
        frames=sample_segment(Path(folder)/name,seconds,deadline)
        scores=band_scores(frames) if frames else None
        placement,reason=decide(scores) if scores else ("bottom","sampling_unavailable")
        rows.append({"start_ms":round(cursor*1000),"end_ms":round((cursor+seconds)*1000),
                     "placement":placement,"reason":reason,"scores":scores,
                     "samples":len(frames) if frames else 0})
        cursor+=seconds
    try:
        moved=write_positioned_ass(Path(folder)/"captions.srt",Path(folder)/"captions_positioned.ass",rows)
    except (OSError,ValueError,UnicodeError):
        return {**base,"status":"invalid_cues","shots":rows}
    return {**base,"status":"positioned" if moved else "kept_default","shots":rows,"moved_cues":moved}
