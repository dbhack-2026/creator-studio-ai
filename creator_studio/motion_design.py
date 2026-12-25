"""Authored editorial graphics: bounded layouts, no invented data or external media."""
import re
from PIL import Image, ImageDraw, ImageFont
from .storycraft import scene_palette
from .visual_theme import palette, static_palette, gradient_at
from . import pacing_direction
from .schematic_motion import MOTIONS, render_schematic
from .studio_schematic import render_studio, STUDIO_MODELS, STUDIO_CAMERAS, STUDIO_LOOKS, STUDIO_ANNOTATIONS

LAYOUTS = ("sequence", "comparison")


def _words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def validate_graphic(value, narration):
    if not isinstance(value, dict) or not {"layout", "labels"} <= set(value) or set(value) - {"layout", "labels", "placement", "motion", "render_style", "studio_model", "studio_camera", "studio_look", "studio_annotation"}:
        raise ValueError("Graphic needs layout and labels")
    layout, labels = value["layout"], value["labels"]
    placement = value.get("placement", "standalone")
    if placement not in ("standalone", "overlay"):
        raise ValueError("Unsupported graphic placement")
    if layout not in LAYOUTS or not isinstance(labels, list) or not 2 <= len(labels) <= (2 if layout == "comparison" else 3):
        raise ValueError("Comparison needs two labels; sequence needs two or three")
    motion = value.get("motion")
    if "motion" in value and (motion not in MOTIONS or layout != "sequence" or placement != "standalone"
                              or (motion != "stage_progression" and len(labels) != 2)):
        raise ValueError("Unsupported standalone schematic motion")
    if "render_style" in value and (value["render_style"] != "studio_3d" or not motion):
        raise ValueError("studio_3d requires standalone schematic motion")
    if "studio_model" in value:
        model=value["studio_model"]
        if (value.get("render_style") != "studio_3d" or not isinstance(model,str)
                or STUDIO_MODELS.get(model) != motion
                or (model in ("seed_germination", "component_assembly", "lid_tray", "gate_cart") and len(labels) != 3)):
            raise ValueError("Incompatible studio model for schematic motion")
    if "studio_camera" in value and (value.get("render_style") != "studio_3d"
                                     or value["studio_camera"] not in STUDIO_CAMERAS
                                     or (value["studio_camera"] == "story_reveal" and motion != "stage_progression")):
        raise ValueError("Unsupported studio camera")
    if "studio_look" in value and (value.get("render_style") != "studio_3d"
                                   or value["studio_look"] not in STUDIO_LOOKS):
        raise ValueError("Unsupported studio look")
    if "studio_annotation" in value and (value.get("render_style") != "studio_3d"
                                          or value["studio_annotation"] not in STUDIO_ANNOTATIONS):
        raise ValueError("Unsupported studio annotation")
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
    return {"layout": layout, "labels": [x.strip() for x in labels], **({"placement": placement} if "placement" in value else {}), **({"motion": motion} if motion is not None else {}), **{key: value[key] for key in ("render_style", "studio_model", "studio_camera", "studio_look", "studio_annotation") if key in value}}


def label_schedule(narration, labels, seconds, chunks=(), *, first_at_zero=False, legacy_cap=False):
    """Map spoken labels onto measured speech chunks, estimating within each.

    Only a complete, ordered, text-matching duration map can change the
    visual schedule. This is chunk-level evidence, not word alignment.
    """
    import math
    words = _words(narration)
    offsets = [next(i for i in range(len(words)) if words[i:i+len(_words(label))] == _words(label))
               for label in labels]
    starts = [offset/len(words)*seconds for offset in offsets]
    method = "estimated_narration_word_offsets"
    valid = (isinstance(chunks, (list, tuple)) and 2 <= len(chunks) <= len(words)
             and all(isinstance(c, (list, tuple)) and len(c) == 2
                     and isinstance(c[0], str) and _words(c[0])
                     and isinstance(c[1], (int, float)) and not isinstance(c[1], bool)
                     and math.isfinite(c[1]) and c[1] > 0 for c in chunks))
    if valid:
        joined = " ".join(" ".join(c[0].split()) for c in chunks)
        valid = (joined == " ".join(narration.split())
                 and [word for c in chunks for word in _words(c[0])] == words
                 and abs(sum(c[1] for c in chunks)-seconds) <= .10)
    if valid:
        cursor = 0.
        positions = []
        for phrase, duration in chunks:
            count = len(_words(phrase))
            positions.extend(cursor + duration*i/count for i in range(count))
            cursor += duration
        measured = [positions[offset] for offset in offsets]
        if len(positions) == len(words) and all(0 <= t < seconds for t in measured):
            # Keep distinct phases renderable, even on very short chunks.
            # The existing estimated schedule remains the conservative fallback.
            if all(b-a >= 1/12 for a,b in zip(measured, measured[1:])) and seconds-measured[-1] >= 1/12:
                starts = measured
                method = "measured_chunk_boundaries_estimated_within_chunks"
    if legacy_cap and method == "estimated_narration_word_offsets":
        starts = [min(.85*seconds,t) for t in starts]
    if first_at_zero:
        starts[0] = 0.
    return {"method": method, "starts_seconds": starts,
            "measured_chunk_count": len(chunks) if method.startswith("measured_") else 0,
            "word_alignment_verified": False}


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


def draw_graphic(path, graphic, narration, title, heading, size, font, *, seconds=1., chunks=(), timing_evidence=None, theme=None):
    """Render one native-resolution plate; return bounded reveal regions and timing."""
    graphic = validate_graphic(graphic, narration)
    w, h = size
    base, _, accent, outline = static_palette(theme,scene_palette(1 + sum(title.encode("utf-8")) % 4))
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
    schedule = label_schedule(narration, graphic["labels"], seconds, chunks, legacy_cap=True)
    if timing_evidence is not None:
        timing_evidence.update(schedule)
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
        regions.append((x,y,width,height, schedule["starts_seconds"][i]/seconds))
    im.save(path)
    return background, regions


def reveal_filter(background, regions, seconds):
    """Hide unreached content, then reveal at the corresponding spoken beat."""
    return "".join(f",drawbox=x={x}:y={y}:w={w}:h={h}:color={background.replace('#','0x')}:t=fill:enable='lt(t,{fraction*seconds:.3f})'"
                   for x,y,w,h,fraction in regions if fraction > 0)


def draw_overlays(folder, graphic, narration, title, size, font, seconds, scene_index, *, chunks=(), timing_evidence=None, theme=None):
    """Small, individually timed annotations that never replace the underlying shot."""
    graphic = validate_graphic(graphic, narration)
    w, h = size
    _, _, accent, _ = static_palette(theme,scene_palette(1 + sum(title.encode("utf-8")) % 4))
    margin = int(w*.07)
    width, height = int(w*.64), int(h*.12)
    results = []
    schedule = label_schedule(narration, graphic["labels"], seconds, chunks)
    if timing_evidence is not None:
        timing_evidence.update(schedule)
    starts = schedule["starts_seconds"]
    for index, label in enumerate(graphic["labels"]):
        start = starts[index]
        end = min(seconds, start + 2.5, starts[index+1] if index+1<len(starts) else seconds)
        if end-start < .18:
            continue
        plate = Image.new("RGBA", (width, height), (0,0,0,0))
        d = ImageDraw.Draw(plate)
        pad = max(6, int(min(w,h)*.018))
        d.rounded_rectangle((0,0,width-1,height-1), radius=pad, fill=(*palette(theme)["caption_bg"],210))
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



def render_adaptive_graphic(path, graphic, narration, title, goal, size, font, seconds, run, render_evidence=None, *, chunks=(), timing_evidence=None, comparison=None, causal=None, components=None, direction_profile=None, theme=None, pacing_style=None, layout_variant=None):
    """Animate narration-grounded phrases, not fabricated subject illustrations.

    Only use a relationship diagram for an actual comparison or explicit
    sequence; an isolated action remains kinetic typography. Encode a bounded
    temporary frame sequence through the existing FFmpeg runner.
    """
    import math
    import tempfile
    from pathlib import Path

    graphic = validate_graphic(graphic, narration)
    labels = graphic["labels"]
    words = _words(narration)
    offsets = [next(i for i in range(len(words)) if words[i:i+len(_words(label))] == _words(label))
               for label in labels]
    schedule = label_schedule(narration, labels, seconds, chunks, first_at_zero=True)
    if timing_evidence is not None:
        timing_evidence.update(schedule)
    starts = schedule["starts_seconds"]
    if comparison is not None and goal == "compare":
        from . import quantitative_direction
        import subprocess
        try:
            comparison_schedule = label_schedule(narration, comparison["phrases"], seconds,
                                                 chunks, first_at_zero=True)
            method = quantitative_direction.render(path, comparison, comparison_schedule["starts_seconds"],
                                                   size, font, seconds, run, _fit,theme=theme)
            if timing_evidence is not None:
                timing_evidence.update(comparison_schedule)
            if render_evidence is not None:
                render_evidence["quantitative_direction"] = {**comparison, "applied": True,
                                                              "timing": comparison_schedule}
            return method
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, StopIteration):
            Path(path).unlink(missing_ok=True)
            if render_evidence is not None:
                render_evidence["quantitative_direction"] = {"applied": False, "reason": "chart_render_failed"}
    if causal is not None and not graphic.get("motion"):
        from . import causal_direction
        import subprocess
        try:
            causal_schedule = label_schedule(narration, causal["phrases"], seconds,
                                             chunks, first_at_zero=True)
            method = causal_direction.render(path, causal, causal_schedule["starts_seconds"],
                                             size, font, seconds, run, _fit,theme=theme)
            if timing_evidence is not None:
                timing_evidence.update(causal_schedule)
            if render_evidence is not None:
                render_evidence["causal_direction"] = {**causal, "applied": True, "timing": causal_schedule}
            return method
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, StopIteration):
            Path(path).unlink(missing_ok=True)
            if render_evidence is not None:
                render_evidence["causal_direction"] = {"applied":False,"reason":"state_render_failed"}
    if components is not None and not graphic.get("motion"):
        from . import component_direction
        import subprocess
        try:
            component_schedule = label_schedule(narration, components["phrases"], seconds,
                                                chunks, first_at_zero=True)
            method = component_direction.render(path, components, component_schedule["starts_seconds"],
                                                size, font, seconds, run, _fit, theme=theme)
            if timing_evidence is not None:
                timing_evidence.update(component_schedule)
            if render_evidence is not None:
                render_evidence["component_direction"] = {**components,"applied":True,"timing":component_schedule}
            return method
        except (ValueError,OSError,RuntimeError,subprocess.SubprocessError,StopIteration):
            Path(path).unlink(missing_ok=True)
            if render_evidence is not None:
                render_evidence["component_direction"] = {"applied":False,"reason":"component_render_or_timing_unavailable"}
    if graphic.get("motion"):
        if graphic.get("render_style") == "studio_3d":
            model, camera = graphic.get("studio_model"), graphic.get("studio_camera","fixed")
            look = graphic.get("studio_look","classic")
            annotation = graphic.get("studio_annotation","beat")
            method, reason = render_studio(path, labels, starts, graphic["motion"], size, font, seconds, run, _fit,
                model=model, camera=camera, look=look, annotation=annotation, evidence=render_evidence, profile=direction_profile)
            if render_evidence is not None:
                render_evidence.update(schematic_render_requested="studio_3d",
                    schematic_render_actual="studio_3d" if method else "diagram_2d",
                    schematic_render_reason=reason, schematic_model_requested=model or "generic",
                    schematic_camera_requested=camera, schematic_look_requested=look,
                    schematic_annotation_requested=annotation)
                if not method:
                    render_evidence.update(schematic_model_actual=None, schematic_camera_actual=None, schematic_look_actual=None, schematic_annotation_actual=None)
            if method:
                return method
        return render_schematic(path, labels, starts, graphic["motion"], size, font, seconds, run, _fit,theme=theme)
    # A single sentence starting with "first"/"then" is not two stages.
    sequential = goal == "explain_process" and any(
        word in ("then", "next", "finally", "afterward", "afterwards")
        for word in words[offsets[0]+1:offsets[-1]+1])
    method = ("animated_comparison" if goal == "compare" else
              "animated_sequence" if sequential else "kinetic_narration")
    w, h = size
    unit = min(w, h)
    p = palette(theme)
    base,accent,secondary,white,muted = (p[k] for k in ("base","accent","secondary","white","muted"))
    bg = Image.new("RGB", size, base)
    draw = ImageDraw.Draw(bg)
    # Subtle depth without a generic science/technology illustration.
    for y in range(h):
        t = y / h
        draw.line((0,y,w,y), fill=gradient_at(p,t))
    draw.line((int(w*.09),int(h*.15),int(w*.91),int(h*.15)),fill=(62,79,94),width=max(1,unit//240))
    _fit(draw, title[:40], (int(w*.09),int(h*.075),int(w*.82),int(h*.06)), font,
         color=muted, max_size=int(unit*.043))
    paced = (pacing_direction.plan(narration,labels,starts,seconds,schedule["method"])
             if pacing_style == pacing_direction.EDITORIAL_BEATS and method == "kinetic_narration" else None)
    prepared = pacing_direction.prepare(paced["beats"],size,font,_fit,p) if paced else None
    if paced and render_evidence is not None:
        render_evidence["pacing_direction"] = paced
    alternate = (layout_variant=="asymmetric_statement_v1" and method=="kinetic_narration" and not paced)
    if alternate and render_evidence is not None:
        render_evidence["layout_variant"]=layout_variant
    from . import narrative_sequence
    role_plate=None
    role_start=0.
    if layout_variant in narrative_sequence.VARIANTS and method=="kinetic_narration" and paced:
        probe={"narration":narration,"media_strategy":"adaptive","visual_goal":goal,"graphic":graphic}
        if narrative_sequence.cue(probe)==layout_variant:
            role_start=0. if layout_variant==narrative_sequence.OPENING else starts[-1]
            role_plate=narrative_sequence.prepare(narration,layout_variant,size,font,_fit,p)
            if render_evidence is not None:
                render_evidence.update(layout_variant=layout_variant,narrative_bookend={"text":narration,"role":layout_variant,"start_seconds":role_start})
    colors = p
    vertical = h > w
    count = len(labels)
    plates = []
    for i, label in enumerate([] if paced else labels):
        pw = int(w*(.80 if vertical or method == "kinetic_narration" else (.25 if count == 3 else .38)))
        ph = int(h*(.28 if method == "kinetic_narration" else .12 if count == 3 else .17))
        if alternate:
            pw,ph=int(w*(.69 if vertical else .56)),int(h*.29)
        plate = Image.new("RGBA",(pw,ph))
        _fit(ImageDraw.Draw(plate), label, (0,0,pw,ph),font,color=white,
             max_size=int(unit*(.10 if method == "kinetic_narration" else .068)),center=not alternate)
        plates.append(plate)

    def ease(value):
        t = max(0., min(1., value))
        return t*t*(3-2*t)

    # Cap intermediate frame count and clean all PNGs on success/failure.
    fps = min(12, max(1, int(360/max(seconds, .1))))
    frames = math.ceil(seconds*fps)
    with tempfile.TemporaryDirectory(prefix="motion-", dir=Path(path).parent) as temp:
        for n in range(frames):
            t = n/fps
            image = bg.copy()
            d = ImageDraw.Draw(image)
            active = max(i for i, start in enumerate(starts) if start <= t)
            if role_plate is not None and t>=role_start:
                narrative_sequence.draw(image,role_plate,layout_variant,ease((t-role_start)/.30),colors)
            elif paced:
                pacing_direction.draw_beat(image,paced["beats"][active],prepared[active],t,colors)
            elif method == "kinetic_narration":
                p = ease((t-starts[active])/.36)
                plate = plates[active]
                if alternate:
                    # A left-aligned editorial focal area and quiet negative
                    # space, rather than a second centered slide.
                    x=int(w*.13)
                    y=int(h*.31+(1-p)*unit*.035)
                    d.rounded_rectangle((int(w*.075),int(h*.26),int(w*.90 if vertical else w*.76),int(h*.64)),
                                        radius=max(4,unit//35),fill=colors["outline"])
                    d.rectangle((int(w*.088),int(h*.29),int(w*.10),int(h*(.29+.30*p))),fill=accent)
                else:
                    x = (w-plate.width)//2
                    y = int(h*.43-plate.height/2 + (1-p)*unit*.08)
                    d.rounded_rectangle((int(w*.13),int(h*.62),int(w*(.13+.74*p)),int(h*.63)),
                                        radius=max(1,unit//180),fill=accent)
                image.paste(plate,(x,y),plate)
            else:
                # Two distinct zones for contrast; a connecting line only for
                # explicit ordering. No implied quantitative values.
                if vertical:
                    centers = [(w*.5,h*(.30+i*.32/max(1,count-1))) for i in range(count)]
                else:
                    centers = [(w*((.2+i*.60/max(1,count-1)) if count == 3 else (.27+i*.46/max(1,count-1))),h*.44) for i in range(count)]
                if method == "animated_sequence":
                    for a,b in zip(centers,centers[1:]):
                        d.line((a,b),fill=(62,79,94),width=max(2,unit//110))
                    if active:
                        a,b=centers[active-1],centers[active]
                        progress=ease((t-starts[active])/.48)
                        d.line((a,(a[0]+(b[0]-a[0])*progress,a[1]+(b[1]-a[1])*progress)),
                               fill=accent,width=max(3,unit//80))
                else:
                    if vertical:
                        d.line((w*.12,h*.50,w*.88,h*.50),fill=muted,width=max(1,unit//240))
                    else:
                        d.line((w*.50,h*.25,w*.50,h*.66),fill=muted,width=max(1,unit//240))
                for i, (cx,cy) in enumerate(centers):
                    if t < starts[i]:
                        continue
                    p = ease((t-starts[i])/.40)
                    plate = plates[i]
                    color = accent if i == 0 or method == "animated_sequence" else secondary
                    # Clear the line beneath the text and use an accent marker.
                    pad = int(unit*(.015 if count == 3 else .025))
                    d.rounded_rectangle((cx-plate.width/2-pad,cy-plate.height/2-pad,
                                         cx+plate.width/2+pad,cy+plate.height/2+pad),
                                        radius=pad,fill=(25,37,52))
                    d.line((cx-unit*.14,cy-plate.height/2-pad,cx-unit*.14+unit*.28*p,cy-plate.height/2-pad),
                           fill=color,width=max(2,unit//100))
                    image.paste(plate,(int(cx-plate.width/2),int(cy-plate.height/2+(1-p)*unit*.04)),plate)
            image.save(Path(temp)/f"{n:04}.png",compress_level=1)
        run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(Path(temp)/"%04d.png"),
             "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p","-c:v","libx264","-preset","veryfast","-threads","1",
             "-t",f"{seconds:.6f}",str(path)],timeout=180)
    return method
