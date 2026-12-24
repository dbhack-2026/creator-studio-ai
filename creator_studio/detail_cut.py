"""Bounded internal wide/detail edit using an already admitted video source."""
import math
from .quality import scene_filter
from .still_direction import requested_camera

ZOOM = 1.25
GATE_ZOOM = 1.27
MAX_CUTS_PER_RENDER = 3


def cut_plan(narration, chunks, seconds):
    """Require two measured, explicit context -> detail speech beats."""
    if not isinstance(chunks, (tuple,list)) or len(chunks)!=2:
        return None
    if not all(isinstance(c,(tuple,list)) and len(c)==2 and isinstance(c[0],str)
               and type(c[1]) in (int,float) and math.isfinite(c[1]) and c[1]>0 for c in chunks):
        return None
    if (" ".join(" ".join(c[0].split()) for c in chunks)!=" ".join(narration.split())
            or abs(sum(c[1] for c in chunks)-seconds)>.10 or not 6<=seconds<=24):
        return None
    first,second=chunks
    if (requested_camera({"narration":first[0]},first[1],False)!=("pull","explicit_context")
            or requested_camera({"narration":second[0]},second[1],False)!=("push","explicit_detail")):
        return None
    cut=round(first[1]*30)/30
    if min(cut,seconds-cut)<2:
        return None
    return {"cut_seconds":cut,"detail_phrase":second[0],
            "zoom":ZOOM,"method":"measured_context_to_detail",
            "source_count":1,"word_alignment_verified":False}


def detail_dimensions(width,height):
    return (round(width*ZOOM/2)*2,round(height*ZOOM/2)*2)


def enough_resolution(source_width,source_height,width,height):
    # Source has enough centered aspect-cropped pixels for the tighter shot.
    dw,dh=detail_dimensions(width,height)
    return source_width>=dw and source_height>=dh and source_width*source_height<=16_777_216


def detail_filter(width,height,cut_seconds,seconds):
    cut=round(cut_seconds*30)
    total=round(seconds*30)
    dw,dh=detail_dimensions(width,height)
    wide=scene_filter(width,height,False)
    detail=scene_filter(dw,dh,False)+f",crop={width}:{height}"
    # Normalize source cadence first, split only the video, preserve exact
    # frame counts, and reset the two branch clocks before concatenation.
    return (f"fps=30,split[wide][detail];"
            f"[wide]trim=end_frame={cut},setpts=PTS-STARTPTS,{wide}[a];"
            f"[detail]trim=start_frame={cut}:end_frame={total},setpts=PTS-STARTPTS,{detail}[b];"
            "[a][b]concat=n=2:v=1:a=0,fps=30")
