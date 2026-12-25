"""Narration-grounded part/whole compositions, not physical illustrations."""
import math
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
from .direction_profile import INTEGRATED
from .limits import cloud_mode

_METHOD = "animated_component_breakdown"
_TOKEN = re.compile(r"[A-Za-z]+(?:-[A-Za-z]+)*")
_UNSAFE = re.compile(r"\b(?:not|no|never|without|only|except|including|such as|may|might|could|"
                     r"either|or|usually|sometimes|approximately|if|when|which|that|"
                     r"one|two|three|four|five|six|seven|eight|nine|ten|many|several|"
                     r"and|consists|comprises|contains|is|are|has|have|uses|moves|flows)\b", re.I)


def _phrase(text):
    return (1 <= len(text.split()) <= 5 and len(text) <= 42
            and all(_TOKEN.fullmatch(w) for w in text.split())
            and not _UNSAFE.search(text))


def parse(narration):
    """Admit only one bounded, affirmative, explicitly enumerated whole."""
    text = " ".join(narration.split())
    if len(text.split()) > 16:
        return None
    m = re.fullmatch(r"(.+?) (consists of) (.+?)\.?", text, re.I)
    if not m:
        return None
    parent, relation, tail = m.groups()
    if ", " in tail:
        parts = re.fullmatch(r"([^,]+), ([^,]+?),? and ([^,]+)", tail, re.I)
        items = list(parts.groups()) if parts else []
    else:
        items = re.split(r" and ", tail, flags=re.I)
    if len(items) not in (2, 3) or not all(_phrase(p) for p in [parent, *items]):
        return None
    # The scheduling helper locates first occurrences. Reject collisions,
    # including one label occurring inside another, rather than mistiming.
    words = re.findall(r"[^\W_]+", text.casefold())
    for label in [parent, *items]:
        tokens = re.findall(r"[^\W_]+", label.casefold())
        if sum(words[i:i+len(tokens)] == tokens for i in range(len(words))) != 1:
            return None
    return {"whole":parent,"relation":relation,"components":items,
            "phrases":[parent,*items],"relationship":"explicit_part_whole",
            "claim_verification":"unverified","physical_geometry_verified":False,
            "layout_not_to_scale":True}


def plan(scene, profile=None):
    if (profile != INTEGRATED or cloud_mode() or scene.get("media_strategy") != "adaptive"
            or scene.get("visual_goal") not in ("show_action","explain_process")
            or (scene.get("graphic") or {}).get("motion")):
        return None
    return parse(scene["narration"])


def component_boxes(size,count):
    w,h=size
    if h>w:
        slot=.36/count
        return [(w*.13,h*(.28+i*slot),w*.87,h*(.28+(i+1)*slot-.022)) for i in range(count)]
    slot=.76/count
    return [(w*(.12+i*slot),h*.34,w*(.12+(i+1)*slot-.025),h*.58) for i in range(count)]


def render(path, direction, starts, size, font, seconds, run, fit, *, theme=None):
    items = direction["components"]
    if (len(starts)!=len(items)+1 or starts[0]!=0
            or any(not math.isfinite(t) for t in [*starts, seconds])
            or any(b-a<.50 for a,b in zip(starts,[*starts[1:],seconds]))):
        raise ValueError("Component diagram needs visible ordered beats")
    from .visual_theme import palette, gradient_at
    colors=palette(theme); w,h=size; u=min(w,h)
    bg=Image.new("RGB",size,colors["base"]); d=ImageDraw.Draw(bg)
    for y in range(h):
        d.line((0,y,w,y),fill=gradient_at(colors,y/h))
    fit(d,direction["whole"],(round(w*.09),round(h*.065),round(w*.82),round(h*.085)),
        font,color=colors["white"],max_size=round(u*.085),center=True)
    fit(d,direction["relation"],(round(w*.12),round(h*.16),round(w*.76),round(h*.06)),
        font,color=colors["muted"],max_size=round(u*.050),center=True)
    d.rounded_rectangle((round(w*.08),round(h*.24),round(w*.92),round(h*.68)),
                        radius=max(5,u//28),outline=colors["muted"],width=max(1,u//150))
    # Equal-size symbolic cards convey membership, not relative size, flow,
    # physical location, or an independently verified factual claim.
    boxes=component_boxes(size,len(items))
    fps=min(12,max(1,int(360/max(seconds,.1))))
    with tempfile.TemporaryDirectory(prefix="component-breakdown-",dir=Path(path).parent) as temp:
        for n in range(math.ceil(seconds*fps)):
            t=n/fps; im=bg.copy(); d=ImageDraw.Draw(im)
            for i,(item,box) in enumerate(zip(items,boxes)):
                if t<starts[i+1]:
                    continue
                x0,y0,x1,y1=map(round,box)
                d.rounded_rectangle((x0,y0,x1,y1),radius=max(3,u//38),fill=colors["outline"])
                progress=min(1.,(t-starts[i+1])/.25)
                d.line((x0+u*.025,y0+u*.025,x0+u*.025+(x1-x0-u*.05)*progress,y0+u*.025),
                       fill=colors["accent"],width=max(2,u//120))
                pad=round(u*.035)
                fit(d,item,(x0+pad,y0+pad,x1-x0-2*pad,y1-y0-2*pad),
                    font,color=colors["white"],max_size=round(u*.065),center=True)
            im.save(Path(temp)/f"{n:04}.png",compress_level=1)
        run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(Path(temp)/"%04d.png"),
             "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p","-c:v","libx264",
             "-preset","veryfast","-threads","1","-t",f"{seconds:.6f}",str(path)],timeout=180)
    return _METHOD
