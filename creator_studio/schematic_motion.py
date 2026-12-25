"""Bounded, topic-independent animated diagrams, not literal subject reconstructions."""
from __future__ import annotations

import math
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw

MOTIONS = ("stage_progression", "rotation", "separation", "hinge_open", "hinge_close")


def render_schematic(path, labels, starts, motion, size, font, seconds, run, fit, *, theme=None):
    """Animate an explicitly selected schematic using only internal primitives.

    No generated code, numerical claims, physical simulation, external assets or
    implicit topic-specific geometry. Motion timing is illustrative.
    """
    if motion not in MOTIONS or not 0 < seconds <= 120:
        raise ValueError("Unsupported schematic animation")
    w, h = size
    unit = min(w,h)
    vertical = h > w
    white = (236,244,248)
    teal = (87,218,210)
    gold = (246,178,94)
    muted = (75,101,123)
    if theme:
        from .visual_theme import palette
        p=palette(theme)
        white,teal,gold,muted=(p[k] for k in ("white","accent","secondary","muted"))
    # Static lighting gradient, generated once. Bright subject, quiet background.
    small = Image.new("RGB",(96,96))
    pix = small.load()
    for y in range(96):
        for x in range(96):
            glow = max(0.,1-math.hypot((x-47)/65,(y-39)/60))
            pix[x,y] = (tuple(min(255,a+int(b*2*glow)) for a,b in zip(p["base"],p["gradient"])) if theme else (int(9+15*glow),int(15+28*glow),int(25+41*glow)))
    base = small.resize(size, Image.Resampling.BILINEAR)
    # Precompute the shaded puck once. Its highlight belongs to the object.
    radius = max(12,int(unit*.115))
    puck = Image.new("RGBA",(radius*2+4,radius*2+4))
    pd = ImageDraw.Draw(puck)
    for rr in range(radius,0,-1):
        f=1-rr/radius
        color=(*[int(v*(.50+.50*f)) for v in teal],255) if theme else (int(18+67*f),int(94+117*f),int(112+106*f),255)
        cx=radius+2-int(f*radius*.23)
        cy=radius+2-int(f*radius*.28)
        pd.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),fill=color)
    pd.ellipse((radius*.31,radius*.21,radius*.77,radius*.49),fill=(167,247,237,220))
    def ease(t):
        t=max(0.,min(1.,t))
        return t*t*(3-2*t)
    def dot(im,x,y):
        im.paste(puck,(round(x-puck.width/2),round(y-puck.height/2)),puck)
    def label(im,index):
        d=ImageDraw.Draw(im)
        # Captions remain in the lower safe zone; main annotation sits above it.
        y=int(h*.60)
        fit(d,labels[index],(int(w*.09),y,int(w*.82),int(h*.10)),font,
            color=white,max_size=int(unit*.075),center=True)
    fps=min(12,max(1,int(360/max(seconds,.1))))
    frame_count=math.ceil(seconds*fps)
    with tempfile.TemporaryDirectory(prefix="schematic-",dir=Path(path).parent) as temp:
        for n in range(frame_count):
            t=n/fps
            p=min(1.,t/max(seconds-1/fps,.1))
            im=base.copy()
            d=ImageDraw.Draw(im)
            active=max(i for i,start in enumerate(starts) if start<=t)
            if motion=="stage_progression":
                # A highlighted token travels through an abstract chronology;
                # it is not a claim that a physical substance is transferred.
                count=len(labels)
                if vertical:
                    centers=[(w*.50,h*(.20+.28*i/(count-1))) for i in range(count)]
                else:
                    centers=[(w*(.20+.60*i/(count-1)),h*.41) for i in range(count)]
                trail=max(2,unit//120)
                d.line(centers,fill=(40,67,87),width=trail*2)
                # The token reaches each stage at that phrase's estimated
                # narration onset, rather than racing ahead of the story.
                k=min(count-2,active)
                a,b=centers[k:k+2]
                frac=ease((t-starts[k])/max(.001,starts[k+1]-starts[k]))
                q=k+frac
                x,y=a[0]+(b[0]-a[0])*frac,a[1]+(b[1]-a[1])*frac
                d.line([*centers[:k+1],(x,y)],fill=teal,width=trail)
                for i,(cx,cy) in enumerate(centers):
                    rr=radius*.72
                    d.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),fill=(21,41,58),
                              outline=teal if i<=q else muted,width=trail)
                dot(im,x,y)
            elif motion=="rotation":
                # A perspective-like disk with a moving marker and fixed axis.
                cx,cy=w*.5,h*.36
                rr=unit*.26
                ry=rr*.75
                d.ellipse((cx-rr,cy-ry+unit*.025,cx+rr,cy+ry+unit*.025),fill=(12,35,50))
                d.ellipse((cx-rr,cy-ry,cx+rr,cy+ry),fill=(26,55,71),outline=muted,width=max(2,unit//140))
                angle=math.tau*p
                for k in range(4):
                    a=angle+k*math.pi/2
                    x,y=cx+rr*.85*math.cos(a),cy+ry*.85*math.sin(a)
                    d.line((cx,cy,x,y),fill=teal if k==0 else (61,105,122),width=max(3,unit//90))
                d.ellipse((cx-radius*.25,cy-radius*.25,cx+radius*.25,cy+radius*.25),fill=gold)
                dot(im,cx+rr*.85*math.cos(angle),cy+ry*.85*math.sin(angle))
            elif motion in ("hinge_open", "hinge_close"):
                # Fixed hinge and two endpoint positions in an abstract
                # overhead schematic. Closing reverses the exact path.
                x, y = w*.43, h*.37
                radius = unit*.35
                q = ease(p) if motion == "hinge_open" else 1-ease(p)
                angle = math.pi*.46*q
                ex, ey = x+radius*math.cos(angle), y-radius*math.sin(angle)
                thickness = max(5, int(unit*.034))
                d.line((x, y, x+radius, y), fill=muted, width=max(2, unit//170))
                # Dotted sweep arc is a visual guide, not measured angle data.
                box=(x-radius,y-radius,x+radius,y+radius)
                d.arc(box, start=276, end=360, fill=(39,73,90), width=max(2,unit//180))
                d.line((x,y,ex,ey), fill=teal, width=thickness)
                r=thickness*.68
                d.ellipse((x-r,y-r,x+r,y+r),fill=gold)
                dot(im,ex,ey)
            else:
                # Two shaded components move apart along a common axis; no
                # specific mechanical structure is asserted.
                cx,cy=w*.5,h*.36
                gap=unit*(.04+.20*ease(p))
                half=unit*.145
                d.line((cx-unit*.37,cy,cx+unit*.37,cy),fill=muted,width=max(1,unit//220))
                for side,color in ((-1,teal),(1,gold)):
                    x=cx+side*(gap/2+half)
                    y=cy
                    depth=unit*.055
                    d.polygon([(x-half,y-half),(x-half+depth,y-half-depth),(x+half+depth,y-half-depth),(x+half,y-half)],fill=tuple(min(255,c+20) for c in color))
                    d.polygon([(x+half,y-half),(x+half+depth,y-half-depth),(x+half+depth,y+half-depth),(x+half,y+half)],fill=tuple(int(c*.53) for c in color))
                    d.rounded_rectangle((x-half,y-half,x+half,y+half),radius=max(3,int(unit*.018)),fill=color)
                    d.rounded_rectangle((x-half*.78,y-half*.78,x+half*.78,y+half*.78),radius=max(2,int(unit*.012)),outline=tuple(int(c*.66) for c in color),width=max(2,unit//160))
            label(im,active)
            im.save(Path(temp)/f"{n:04}.png",compress_level=1)
        run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(Path(temp)/"%04d.png"),
             "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p",
             "-c:v","libx264","-preset","veryfast","-threads","1","-t",f"{seconds:.6f}",str(path)],timeout=180)
    return "schematic_"+motion

