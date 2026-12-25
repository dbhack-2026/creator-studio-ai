"""Bounded conditional state-change animation from explicit spoken clauses."""
import math
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw
from .direction_profile import feature

# No inferred cause, amount, object model or unstated direction.
_PATTERN = re.compile(r"(?P<trigger>When [A-Za-z][A-Za-z -]{2,65}), +"
                      r"(?P<subject>[A-Za-z][A-Za-z -]{0,35}?)\s+"
                      r"(?P<action>expands|contracts|rises|falls)\.?$", re.I)
_UNCERTAIN = re.compile(r"\b(?:not|no|never|without|cannot|may|might|could|"
                        r"perhaps|sometimes|usually|and|or|unless|except|fails?)\b", re.I)
_MODES={"expands":"expansion","contracts":"contraction","rises":"rise","falls":"fall"}


def enabled(profile=None):
    return feature(profile, "CREATOR_CAUSAL_DIRECTION")


def parse(narration):
    text=" ".join(narration.split())
    if _UNCERTAIN.search(text):
        return None
    match=_PATTERN.fullmatch(text)
    if not match:
        return None
    trigger,subject,action=match.group("trigger","subject","action")
    if not 3 <= len(trigger.split()) <= 10 or not 1 <= len(subject.split()) <= 5:
        return None
    # An explicit single conditional, not a quantified or compound claim.
    if re.search(r"\b(?:when|then|because)\b",trigger[5:],re.I):
        return None
    first,second=text.split(", ",1)
    return {"mode":_MODES[action.casefold()], "trigger":trigger,
            "subject":subject, "effect":subject+" "+action,
            "phrases":[first+",",second],
            "relationship":"explicit_conditional_state_change",
            "claim_verification":"unverified", "schematic_not_to_scale":True,
            "physical_simulation":False}


def plan(scene, profile=None):
    if (not enabled(profile) or scene.get("media_strategy")!="adaptive"
            or scene.get("visual_goal") not in ("show_action","explain_process")
            or (scene.get("graphic") or {}).get("motion")):
        return None
    return parse(scene["narration"])


def pose(mode, progress, size):
    """Dimensionless visual metaphor, not measured geometry or dynamics."""
    w,h=size
    u=min(w,h)
    p=max(0.,min(1.,progress))
    p=p*p*(3-2*p)
    cx=w*.50
    if mode in ("expansion","contraction"):
        q=p if mode=="expansion" else 1-p
        return cx,h*.46,u*(.09+.045*q)
    if mode in ("rise","fall"):
        q=p if mode=="rise" else 1-p
        return cx,h*(.53-.13*q),u*.085
    raise ValueError("Unsupported schematic state")


def render(path, direction, starts, size, font, seconds, run, fit, *, theme=None):
    if (len(starts)!=2 or starts[0]!=0 or not .5<=starts[1]<=seconds-.5):
        raise ValueError("State change needs two visible beats")
    w,h=size
    u=min(w,h)
    from .visual_theme import palette, gradient_at
    p=palette(theme)
    white=p["white"]
    muted=p["muted"]
    gold=p["secondary"]
    teal=p["accent"]
    bg=Image.new("RGB",size,p["base"])
    d=ImageDraw.Draw(bg)
    for y in range(h):
        t=y/h
        d.line((0,y,w,y),fill=gradient_at(p,t))
    fit(d,direction["trigger"],(round(w*.08),round(h*.075),round(w*.84),round(h*.12)),
        font,color=white,max_size=round(u*.073),center=True)
    # A conditional marker and fixed connector. The pulse marks the spoken
    # transition; it is not an asserted physical transfer path.
    cx=w*.5
    marker=h*.23
    end=h*.32
    d.line((cx,marker,cx,end),fill=(76,94,109),width=max(2,u//140))
    ar=max(4,u*.018)
    d.polygon([(cx-ar,end-ar),(cx+ar,end-ar),(cx,end+ar*.35)],fill=(76,94,109))
    mr=u*.025
    d.ellipse((cx-mr,marker-mr,cx+mr,marker+mr),fill=gold)
    mode=direction["mode"]
    if mode in ("rise","fall"):
        # Non-numeric endpoint guides, positioned behind the moving object.
        for y in (h*.40,h*.53):
            d.line((w*.30,y,w*.70,y),fill=(54,76,91),width=max(1,u//220))
    fit(d,"Schematic · not to scale",(round(w*.12),round(h*.022),round(w*.76),round(h*.04)),
        font,color=muted,max_size=round(u*.039),center=True)
    fps=min(12,max(1,int(360/max(seconds,.1))))
    with tempfile.TemporaryDirectory(prefix="causal-state-",dir=Path(path).parent) as temp:
        for n in range(math.ceil(seconds*fps)):
            t=n/fps
            im=bg.copy();d=ImageDraw.Draw(im)
            active=t>=starts[1]
            age=max(0.,t-starts[1])
            # All state changes finish within the second spoken clause.
            transition=min(.55,max(.25,(seconds-starts[1])*.75))
            p=max(0.,min(1.,age/transition))
            if active:
                py=marker+(end-marker)*min(1.,age/.24)
                d.line((cx,marker,cx,py),fill=gold,width=max(2,u//100))
                d.ellipse((cx-mr*.7,py-mr*.7,cx+mr*.7,py+mr*.7),fill=gold)
            x,y,r=pose(mode,p,size)
            # Honest symbolic body with a shaded edge, no physical model.
            d.ellipse((x-r,y-r,x+r,y+r),fill=teal,outline=(48,127,130),width=max(2,u//150))
            d.arc((x-r*.80,y-r*.80,x+r*.80,y+r*.80),195,290,fill=(180,245,229),width=max(2,u//170))
            # Retain the starting contour once the transition has occurred.
            # The dashed guide makes the relative change visible even in a
            # still frame, without displaying invented numerical magnitudes.
            if active and p > .05:
                ix,iy,ir=pose(mode,0.,size)
                box=(ix-ir,iy-ir,ix+ir,iy+ir)
                for angle in range(0,360,24):
                    d.arc(box,angle,angle+13,fill=(64,96,112),width=max(2,u//180))
                # Guide is deliberately unnumbered; the top disclaimer
                # remains visible for the entire schematic.
            label=direction["effect"] if active else direction["subject"]
            fit(d,label,(round(w*.08),round(h*.635),round(w*.84),round(h*.09)),font,
                color=white,max_size=round(u*.075),center=True)
            im.save(Path(temp)/f"{n:04}.png",compress_level=1)
        run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(Path(temp)/"%04d.png"),
             "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p",
             "-c:v","libx264","-preset","veryfast","-threads","1","-t",f"{seconds:.6f}",str(path)],timeout=180)
    return "animated_conditional_"+mode
