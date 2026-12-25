"""Narration-bound composition changes for otherwise generic kinetic clips."""
import math
import re

from PIL import Image, ImageDraw
from .limits import cloud_mode

EDITORIAL_BEATS = "editorial_beats_v1"
RULES = (
    ("detail_focus", r"\b(?:close[- ]up|in detail|look closely|fine detail)\b"),
    ("wide_context", r"\b(?:wide view|overview|big picture|overall view)\b"),
    ("takeaway", r"\b(?:in summary|key takeaway|remember|the main point)\b"),
)


def validate_pacing(value):
    if value is None:
        return None
    if not isinstance(value,str) or value != EDITORIAL_BEATS:
        raise ValueError("Unsupported pacing style")
    if cloud_mode():
        raise ValueError("Pacing style is local-only")
    return value


def eligible(scene):
    # May reach the kinetic fallback, even if stock or a causal renderer is
    # preferred initially. Explicit diagrams and strict stock never use it.
    return (scene.get("media_strategy")=="adaptive"
            and scene.get("visual_goal")!="compare"
            and not (scene.get("graphic") or {}).get("motion")
            and (scene["narration"].rstrip().endswith("?")
                 or any(re.search(pattern,label,re.I)
                        for label in (scene.get("graphic") or {}).get("labels",[])
                        for _,pattern in RULES)))


def plan(narration, labels, starts, seconds, method):
    """Choose compositional emphasis using only actual spoken cue phrases."""
    if (len(labels)!=len(starts) or not starts or starts[0]!=0
            or any(not math.isfinite(t) for t in [*starts,seconds])
            or any(b-a<.65 for a,b in zip(starts,[*starts[1:],seconds]))):
        return None
    rows=[]
    for i,(label,start,end) in enumerate(zip(labels,starts,[*starts[1:],seconds])):
        layout=next((kind for kind,pattern in RULES if re.search(pattern,label,re.I)),None)
        if not layout:
            layout="question" if i==0 and narration.rstrip().endswith("?") else "statement"
        rows.append({"label":label,"layout":layout,"start_seconds":start,"end_seconds":end,
                     "entrance_seconds":round(min(.42,(end-start)*.24),3)})
    # No arbitrary choreography on a plain sentence without a rhetorical cue.
    if not any(r["layout"]!="statement" for r in rows):
        return None
    return {"style":EDITORIAL_BEATS,"timing_method":method,"beats":rows,
            "word_alignment_verified":False,"subject_motion_verified":False}


def prepare(beats,size,font,fit,colors):
    """Native-resolution emphasis plates; preserve safe margins in both formats."""
    w,h=size
    unit=min(w,h)
    plates=[]
    for row in beats:
        layout=row["layout"]
        # Quiet contextual typography vs a tighter, larger detail emphasis.
        # These are compositions of words, not literal camera/subject footage.
        width, height, center_y, max_font = {
            "wide_context":(.69,.19,.36,.071),
            "detail_focus":(.74,.29,.47,.13),
            "question":(.84,.26,.38,.115),
            "takeaway":(.78,.23,.46,.095),
            "statement":(.76,.22,.42,.09),
        }[layout]
        pw,ph=int(w*width),int(h*height)
        plate=Image.new("RGBA",(pw,ph))
        fit(ImageDraw.Draw(plate),row["label"],(0,0,pw,ph),font,
            color=colors["white"],max_size=int(unit*max_font),center=True)
        plates.append((plate,center_y))
    return plates


def draw_beat(image,row,prepared,t,colors):
    w,h=image.size
    unit=min(w,h)
    plate,cy=prepared
    layout=row["layout"]
    progress=max(0.,min(1.,(t-row["start_seconds"])/row["entrance_seconds"]))
    smooth=progress*progress*(3-2*progress)
    # Settle once, then hold, rather than continuously shaking or zooming.
    scale=.92+.08*smooth if layout in ("detail_focus","question") else 1.
    if scale!=1.:
        plate=plate.resize((max(1,round(plate.width*scale)),max(1,round(plate.height*scale))),Image.Resampling.LANCZOS)
    x=(w-plate.width)//2
    y=int(h*cy-plate.height/2+(1-smooth)*unit*.045)
    d=ImageDraw.Draw(image)
    accent=colors["accent"]
    if layout=="wide_context":
        # Open framing denotes overview; does not claim physical geometry.
        left,right=int(w*.12),int(w*.88)
        top,bottom=int(h*.25),int(h*.57)
        arm=int(unit*.045)
        for px,py,dx,dy in ((left,top,1,1),(right,top,-1,1),(left,bottom,1,-1),(right,bottom,-1,-1)):
            d.line((px,py,px+dx*arm,py),fill=accent,width=max(2,unit//160))
            d.line((px,py,px,py+dy*arm),fill=accent,width=max(2,unit//160))
    elif layout=="detail_focus":
        d.rounded_rectangle((int(w*.10),int(h*.28),int(w*.90),int(h*.65)),
                            radius=max(4,unit//32),fill=colors["outline"])
        d.line((int(w*.42),int(h*.64),int(w*.58),int(h*.64)),fill=accent,width=max(2,unit//110))
    elif layout=="takeaway":
        d.rounded_rectangle((int(w*.10),int(h*.29),int(w*.90),int(h*.63)),
                            radius=max(4,unit//40),fill=colors["outline"])
        d.rectangle((int(w*.10),int(h*.32),int(w*.112),int(h*.60)),fill=accent)
    elif layout=="question":
        d.line((int(w*.38),int(h*.56),int(w*(.38+.24*smooth)),int(h*.56)),
               fill=accent,width=max(2,unit//130))
    image.paste(plate,(x,y),plate)
