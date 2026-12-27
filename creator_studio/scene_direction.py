"""Structured handoff for an external creative director, e.g. ChatGPT.

A shared style brief and narration-bound shot intentions are transformed into
asset requests, then bound to hash-pinned staged assets and validated motion.
No LLM, paid API or topic-specific mapping is invoked by this module.
"""
import re
from .limits import cloud_mode
from .scene_contract import _text
from .visual_asset import validate_asset

INTENTS=("establish","process","detail","payoff")
REQUIRED={"scene_id","narration","subject","action","setting","intent","visual_beat","motion_intent","seconds"}

def prepare(direction):
    if cloud_mode(): raise ValueError("Creative direction handoff is local-only")
    if not isinstance(direction,dict) or set(direction)!={"version","title","format","style","scenes"} or type(direction["version"]) is not int or direction["version"]!=1:
        raise ValueError("Invalid creative direction package")
    title=_text(direction["title"],"title",160)
    fmt=direction["format"]
    if fmt not in ("vertical","landscape"): raise ValueError("Invalid creative format")
    style=_text(direction["style"],"style",500)
    scenes=direction["scenes"]
    if not isinstance(scenes,list) or not 1<=len(scenes)<=12: raise ValueError("Expected 1–12 directed scenes")
    ids=set();out=[]
    for row in scenes:
        if not isinstance(row,dict) or not REQUIRED <= set(row) or set(row)-REQUIRED-{"motion_required"}: raise ValueError("Invalid directed scene")
        sid=row["scene_id"]
        if not isinstance(sid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",sid) or sid in ids:
            raise ValueError("Unique directed scene IDs required")
        ids.add(sid)
        if row["intent"] not in INTENTS: raise ValueError("Unknown shot intent")
        if type(row["seconds"]) not in (int,float) or not 1.5<=row["seconds"]<=12: raise ValueError("Shot duration outside budget")
        entry={k:_text(row[k],k,length) for k,length in (("narration",350),("subject",60),("action",35),("setting",23),("visual_beat",400),("motion_intent",300))}
        if type(row.get("motion_required",False)) is not bool: raise ValueError("motion_required must be boolean")
        out.append({"scene_id":sid,**entry,"intent":row["intent"],"seconds":float(row["seconds"]),
                    **({"motion_required":row["motion_required"]} if "motion_required" in row else {})})
    return {"version":1,"title":title,"format":fmt,"style":style,"scenes":out}

def requests(direction):
    d=prepare(direction)
    orientation="9:16 portrait" if d["format"]=="vertical" else "16:9 landscape"
    return {"direction":d,"asset_requests":[{"scene_id":s["scene_id"],"duration_estimate_seconds":s["seconds"],
        "narration":s["narration"],"image_brief":f"Original {orientation} cinematic image. Shared continuity: {d['style']}. Shot intent: {s['intent']}. {s['visual_beat']} Depict {s['subject']} {s['action']} in {s['setting']}. Keep captions readable; no text or logos.",
        "motion_brief":s["motion_intent"],
        "motion_required":s.get("motion_required",False),
        "preferred_asset":"provided_video" if s.get("motion_required") else "provided_image",
        "video_brief":f"Original or authorized {orientation} continuous shot, {s['seconds']} seconds. {s['visual_beat']} Actual action: {s['motion_intent']}. Maintain {d['style']}. No source audio reused; supply a reviewed MP4, never simulate availability.",
        "state_asset_guidance":"For actions that change a visible state, supply reviewed matched initial and final plates with identical framing, fixed surroundings, and explicit localized action regions and start/end timing. For linked mechanical or character parts, supply a matched clean plate, source with separated visible parts, and parent-relative joint keyframes. Otherwise use existing actor or environment motion.",
        "foreground_brief":"Trace visible opaque foreground contours (railings, window frames, hands, glass rim segments) that should remain in front of all moving layers; bind them as per-shot foreground polygons from the matched clean plate. Do not mask transparent interiors. For a coarse opaque contour optionally bind refine: {method: seeded_color_v1, radius: 0.006}; inspect the candidate and leave thin or ambiguous materials unchanged.",
        "semantic_brief":"For localized material motion, call prepare_semantic_scene with the staged image, inspect it visually, and return a source-bound semantic_map in the binding. Transparent and uncertain regions are annotations only.",
        "sound_brief":"Provide isolated original ambience/action sounds for this shot; bind their start/end to scene fractions or rendered state/joint events.","review_required":True} for s in d["scenes"]],
        "status":"awaiting_reviewed_assets","automatic_generation":False}

def compile(direction,bindings):
    from .engine import validate
    d=prepare(direction)
    if not isinstance(bindings,list) or len(bindings)!=len(d["scenes"]):
        raise ValueError("Supply exactly one binding per directed scene")
    by_id={}
    for row in bindings:
        if not isinstance(row,dict) or "scene_id" not in row or len({"visual_asset","video_asset"} & set(row)) != 1 or set(row)-{"scene_id","visual_asset","video_asset","narration_asset","sound_cues","semantic_map"}:
            raise ValueError("Invalid directed asset binding")
        sid=row["scene_id"]
        if not isinstance(sid,str) or sid in by_id: raise ValueError("Unique binding IDs required")
        by_id[sid]=row
    if set(by_id)!={s["scene_id"] for s in d["scenes"]}: raise ValueError("Binding IDs must match direction")
    scenes=[];seen=set()
    for s in d["scenes"]:
        row=by_id[s["scene_id"]]
        if "video_asset" in row:
            from .video_asset import validate_asset as validate_video
            if "semantic_map" in row: raise ValueError("Still semantic maps cannot describe video")
            asset=validate_video(row["video_asset"])
            visual={"media_strategy":"provided_video","video_asset":asset}
        else:
            if s.get("motion_required"): raise ValueError("Motion-required scene needs native video; no image fallback")
            asset=validate_asset(row["visual_asset"])
            visual={"media_strategy":"provided_image","visual_asset":asset}
        if "visual_asset" in row and "semantic_map" in row:
            from .semantic_regions import bind
            asset=bind(asset,s["scene_id"],row["semantic_map"])
            visual["visual_asset"]=asset
        if "visual_asset" in row and (not asset.get("motion") or asset["motion"]["effect"]!="layered_scene"):
            raise ValueError("Directed scene requires a layered motion contract")
        if asset["sha256"] in seen: raise ValueError("Each directed scene requires a distinct primary shot")
        seen.add(asset["sha256"])
        scenes.append({"scene_id":s["scene_id"],"narration":s["narration"],"heading":s["subject"],"subject":s["subject"],
                       "action":s["action"],"setting":s["setting"],**visual,
                       **({"sound_cues":row["sound_cues"]} if "sound_cues" in row else {}),
                       **({"narration_asset":row["narration_asset"]} if "narration_asset" in row else {})})
    return validate({"schema_version":1,"title":d["title"],"format":d["format"],"tts":"kokoro","stock":False,
                     "production_profile":"editorial_v1","assembly_style":"frame_locked_v1","scenes":scenes})
