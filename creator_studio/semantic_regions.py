"""Image-bound, vision-director region handoff; no automatic model inference."""
import base64
import io
import re

ROLES = ("moving_material", "opaque_foreground", "transparent_material", "static_background", "uncertain")

def _scene_id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value):
        raise ValueError("Invalid semantic scene ID")
    return value

def prepare(asset, scene_id, intent):
    """Return a bounded image plus the exact source identity to a vision director."""
    from .visual_asset import validate_asset, read_image
    from .scene_contract import _text
    from PIL import Image
    asset=validate_asset(asset)
    if "motion" in asset: raise ValueError("Semantic analysis requires a still primary asset")
    scene_id=_scene_id(scene_id)
    intent=_text(intent,"motion intent",300)
    image=read_image(asset); size=list(image.size)
    image.thumbnail((960,960),Image.Resampling.LANCZOS)
    buf=io.BytesIO(); image.save(buf,format="JPEG",quality=85)
    return {"version":1,"scene_id":scene_id,"source_sha256":asset["sha256"],
            "source_dimensions":size,"preview_dimensions":list(image.size),
            "image_jpeg_base64":base64.b64encode(buf.getvalue()).decode("ascii"),
            "motion_intent":intent,"roles":list(ROLES),
            "coordinate_space":"normalized entire upright source, x right, y down",
            "instructions":"Identify only visible regions. Return version, scene_id, source_sha256, origin (chatgpt_vision or operator_reviewed), regions. Each region has id, label, role. Moving material uses a convex polygon and effect {kind: advected_water or reflected_light, direction:[dx,dy], speed, strength}; opaque foreground uses a simple polygon, optional refine; other roles use box [x0,y0,x1,y1] and never drive motion or occlusion. Do not invent motion or mask transparent interiors. Use uncertain if ambiguous. This is a director observation, not independently verified segmentation."}

def validate(report, expected_sha=None, expected_scene_id=None):
    from .scene_contract import _text
    from .layered_motion import _number
    from .environment_motion import validate_effect
    from .foreground_occlusion import validate_regions
    if not isinstance(report,dict) or set(report)!={"version","scene_id","source_sha256","origin","regions"} or type(report["version"]) is not int or report["version"]!=1:
        raise ValueError("Invalid semantic region report")
    sid=_scene_id(report["scene_id"]); sha=report["source_sha256"]
    if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{64}",sha): raise ValueError("Invalid semantic source digest")
    if expected_sha is not None and sha!=expected_sha: raise ValueError("Semantic source mismatch")
    if expected_scene_id is not None and sid!=expected_scene_id: raise ValueError("Semantic scene mismatch")
    if report["origin"] not in ("chatgpt_vision","operator_reviewed"): raise ValueError("Unknown semantic report origin")
    rows=report["regions"]
    if not isinstance(rows,list) or not 1<=len(rows)<=16: raise ValueError("Expected 1–16 semantic regions")
    ids=set();out=[];foreground=[];moving=0
    for row in rows:
        if not isinstance(row,dict) or not {"id","label","role"}<=set(row): raise ValueError("Invalid semantic region")
        rid=row["id"]; role=row["role"]
        if not isinstance(rid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",rid) or rid in ids: raise ValueError("Unique semantic region IDs required")
        ids.add(rid)
        if role not in ROLES: raise ValueError("Unknown semantic role")
        entry={"id":rid,"label":_text(row["label"],"region label",100),"role":role}
        common=set(entry)
        if role=="moving_material":
            if set(row)!=common|{"polygon","effect"} or not isinstance(row["effect"],dict) or set(row["effect"])!={"kind","direction","speed","strength"}:
                raise ValueError("Moving material requires explicit effect and polygon")
            effect=validate_effect({**row["effect"],"polygon":row["polygon"]})
            entry["polygon"]=effect.pop("polygon");entry["effect"]=effect;moving+=1
        elif role=="opaque_foreground":
            if not common|{"polygon"}<=set(row) or set(row)-common-{"polygon","refine"}: raise ValueError("Invalid opaque foreground region")
            contour=validate_regions([{k:row[k] for k in ("id","polygon","refine") if k in row}])[0]
            foreground.append(contour);entry.update(contour)
        else:
            if set(row)!=common|{"box"} or not isinstance(row["box"],list) or len(row["box"])!=4: raise ValueError("Annotation-only region requires a box")
            box=[_number(v,0,1) for v in row["box"]]
            if box[0]>=box[2] or box[1]>=box[3]: raise ValueError("Invalid semantic annotation box")
            entry["box"]=box
        out.append(entry)
    validate_regions(foreground)
    if not 1<=moving<=3: raise ValueError("Semantic animation requires 1–3 explicit moving material regions")
    return {"version":1,"scene_id":sid,"source_sha256":sha,"origin":report["origin"],"regions":out}

def layers(report):
    report=validate(report)
    env=[{**r["effect"],"polygon":r["polygon"]} for r in report["regions"] if r["role"]=="moving_material"]
    fg=[{k:r[k] for k in ("id","polygon","refine") if k in r} for r in report["regions"] if r["role"]=="opaque_foreground"]
    return {"wide":env,"detail":[]},{"wide":fg,"detail":[]}

def bind(asset,scene_id,report):
    """Compile director observations to a continuous animation on the same plate."""
    from .visual_asset import validate_asset,read_image
    asset=validate_asset(asset)
    if "motion" in asset: raise ValueError("Semantic binding cannot overwrite authored motion")
    report=validate(report,asset["sha256"],_scene_id(scene_id))
    read_image(asset)
    env,fg=layers(report)
    motion={"effect":"layered_scene","source":asset,"detail_source":None,"actors":[],
            "wide":{"focus":[.5,.5],"zoom":1,"end_zoom":1.025},
            "detail":{"focus":[.5,.5],"zoom":1},"cut_fraction":.5,"flow":None,
            "single_shot":True,"environment":env,"semantic_map":report}
    if fg["wide"]: motion["foreground"]=fg
    return validate_asset({**asset,"motion":motion})

def receipt(report):
    return {"origin":report["origin"],"source_sha256":report["source_sha256"],"scene_id":report["scene_id"],
            "regions":[{k:r[k] for k in ("id","label","role")} for r in report["regions"]],
            "semantic_verified":False,"requires_editorial_review":True}
