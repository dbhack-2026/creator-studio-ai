"""Authored editorial graphics: bounded layouts, no invented data or external media."""
import re
from PIL import Image, ImageDraw, ImageFont
from .storycraft import scene_palette

LAYOUTS = ("sequence", "comparison")


def _words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def validate_graphic(value, narration):
    if not isinstance(value, dict) or not {"layout", "labels"} <= set(value) or set(value) - {"layout", "labels", "placement"}:
        raise ValueError("Graphic needs layout and labels")
    layout, labels = value["layout"], value["labels"]
    placement = value.get("placement", "standalone")
    if placement not in ("standalone", "overlay"):
        raise ValueError("Unsupported graphic placement")
    if layout not in LAYOUTS or not isinstance(labels, list) or not 2 <= len(labels) <= (2 if layout == "comparison" else 3):
        raise ValueError("Comparison needs two labels; sequence needs two or three")
    spoken = _words(narration)
    positions, normalized = [], []
    for label in labels:
        if not isinstance(label, str) or not 1 <= len(label.strip()) <= 40 or not 1 <= len(_words(label)) <= 5:
            raise ValueError("Graphic labels must contain one to five words, at most 40 characters")
        if any(ord(c) < 32 for c in label):
            raise ValueError("Graphic labels cannot contain control characters")
        words = _words(label)
        hits = [i for i in range(len(spoken)) if spoken[i:i+len(words)] == words]
        if not hits or words in normalized:
            raise ValueError("Graphic labels must be distinct phrases in the narration")
        positions.append(hits[0])
        normalized.append(words)
    if positions != sorted(set(positions)):
        raise ValueError("Graphic labels must follow narration order")
    return {"layout": layout, "labels": [x.strip() for x in labels], **({"placement": placement} if "placement" in value else {})}


def _fit(draw, content, bounds, font, *, color, max_size=None, center=False):
    x, y, w, h = bounds
    for size in range(max(10, min(max_size or 10000, int(min(w, h)*.75))), 7, -1):
        face = font(size)
        lines = []
        for word in content.split():
            trial = (lines[-1] + " " + word) if lines else word
            if lines and draw.textlength(trial, font=face) <= w:
                lines[-1] = trial
            else:
                lines.append(word)
        text = "\n".join(lines)
        spacing = max(2, size//5)
        box = draw.multiline_textbbox((0,0), text, font=face, spacing=spacing)
        if box[2]-box[0] <= w and box[3]-box[1] <= h:
            if center:
                draw.multiline_text((x+w/2,y+h/2), text, font=face, fill=color, spacing=spacing, anchor="mm", align="center")
            else:
                draw.multiline_text((x,y), text, font=face, fill=color, spacing=spacing)
            return
    raise ValueError("Graphic text cannot fit safe area")


def draw_graphic(path, graphic, narration, title, heading, size, font):
    """Render one native-resolution plate; return bounded reveal regions and timing."""
    graphic = validate_graphic(graphic, narration)
    w, h = size
    base, _, accent, outline = scene_palette(1 + sum(title.encode("utf-8")) % 4)
    background = "#%02x%02x%02x" % base
    im = Image.new("RGB", size, background)
    d = ImageDraw.Draw(im)
    margin = int(w*.08)
    d.rectangle((margin, int(h*.10), margin+int(w*.075), int(h*.11)), fill=accent)
    _fit(d, heading or title, (margin, int(h*.15), w-2*margin, int(h*.19)), font, color="white", max_size=int(min(w,h)*.10))
    count = len(graphic["labels"])
    vertical = h > w
    gap = int(min(w,h)*.025)
    regions = []
    top, bottom = int(h*.35), int(h*.66)
    spoken = _words(narration)
    for i, label in enumerate(graphic["labels"]):
        if vertical:
            height = (bottom-top-(count-1)*gap)//count
            x, y, width = margin, top+i*(height+gap), w-2*margin
        else:
            width = (w-2*margin-(count-1)*gap)//count
            x, y, height = margin+i*(width+gap), top, bottom-top
        if graphic["layout"] == "sequence" and i:
            # Connect sequential steps. The comparison layout intentionally has no arrows.
            if vertical:
                cx, cy = x+width//2, y-gap//2
                d.polygon([(cx-gap//3,cy-gap//4),(cx+gap//3,cy-gap//4),(cx,cy+gap//3)], fill=accent)
            else:
                cx, cy = x-gap//2, y+height//2
                d.polygon([(cx-gap//4,cy-gap//3),(cx-gap//4,cy+gap//3),(cx+gap//3,cy)], fill=accent)
        d.rounded_rectangle((x,y,x+width-2,y+height-2), radius=max(3, gap//2), fill=outline)
        stripe = max(3, int(w*.005))
        d.rectangle((x,y+gap,x+stripe,y+height-gap), fill=accent)
        pad = max(5, gap)
        _fit(d, label, (x+pad, y+pad, width-2*pad, height-2*pad), font, color="white", max_size=int(min(w,h)*.061), center=True)
        words = _words(label)
        position = next(k for k in range(len(spoken)) if spoken[k:k+len(words)] == words)
        # Timing follows narration order, estimated by word offset.
        regions.append((x,y,width,height, min(.85, position/max(1,len(spoken)))))
    im.save(path)
    return background, regions


def reveal_filter(background, regions, seconds):
    """Hide unreached content, then reveal at the corresponding spoken beat."""
    return "".join(f",drawbox=x={x}:y={y}:w={w}:h={h}:color={background.replace('#','0x')}:t=fill:enable='lt(t,{fraction*seconds:.3f})'"
                   for x,y,w,h,fraction in regions if fraction > 0)


def draw_overlays(folder, graphic, narration, title, size, font, seconds, scene_index):
    """Small, individually timed annotations that never replace the underlying shot."""
    graphic = validate_graphic(graphic, narration)
    w, h = size
    _, _, accent, _ = scene_palette(1 + sum(title.encode("utf-8")) % 4)
    words = _words(narration)
    margin = int(w*.07)
    width, height = int(w*.64), int(h*.12)
    results = []
    starts = []
    for label in graphic["labels"]:
        phrase = _words(label)
        index = next(i for i in range(len(words)) if words[i:i+len(phrase)] == phrase)
        starts.append(index/len(words)*seconds)
    for index, label in enumerate(graphic["labels"]):
        start = starts[index]
        end = min(seconds, start + 2.5, starts[index+1] if index+1<len(starts) else seconds)
        if end-start < .18:
            continue
        plate = Image.new("RGBA", (width, height), (0,0,0,0))
        d = ImageDraw.Draw(plate)
        pad = max(6, int(min(w,h)*.018))
        d.rounded_rectangle((0,0,width-1,height-1), radius=pad, fill=(12,22,33,210))
        d.rectangle((0,pad,max(2,pad//4),height-pad), fill=accent)
        _fit(d, label, (pad*2, 0, width-pad*3, height), font,
             color="white", max_size=int(min(w,h)*.045), center=True)
        path = folder/f"annotation-{scene_index:02}-{index:02}.png"
        plate.save(path)
        results.append((path,margin,int(h*.10),start,end))
    return results


def overlay_graph(base_filter, overlays):
    """FFmpeg labels are generated internally; caller data never enters expressions."""
    chain = "[0:v]" + base_filter + "[base0]"
    for i, (_, x, y, start, end) in enumerate(overlays):
        chain += (f";[base{i}][{i+2}:v]overlay=x={x}:y={y}:"
                  f"enable='between(t,{start:.3f},{end:.3f})'[base{i+1}]")
    return chain + f";[base{len(overlays)}]format=yuv420p[vout]"
