"""Conservative narration-grounded quantitative comparison direction."""
import math
import re
import tempfile
from decimal import Decimal
from pathlib import Path

from PIL import Image, ImageDraw
from .direction_profile import feature

_SEPARATOR = re.compile(r"\s*[,]?\s+\b(?:whereas|versus|compared with|compared to)\b\s+", re.I)
_UNCERTAIN = re.compile(r"\b(?:not|no|never|without|cannot|about|around|roughly|approximately|estimated|nearly|almost|up to|at least|at most|more than|less than|between|may|might|could|typically|on average)\b", re.I)
# Same explicitly stated predicate and same unit required on both sides.
_CLAUSE = re.compile(
    r"(?P<subject>[A-Za-z][A-Za-z -]{0,35}?)\s+"
    r"(?P<verb>uses|consumes|produces|stores|weighs|takes|lasts|measures|"
    r"contains|requires|needs|holds|generates|delivers|covers|travels)\s+"
    r"(?P<value>(?:0|[1-9]\d{0,6})(?:\.\d{1,2})?)\s*"
    r"(?P<unit>%|percent|watts?|kilowatts?|kilograms?|grams?|"
    r"liters?|litres?|milliliters?|seconds?|minutes?|hours?|"
    r"meters?|metres?|kilometers?|kilometres?|centimeters?|"
    r"kg|km|cm|ml)\.?", re.I)

# Use an exact same-unit comparison: no conversion or inference.
def parse(narration):
    text = " ".join(narration.split())
    if len(text) > 240 or _UNCERTAIN.search(text) or any(c in text for c in ('"', "“", "”", "?", "!", ":", ";")):
        return None
    match = list(_SEPARATOR.finditer(text))
    if len(match) != 1:
        return None
    boundary = match[0]
    left, right = text[:boundary.start()].strip(), text[boundary.end():].strip()
    clauses = [left.rstrip(","), right]
    fields = [_CLAUSE.fullmatch(clause) for clause in clauses]
    if any(field is None for field in fields):
        return None
    a, b = (field.groupdict() for field in fields)
    if (a["verb"].casefold() != b["verb"].casefold() or a["unit"].casefold() != b["unit"].casefold()
            or a["subject"].casefold() == b["subject"].casefold()
            or any(len(row["subject"].split()) > 5 or re.search(r"\b(?:and|or|than|only)\b", row["subject"], re.I)
                   for row in (a,b))):
        return None
    values = [Decimal(row["value"]) for row in (a,b)]
    if max(values) <= 0 or max(values) > 1_000_000:
        return None
    if a["unit"].casefold() in ("%", "percent") and max(values) > 100:
        return None
    return {"rows": [{"label": row["subject"] + " " + row["verb"],
                      "value_text": row["value"], "unit": row["unit"],
                      "value": float(value)} for row,value in zip((a,b),values)],
            # Preserve the audible contrast connective in the timing phrase.
            "phrases": [left.rstrip(","), text[boundary.start():].strip(" ,")],
            "scale_max": float(max(values)), "zero_origin": True,
            "claim_verification": "unverified"}


def plan(scene, profile=None):
    if (not feature(profile, "CREATOR_QUANT_COMPARE")
            or scene.get("media_strategy") != "adaptive" or scene.get("visual_goal") != "compare"):
        return None
    return parse(scene["narration"])


def render(path, comparison, starts, size, font, seconds, run, fit, *, theme=None):
    """Render the exact two values on the same zero-based scale."""
    if not (len(starts) == 2 and starts[0] == 0 and 0 < starts[1] < seconds):
        raise ValueError("Comparison needs two ordered timing beats")
    w,h = size
    unit=min(w,h)
    x0,x1=round(w*.10),round(w*.90)
    width=x1-x0
    thickness=max(8,round(unit*.062))
    from .visual_theme import palette, gradient_at
    colors=palette(theme)
    white=colors["white"]
    accent=colors["accent"]
    muted=colors["muted"]
    bg=Image.new("RGB",size,colors["base"])
    d=ImageDraw.Draw(bg)
    for y in range(h):
        t=y/h
        d.line((0,y,w,y),fill=gradient_at(colors,t))
    # The scale origin and endpoint are literal values from the comparison.
    d.line((x0,round(h*.19),x0,round(h*.62)),fill=muted,width=max(1,unit//180))
    axis_y=round(h*.62)
    d.line((x0,axis_y,x1,axis_y),fill=muted,width=max(1,unit//240))
    endpoint=max(comparison["rows"],key=lambda row:row["value"])
    axis_max=endpoint["value_text"]+("" if endpoint["unit"]=="%" else " ")+endpoint["unit"]
    fontsize=max(9,round(unit*.04))
    while fontsize > 9 and d.textlength(axis_max,font=font(fontsize)) > width*.48:
        fontsize-=1
    # Matching top anchors keep the scale labels on one horizontal baseline.
    d.text((x0,round(h*.64)),"0",font=font(fontsize),fill=muted,anchor="lt")
    d.text((x1,round(h*.64)),axis_max,font=font(fontsize),fill=muted,anchor="rt")
    fps=min(12,max(1,int(360/max(seconds,.1))))
    with tempfile.TemporaryDirectory(prefix="quant-compare-",dir=Path(path).parent) as temp:
        for n in range(math.ceil(seconds*fps)):
            t=n/fps
            im=bg.copy(); d=ImageDraw.Draw(im)
            for i,row in enumerate(comparison["rows"]):
                if t < starts[i]:
                    continue
                top=round(h*(.21+.21*i))
                bar=round(h*(.32+.21*i))
                label_width=round(width*.62)
                fit(d,row["label"],(x0+round(w*.02),top,label_width,round(h*.085)),
                    font,color=white,max_size=round(unit*.057))
                val=row["value_text"]+("" if row["unit"]=="%" else " ")+row["unit"]
                fit(d,val,(x0+label_width+round(w*.025),top,width-label_width-round(w*.025),round(h*.085)),
                    font,color=white,max_size=round(unit*.060),center=True)
                d.rectangle((x0,bar,x1,bar+thickness),fill=colors["outline"])
                p=max(0.,min(1.,(t-starts[i])/min(.35,max(.08,(seconds-starts[i])*.5))))
                p=p*p*(3-2*p)
                length=round(width*row["value"]/comparison["scale_max"]*p)
                if length:
                    d.rectangle((x0,bar,x0+length-1,bar+thickness),fill=accent)
            im.save(Path(temp)/f"{n:04}.png",compress_level=1)
        run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(Path(temp)/"%04d.png"),
             "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p",
             "-c:v","libx264","-preset","veryfast","-threads","1","-t",f"{seconds:.6f}",str(path)],timeout=180)
    return "animated_quantitative_comparison"
