"""Bounded, original animated editorial cutaways (not photographic footage)."""
import math
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, ImageDraw

SIZE = (540, 960)
FPS = 12
FRAMES = 48
# Authored motion directions; unsupported subject queries retain the still.
DIRECTIONS = {"city street pedestrian": "walking"}


def _person(draw, x, y, phase, *, jacket, facing=1, walking=False):
    """Articulated, independently moving limbs on a stationary composition."""
    swing = math.sin(phase)
    bob = round(5 * abs(swing)) if walking else 0
    y -= bob
    skin = "#d69a77"
    ink = "#172333"
    # Feet, legs, torso, head, foreground arm. Visible action rather than zoom.
    for sign in (-1, 1):
        stride = sign * 32 * swing if walking else sign * 12
        knee = (x+sign*13+stride*.45, y+110)
        foot = (x+stride+sign*12, y+163-abs(stride)*.18)
        draw.line([(x+sign*12,y+67),knee,foot],fill=ink,width=19,joint="curve")
        draw.line([foot,(foot[0]+facing*15,foot[1])],fill="#101923",width=12)
    draw.rounded_rectangle((x-39,y-21,x+39,y+83),radius=19,fill=jacket)
    draw.rectangle((x-10,y-38,x+10,y-17),fill=skin)
    draw.ellipse((x-29,y-93,x+29,y-34),fill=skin)
    draw.pieslice((x-31,y-97,x+31,y-32),180,355,fill="#25252f")
    # Silhouette reads as a pedestrian looking in direction of travel.
    draw.polygon([(x+facing*25,y-70),(x+facing*37,y-57),(x+facing*24,y-54)],fill=skin)
    draw.line((x+facing*8,y-70,x+facing*27,y-70),fill="#354955",width=4)
    draw.ellipse((x+facing*20-2,y-69,x+facing*20+2,y-65),fill=ink)
    for side in (-1,1):
        start=(x+side*32,y+1)
        reach=side*27*swing if walking else 0.
        end=(x+side*44+reach,y+61-abs(reach)*.75)
        elbow=(start[0]+side*12+reach*.35,y+31)
        draw.line([start,elbow,end],fill=jacket,width=19,joint="curve")
        draw.ellipse((end[0]-8,end[1]-8,end[0]+8,end[1]+8),fill=skin)


def frame(direction, progress):
    if direction not in DIRECTIONS.values() or not 0 <= progress <= 1:
        raise ValueError("Unsupported authored character direction")
    im=Image.new("RGB",SIZE,"#142638")
    d=ImageDraw.Draw(im)
    for y in range(SIZE[1]):
        f=y/SIZE[1]
        d.line((0,y,540,y),fill=(int(20+19*f),int(38+15*f),int(56+12*f)))
    # Stationary urban environment, independently animated pedestrian.
    for x,top,w in ((0,270,105),(109,180,97),(220,245,115),(346,135,90),(448,310,92)):
        d.rectangle((x,top,x+w,640),fill="#31475b")
        for yy in range(top+25,610,43):
            for xx in range(x+14,x+w-12,25):
                d.rectangle((xx,yy,xx+9,yy+15),fill="#617985")
    d.rectangle((0,610,540,647),fill="#71808a")
    d.polygon([(0,645),(540,645),(540,960),(0,960)],fill="#304858")
    d.rectangle((0,741,540,748),fill="#536470")
    # Small warm storefronts and pooling street light anchor the urban context.
    for x in (45,280,476):
        d.rounded_rectangle((x-23,551,x+23,610),radius=3,fill="#b39169")
        d.rectangle((x-19,555,x+19,578),fill="#e9c98f")
    for x in (80,455):
        d.line((x,418,x,641),fill="#131f2b",width=7)
        d.line((x,418,x+25,418),fill="#131f2b",width=7)
        d.rounded_rectangle((x+15,413,x+37,426),radius=3,fill="#eac78a")
    for x in range(-120,650,120):
        d.polygon([(x,665),(x+45,665),(x+85,737),(x+25,737)],fill="#a3b5b7")
    # Walking across the center of the shot; fixed landmark and background.
    x=115+310*progress
    d.ellipse((x-42,640,x+47,657),fill="#283b47")
    _person(d,x,478,progress*math.tau*3,jacket="#e2a65b",walking=True)
    return im


def encode_clip(path: Path, direction: str, *, freeze=False):
    """Render 48 frames, 540x960, 12fps; never loop or write media to repo."""
    if direction not in DIRECTIONS.values():
        raise ValueError("Unsupported authored character direction")
    with tempfile.TemporaryDirectory(prefix="creator-character-") as temp:
        root=Path(temp)
        for n in range(FRAMES):
            frame(direction,0. if freeze else n/(FRAMES-1)).save(root/f"frame-{n:03d}.png")
        subprocess.run(["ffmpeg","-nostdin","-y","-v","error","-framerate",str(FPS),
                        "-i",str(root/"frame-%03d.png"),"-vf","fps=30,format=yuv420p",
                        "-c:v","libx264","-threads","2","-t",str(FRAMES/FPS),str(path)],
                       check=True,timeout=60)
