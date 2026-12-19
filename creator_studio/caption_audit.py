"""Independent timing/layout proxy from the actual emitted subtitle file.

This does not inspect glyph pixels or recognize speech, and never certifies
synchronization or collision-free placement. Thresholds are provisional.
"""
import math
import re
from pathlib import Path

MAX_SRT_BYTES = 256 * 1024
MIN_DWELL = .85
MAX_CPS = 20
STAMP = re.compile(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})")


def _milliseconds(value):
    m = STAMP.fullmatch(value)
    if not m:
        raise ValueError("Malformed caption timestamp")
    h, minute, second, ms = map(int, m.groups())
    return ((h*60+minute)*60+second)*1000+ms


def audit_captions(path, actual_duration):
    base = {"method":"emitted_srt_timing_proxy_v1","requires_human_review":True,
            "speech_alignment_verified":False,"pixel_readability_verified":False,
            "thresholds":{"min_dwell_seconds":MIN_DWELL,"max_chars_per_second":MAX_CPS,
                          "max_lines":2,"max_chars_per_line":26}}
    if not isinstance(actual_duration,(int,float)) or isinstance(actual_duration,bool) or not math.isfinite(actual_duration) or not 0<actual_duration<600:
        return {**base,"status":"invalid_export_duration"}
    try:
        with Path(path).open("rb") as stream:
            data=stream.read(MAX_SRT_BYTES+1)
        if len(data)>MAX_SRT_BYTES:
            raise ValueError("Caption file too large")
        text=data.decode("utf-8").strip()
        if not text:
            return {**base,"status":"no_cues"}
        cues=[]
        for block in re.split(r"\n\s*\n",text.replace("\r\n","\n")):
            lines=block.splitlines()
            if len(lines)<3 or not lines[0].isdigit():
                raise ValueError("Malformed cue")
            stamps=lines[1].split(" --> ")
            if len(stamps)!=2:
                raise ValueError("Malformed timing")
            start,end=map(_milliseconds,stamps)
            content=" ".join(lines[2:])
            if not content.strip() or end<=start:
                raise ValueError("Empty or reversed cue")
            cues.append((start,end,lines[2:],content))
        dwell=[(end-start)/1000 for start,end,_,_ in cues]
        speed=[len(content)/d for (_,_,_,content),d in zip(cues,dwell)]
        latest_end=0
        overlaps=0
        for start,end,_,_ in cues:
            overlaps+=int(start<latest_end)
            latest_end=max(latest_end,end)
        return {**base,"status":"measured","cue_count":len(cues),
                "short_cue_count":sum(d<MIN_DWELL for d in dwell),
                "single_word_count":sum(len(content.split())==1 for _,_,_,content in cues),
                "over_speed_count":sum(v>MAX_CPS for v in speed),
                "overlap_count":overlaps,
                "out_of_bounds_count":sum(end>round(actual_duration*1000) for _,end,_,_ in cues),
                "over_line_count":sum(len(lines)>2 or max(map(len,lines))>26 for _,_,lines,_ in cues),
                "minimum_dwell_seconds":round(min(dwell),3),
                "maximum_chars_per_second":round(max(speed),2)}
    except (OSError,ValueError,UnicodeError):
        return {**base,"status":"unavailable_or_invalid_srt"}

