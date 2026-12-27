"""Local cutout-layer choreography on original, reviewed image plates.

Coordinates are normalized in source/canvas space. Each actor is a masked
crop from a content-addressed original image, independently translated and
scaled along its authored path. No automatic segmentation or generated
views of occluded surfaces are implied.
"""
import math
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageChops

from .edge_composite import VERSION, matte

FPS=24

def _number(value, lo, hi):
    if type(value) not in (float,int) or not math.isfinite(value) or not lo<=value<=hi:
        raise ValueError("Layer direction outside bounds")
    return float(value)

def _point(value, lo=0, hi=1):
    if not isinstance(value,list) or len(value)!=2:
        raise ValueError("Expected coordinate pair")
    return [_number(v,lo,hi) for v in value]

def validate(value):
    from .visual_asset import validate_asset
    from .image_motion import validate_motion
    required={"effect","source","detail_source","actors","wide","detail","cut_fraction","flow"}
    if not isinstance(value,dict) or not required<=set(value) or set(value)-required-{"environment","single_shot","state_tracks","articulated_rig","rig_timing","edge_blend","foreground","semantic_map"} or value["effect"]!="layered_scene":
        raise ValueError("Invalid layered scene direction")
    if not isinstance(value["source"],dict) or "motion" in value["source"]:
        raise ValueError("Layer source must be a non-animated original asset")
    source=validate_asset(value["source"])
    detail_source=value["detail_source"]
    if detail_source is not None:
        if not isinstance(detail_source,dict) or "motion" in detail_source:
            raise ValueError("Detail source must be a non-animated original asset")
        detail_source=validate_asset(detail_source)
    single=value.get("single_shot",False)
    if type(single) is not bool: raise ValueError("single_shot must be boolean")
    actors=value["actors"]
    if not isinstance(actors,list) or not 0<=len(actors)<=6:
        raise ValueError("Expected at most six independent actors")
    normalized=[]
    for actor in actors:
        if not isinstance(actor,dict) or not {"polygon","path"}<=set(actor) or set(actor)-{"polygon","path","grounding"}:
            raise ValueError("Invalid actor fields")
        poly=actor["polygon"]
        if not isinstance(poly,list) or not 3<=len(poly)<=20:
            raise ValueError("Expected 3–20 actor polygon vertices")
        poly=[_point(v) for v in poly]
        area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1])))/2
        if not .00015<=area<=.14:
            raise ValueError("Actor polygon outside bounds")
        path=actor["path"]
        if not isinstance(path,list) or not 2<=len(path)<=8:
            raise ValueError("Expected 2–8 actor keyframes")
        out=[]
        for key in path:
            if not isinstance(key,dict) or set(key)!={"at","center","scale"}:
                raise ValueError("Invalid actor keyframe")
            out.append({"at":_number(key["at"],0,1),"center":_point(key["center"],-.25,1.25),"scale":_number(key["scale"],.25,2.5)})
        if out[0]["at"]!=0 or out[-1]["at"]!=1 or any(a["at"]>=b["at"] for a,b in zip(out,out[1:])):
            raise ValueError("Actor keyframes must span 0–1 in increasing order")
        if all(k["center"]==out[0]["center"] and k["scale"]==out[0]["scale"] for k in out):
            raise ValueError("Actor must have independent motion")
        entry={"polygon":poly,"path":out}
        if "grounding" in actor:
            g=actor["grounding"]
            if not isinstance(g,dict) or set(g)!={"shadow","reflection"}:
                raise ValueError("Invalid actor grounding")
            entry["grounding"]={k:_number(v,0,1) for k,v in g.items()}
        normalized.append(entry)
    cameras={}
    for name in ("wide","detail"):
        shot=value[name]
        if not isinstance(shot,dict) or not {"focus","zoom"}<=set(shot) or set(shot)-{"focus","zoom","end_focus","end_zoom"}:
            raise ValueError("Expected shot focus and zoom")
        cameras[name]={"focus":_point(shot["focus"]),"zoom":_number(shot["zoom"],1,2.8)}
        if "end_focus" in shot: cameras[name]["end_focus"]=_point(shot["end_focus"])
        if "end_zoom" in shot: cameras[name]["end_zoom"]=_number(shot["end_zoom"],1,2.8)
    flow=value["flow"]
    if flow is not None:
        if not isinstance(flow,dict) or flow.get("effect")!="directional_flow":
            raise ValueError("Layered scene flow must be directional_flow")
        flow=validate_motion(flow)
    edge_blend=value.get("edge_blend",VERSION)
    if edge_blend not in (VERSION,"legacy"): raise ValueError("Unknown edge blend mode")
    result={"edge_blend":edge_blend,"effect":"layered_scene","source":source,"detail_source":detail_source,"actors":normalized,**cameras,
            "cut_fraction":_number(value["cut_fraction"],.25,.75),"flow":flow}
    if "environment" in value:
        from .environment_motion import validate_effect
        env=value["environment"]
        if not isinstance(env,dict) or set(env)!={"wide","detail"}:
            raise ValueError("Environment requires wide and detail regions")
        for regions in env.values():
            if not isinstance(regions,list) or len(regions)>3:
                raise ValueError("Maximum three environmental regions per shot")
        if flow and env["detail"]:
            raise ValueError("Choose one detail flow treatment")
        result["environment"]={name:[validate_effect(e) for e in env[name]] for name in ("wide","detail")}
    if "foreground" in value:
        from .foreground_occlusion import validate as validate_foreground
        result["foreground"]=validate_foreground(value["foreground"])
        if single and result["foreground"]["detail"]:
            raise ValueError("Single shot cannot have detail foreground")
    if "state_tracks" in value:
        from .state_motion import validate_track
        tracks=value["state_tracks"]
        if not single or not isinstance(tracks,list) or not 1<=len(tracks)<=4:
            raise ValueError("State tracks require a single shot and 1–4 transitions")
        result["state_tracks"]=[validate_track(track) for track in tracks]
    if "articulated_rig" in value:
        from .articulated_motion import validate_rig
        if not single: raise ValueError("Articulated rigs require a continuous single shot")
        result["articulated_rig"]=validate_rig(value["articulated_rig"])
        timing=value.get("rig_timing","smooth_c2")
        if timing not in ("smooth_c2","legacy"): raise ValueError("Unknown rig timing")
        result["rig_timing"]=timing
    elif "rig_timing" in value:
        raise ValueError("Rig timing requires an articulated rig")
    if single:
        if detail_source is not None or flow or result.get("environment",{}).get("detail"):
            raise ValueError("Single shot cannot have a second plate or detail effects")
        result["single_shot"]=True
    if "semantic_map" in value:
        from .semantic_regions import validate as validate_semantic, layers as semantic_layers
        report=validate_semantic(value["semantic_map"],source["sha256"])
        env,fg=semantic_layers(report)
        if not single or result.get("environment")!=env or result.get("foreground",{"wide":[],"detail":[]})!=fg:
            raise ValueError("Semantic map and rendered layers must agree")
        result["semantic_map"]=report
    if not actors and not any(result.get("environment",{}).values()) and flow is None and not result.get("state_tracks") and not result.get("articulated_rig"):
        raise ValueError("A layered shot requires actual actor or environmental motion")
    return result

def pose(path, fraction):
    for a,b in zip(path,path[1:]):
        if fraction<=b["at"]:
            p=max(0,min(1,(fraction-a["at"])/(b["at"]-a["at"])))
            return ([x+(y-x)*p for x,y in zip(a["center"],b["center"])],a["scale"]+(b["scale"]-a["scale"])*p)
    return path[-1]["center"],path[-1]["scale"]

def sprites(source, actors, base_size, edge_blend=VERSION):
    w,h=source.size
    bw,bh=base_size
    result=[]
    for a in actors:
        mask=Image.new("L",source.size)
        ImageDraw.Draw(mask).polygon([(round(x*w),round(y*h)) for x,y in a["polygon"]],fill=255)
        if edge_blend=="legacy":
            bounds=mask.getbbox()
            if not bounds: raise ValueError("Empty actor mask")
            mask=mask.crop(bounds)
            mask=ImageChops.multiply(mask,mask.filter(ImageFilter.GaussianBlur(.55)))
        else:
            mask,bounds=matte(mask,kind="silhouette")
        layer=source.crop(bounds).convert("RGBA")
        layer.putalpha(mask)
        # Normalize scale against the clean plate, not the source dimensions.
        layer=layer.resize((max(1,round(layer.width*bw/w)),max(1,round(layer.height*bh/h))),Image.Resampling.LANCZOS)
        result.append((layer,a["path"],a.get("grounding")))
    return result

def composite(base, layers, fraction):
    out=base.convert("RGBA")
    w,h=base.size
    # Actor ordering is explicit, back to front; each independently transformed.
    for layer,path,grounding in layers:
        center,scale=pose(path,fraction)
        rw,rh=max(1,round(layer.width*scale)),max(1,round(layer.height*scale))
        actor=layer.resize((rw,rh),Image.Resampling.BICUBIC)
        x,y=round(center[0]*w-rw/2),round(center[1]*h-rh/2)
        if x+rw>0 and y+rh>0 and x<w and y<h:
            if grounding:
                # Tiny soft contact shadow and reflected warm headlight on
                # the ground below a moving actor, scaled with perspective.
                pad=max(2,round(rh*.3));gw=rw+2*pad;gh=max(4,round(rh*.55))
                ground=Image.new("RGBA",(gw,gh));d=ImageDraw.Draw(ground)
                d.ellipse((pad,1,gw-pad,max(2,round(gh*.32))),fill=(8,10,12,round(150*grounding["shadow"])))
                if grounding["reflection"]:
                    d.ellipse((pad,round(gh*.17),pad+max(2,round(rw*.32)),gh-1),
                              fill=(255,183,91,round(85*grounding["reflection"])))
                ground=ground.filter(ImageFilter.GaussianBlur(max(1,rh*.075)))
                out.alpha_composite(ground,(x-pad,y+rh-round(gh*.17)))
            out.alpha_composite(actor,(x,y))
    return out.convert("RGB")

def render(base_path,target,size,seconds,motion):
    from .visual_asset import read_image
    from .image_motion import _crop, FlowLayer
    m=validate(motion)
    if not 1.5<=seconds<=12:
        raise ValueError("Layered scene requires 1.5–12 seconds")
    with Image.open(base_path) as im: base=im.convert("RGB")
    base.thumbnail((1920,1920),Image.Resampling.LANCZOS)
    source=read_image(m["source"])
    layers=sprites(source,m["actors"],base.size,m["edge_blend"])
    from .articulated_motion import ArticulatedRig
    rig=ArticulatedRig(source,base.size,m["articulated_rig"],m["rig_timing"],m["edge_blend"]) if m.get("articulated_rig") else None
    detail=read_image(m["detail_source"]) if m["detail_source"] else base
    detail.thumbnail((1920,1920),Image.Resampling.LANCZOS)
    from .foreground_occlusion import Foreground
    contours=m.get("foreground",{"wide":[],"detail":[]})
    foreground={name:Foreground(plate,contours[name]) for name,plate in (("wide",base),("detail",detail)) if contours[name]}
    exclusions={name:part.exclusion() for name,part in foreground.items()}
    flow=FlowLayer(detail,m["flow"],m["edge_blend"],exclusions.get("detail")) if m["flow"] else None
    from .environment_motion import EnvironmentLayer
    env=m.get("environment",{"wide":[],"detail":[]})
    effects={name:[EnvironmentLayer(plate,e,m["edge_blend"],exclusions.get(name)) for e in env[name]]
             for name,plate in (("wide",base),("detail",detail))}
    from .state_motion import StateLayer
    # Read and verify every target before starting the encoder. Track order
    # is authored, back to front, and actors remain in front of state layers.
    sources={}
    states=[]
    for track in m.get("state_tracks",[]):
        ref=track["source"]
        if ref["sha256"] not in sources: sources[ref["sha256"]]=read_image(ref)
        states.append(StateLayer(base,sources[ref["sha256"]],track,m["edge_blend"],exclusions.get("wide")))
    outw,outh=size
    scale=min(1,1920/max(size))
    native=(max(2,round(outw*scale/2)*2),max(2,round(outh*scale/2)*2))
    # Render new rigs at the actual export cadence rather than repeating
    # frames during 24-to-30 conversion. Preserve the legacy mode for comparison.
    native_fps=30 if rig and m["rig_timing"]=="smooth_c2" else FPS
    frames=math.ceil(seconds*native_fps)
    cut=frames if m.get("single_shot") else round(frames*m["cut_fraction"])
    target=Path(target)
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{native[0]}x{native[1]}",
         "-r",str(native_fps),"-i","pipe:0","-vf","fps=30,format=yuv420p","-an","-c:v","libx264",
         "-threads","2","-preset","veryfast","-crf","18",str(target)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        try:
            for i in range(frames):
                t=i/native_fps
                if i<cut:
                    plate=base.copy()
                    for effect in effects["wide"]: effect.apply(plate,t)
                    fraction=min(1,i/max(1,cut-1))
                    for state in states: state.apply(plate,fraction,t)
                    if rig: rig.apply(plate,fraction)
                    plate=composite(plate,layers,fraction)
                else:
                    plate=detail.copy()
                    if flow: flow.apply(plate,t)
                    for effect in effects["detail"]: effect.apply(plate,t)
                    if m["detail_source"] is None:
                        plate=composite(plate,layers,1)
                name="wide" if i<cut else "detail"
                # Restore foreground after moving layers but before camera.
                # Audit three actual composed frames per shot, not just the mask.
                if name in foreground:
                    start,end=(0,cut) if i<cut else (cut,frames)
                    sample=i if i in (start,(start+end-1)//2,end-1) else None
                    foreground[name].apply(plate,sample_frame=sample)
                shot=m[name]
                f=i/max(1,cut-1) if i<cut else (i-cut)/max(1,frames-cut-1)
                # Authored camera shifts use smooth endpoints; retain legacy
                # small push when no endpoint was supplied.
                ease=f*f*(3-2*f)
                focus=[a+(b-a)*ease for a,b in zip(shot["focus"],shot.get("end_focus",shot["focus"]))]
                zoom=(shot["zoom"]+(shot["end_zoom"]-shot["zoom"])*ease if "end_zoom" in shot
                      else shot["zoom"]*(1+.035*f))
                frame=_crop(plate,outw/outh,focus,zoom,native)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            err=proc.stderr.read()
            if proc.wait(timeout=60): raise RuntimeError("Layered scene encoder failed: "+err.decode(errors="replace")[-500:])
        except BaseException:
            proc.kill();proc.wait();target.unlink(missing_ok=True);raise
    from .semantic_regions import receipt as semantic_receipt
    return {**({"semantic_region_analysis":semantic_receipt(m["semantic_map"])} if "semantic_map" in m else {}),"effect":"layered_scene","method":"independent_masked_actor_tracks_and_matched_plate",
            "edge_blend":m["edge_blend"],"foreground_occlusion":{k:v.receipt() for k,v in foreground.items()},"foreground_texture_guard":bool(("wide" in foreground and (env["wide"] or any(t.get("texture") for t in m.get("state_tracks",[])))) or ("detail" in foreground and (env["detail"] or flow))),"actor_count":len(layers),"articulated_part_count":len(rig.parts) if rig else 0,
            "articulated_joints":[{"id":p["id"],"parent":p["parent"],"angles":p["angles"],"orientation":p.get("orientation","relative")} for p in rig.parts] if rig else [],
            "rig_timing":m.get("rig_timing"),"native_cadence_matches_export":native_fps==30,
            "state_track_count":len(states),
            "state_tracks":[{"source_sha256":t["source"]["sha256"],"start_seconds":round(t["start"]*(frames-1)/native_fps,3),
                             "end_seconds":round(t["end"]*(frames-1)/native_fps,3),"reveal":t["reveal"],
                             "texture":t.get("texture",{}).get("kind")} for t in m.get("state_tracks",[])],"actor_source_sha256":m["source"]["sha256"],"localized_flow":bool(flow) or any(e["kind"]=="advected_water" for es in env.values() for e in es) or any(t.get("texture",{}).get("kind")=="advected_water" for t in m.get("state_tracks",[])),
            "environment_effects":{k:[e["kind"] for e in v] for k,v in env.items()},
            "grounded_actor_count":sum(a.get("grounding") is not None for a in m["actors"]),
            "detail_source_sha256":m["detail_source"]["sha256"] if m["detail_source"] else None,
            "wide_source_dimensions":list(base.size),"detail_source_dimensions":list(detail.size),
            "cut_seconds":None if m.get("single_shot") else round(cut/native_fps,3),"single_shot":bool(m.get("single_shot")),"native_size":list(native),"native_fps":native_fps,"rendered_frames":frames,
            "physical_simulation":False,"subject_motion_verified":False,"requires_human_review":True}
