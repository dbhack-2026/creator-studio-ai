"""Original lightweight editorial illustrations (not generated photographs)."""
import math
import random
from PIL import ImageDraw

VISUALS = ("orbit", "network", "chip", "horizon")


def draw_illustration(image, style, accent, outline, seed):
    """Draw a composition in the upper half, keeping headline/caption areas clear."""
    d = ImageDraw.Draw(image)
    w, h = image.size
    cx, cy = w * .5, h * .29
    r = min(w * .25, h * .17)
    stroke = max(1, w // 220)
    rng = random.Random(seed)
    for _ in range(42):
        x, y = rng.uniform(.12,.88)*w, rng.uniform(.12,.48)*h
        d.ellipse((x,y,x+stroke,y+stroke),fill=outline)
    if style == "orbit":
        for k in (.75, 1.0, 1.25):
            d.ellipse((cx-r*k,cy-r*k,cx+r*k,cy+r*k),outline=outline,width=stroke)
        d.ellipse((cx-r*.62,cy-r*.62,cx+r*.62,cy+r*.62),fill=outline,outline=accent,width=stroke)
        for angle in (0.4,2.5,4.7):
            x,y=cx+r*math.cos(angle),cy+r*math.sin(angle)
            d.ellipse((x-r*.085,y-r*.085,x+r*.085,y+r*.085),fill=accent)
    elif style == "network":
        points=[(cx+r*math.cos(i*math.tau/7),cy+r*math.sin(i*math.tau/7)) for i in range(7)]
        for i,p in enumerate(points):
            d.line([p,(cx,cy),points[(i+2)%7]],fill=outline,width=stroke)
        for x,y in points+[(cx,cy)]:
            d.ellipse((x-r*.09,y-r*.09,x+r*.09,y+r*.09),fill=accent)
    elif style == "chip":
        for k in range(-3,4):
            offset=k*r*.23
            for sign in (-1,1):
                d.line((cx+offset,cy+sign*r*.58,cx+offset,cy+sign*r),fill=accent,width=stroke)
                d.line((cx+sign*r*.58,cy+offset,cx+sign*r,cy+offset),fill=outline,width=stroke)
        d.rounded_rectangle((cx-r*.65,cy-r*.65,cx+r*.65,cy+r*.65),radius=stroke*4,fill=outline,outline=accent,width=stroke)
        d.rectangle((cx-r*.3,cy-r*.3,cx+r*.3,cy+r*.3),outline=accent,width=stroke*2)
    elif style == "horizon":
        d.ellipse((cx-r*.55,cy-r*.8,cx+r*.55,cy+r*.3),fill=outline,outline=accent,width=stroke)
        for k in range(7):
            y=cy+r*.25+k*r*.12
            d.line((cx-r*1.3,y,cx+r*1.3,y),fill=outline,width=stroke)
        for k in range(-5,6):
            d.line((cx,cy+r*.25,cx+k*r*.26,cy+r*.98),fill=accent,width=stroke)
    else:
        raise ValueError("Unknown illustration style")
