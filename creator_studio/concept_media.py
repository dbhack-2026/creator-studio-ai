"""Original stylized technology concept art, generated locally without external assets."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
import math
import random

SUBJECTS = ("smart glasses", "augmented reality headset", "printed circuit board", "camera lens", "smartphone street", "mobile phone", "city skyline", "microchip", "city street pedestrian", "people talking")

def generate(root: Path, *, animate_characters=False, subjects=()):
    root.mkdir(parents=True, exist_ok=False)
    manifest = []
    compositions = ("centered-product", "centered-product", "engineering-overhead",
                    "macro-detail", "device-in-city", "device-in-city",
                    "city-wide", "macro-detail", "human-context", "human-context")
    for i, subject in enumerate(SUBJECTS):
        rng = random.Random(710+i)
        w,h = 1080,1920
        im = Image.new("RGB",(w,h))
        d = ImageDraw.Draw(im)
        for y in range(h):
            t = y/h
            d.line((0,y,w,y), fill=(int(9+20*t),int(18+25*t),int(35+30*t)))
        glow = Image.new("RGB",(w,h))
        g = ImageDraw.Draw(glow)
        g.ellipse((80,300,1000,1300),fill=(12,70,90))
        im = Image.blend(im,glow.filter(ImageFilter.GaussianBlur(180)),.45)
        d = ImageDraw.Draw(im)
        for _ in range(90):
            x,y=rng.randrange(w),rng.randrange(h)
            r=rng.randrange(1,4)
            d.ellipse((x,y,x+r,y+r),fill=(45,85,110))
        cyan=(85,210,230)
        metal=(35,57,75)
        if i in (0,1):
            for x in (140,570):
                d.rounded_rectangle((x,650,x+370,940),radius=65,fill=metal,outline=cyan,width=12)
                d.rounded_rectangle((x+24,674,x+346,916),radius=45,fill=(18,52,70),outline=(65,110,130),width=4)
                if i==1:
                    for k in range(4):
                        d.line((x+65,720+k*40,x+250,720+k*40),fill=cyan,width=3)
            d.arc((480,680,600,820),180,360,fill=cyan,width=12)
            d.line((140,690,65,550),fill=metal,width=24)
            d.line((940,690,1015,550),fill=metal,width=24)
        elif i==2:
            d.rounded_rectangle((110,420,970,1300),radius=40,fill=(12,58,54),outline=cyan,width=5)
            for k in range(24):
                x=150+k*33
                d.line((x,460,x,650,540,800,x,1050,x,1260),fill=(65,145,125),width=3)
            d.rounded_rectangle((340,620,740,1020),radius=25,fill=(22,29,40),outline=(180,190,190),width=5)
            for k in range(12):
                y=650+k*28
                d.line((300,y,340,y),fill=(220,180,95),width=7)
                d.line((740,y,780,y),fill=(220,180,95),width=7)
        elif i==3:
            for r in range(400,20,-20):
                c=(20+r//12,35+r//9,55+r//7)
                d.ellipse((540-r,850-r,540+r,850+r),fill=c,outline=(65,100,120),width=3)
            d.ellipse((405,715,675,985),fill=(8,25,48),outline=cyan,width=6)
            d.ellipse((440,740,510,810),fill=(120,200,225))
        elif i == 7:
            # Macro chip package with gold contacts and a layered die.
            for k in range(18):
                p=180+k*40
                d.line((p,400,p,690),fill=(180,150,80),width=12)
                d.line((p,1110,p,1400),fill=(180,150,80),width=12)
            d.rounded_rectangle((130,650,950,1150),radius=42,fill=metal,outline=cyan,width=6)
            d.rounded_rectangle((290,740,790,1060),radius=20,fill=(14,35,45),outline=(100,170,180),width=5)
            for k in range(10):
                d.line((310,760+k*28,770,760+k*28),fill=(45,95,105),width=3)
        elif i in (8,9):
            # Stylized human silhouettes, not photographic evidence.
            for x in (210,760):
                d.ellipse((x-90,600,x+90,780),fill=metal,outline=cyan,width=5)
                d.rounded_rectangle((x-125,790,x+125,1240),radius=75,fill=metal)
            if i==8:
                d.line((0,1550,540,850,1080,1550),fill=(70,120,140),width=8)
            else:
                for x in (330,600):
                    d.rounded_rectangle((x,470,x+150,560),radius=25,outline=cyan,width=4)
        elif i == 6:
            for k in range(14):
                x=k*85-20
                top=rng.randrange(400,1050)
                d.rectangle((x,top,x+70,1500),fill=(20,42,58))
                for y in range(top+25,1450,60):
                    d.rectangle((x+15,y,x+30,y+18),fill=(70,120,140))
            d.line((0,1500,1080,1500),fill=cyan,width=4)
        else:
            for k in range(12):
                x=k*100-40
                top=rng.randrange(350,850)
                d.rectangle((x,top,x+80,1450),fill=(20,42,58))
                for y in range(top+30,1400,65):
                    d.rectangle((x+15,y,x+30,y+18),fill=(70,120,140))
            d.rounded_rectangle((330,490,750,1260),radius=55,fill=(8,15,25),outline=cyan,width=8)
            d.rounded_rectangle((355,535,725,1210),radius=25,fill=(24,65,85))
            for k in range(5):
                d.rounded_rectangle((390,600+k*105,690,670+k*105),radius=12,fill=(40,100,120))
        name=f"concept-{i}.png"
        im.save(root/name)
        manifest.append({"file":name,"tags":subject,"source":f"original:creator-studio-concept-{i}","photographer":"Creator Studio AI","license":"original","composition_id":compositions[i]})
    if animate_characters:
        from .character_motion import DIRECTIONS, encode_clip
        requested = {" ".join(s.lower().split()) for s in subjects}
        for item in manifest:
            direction = DIRECTIONS.get(item["tags"])
            if direction and item["tags"] in requested:
                name = Path(item["file"]).stem + "-motion.mp4"
                encode_clip(root / name, direction)
                item.update(file=name, duration=4., visual_type="character_animation",
                            composition_id="editorial-" + direction)
    (root/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")

