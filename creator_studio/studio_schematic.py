"""Optional, bounded CPU-native 3D renderer for standalone abstract graphics."""
import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from .schematic_motion import MOTIONS

STUDIO_MODELS = {"gear_pair": "rotation", "spoked_wheel": "rotation",
                 "turbine_rotor": "rotation", "transport_channel": "stage_progression",
                 "layer_stack": "separation", "network_relay": "stage_progression",
                 "seed_germination": "stage_progression",
                 "component_assembly": "stage_progression",
                 "door_open": "hinge_open", "door_close": "hinge_close",
                 "lid_open": "hinge_open", "lid_close": "hinge_close",
                 "lid_tray": "stage_progression", "gate_cart": "stage_progression"}
STUDIO_CAMERAS = ("fixed", "arc", "story_reveal")
STUDIO_LOOKS = ("classic", "cinematic")
STUDIO_ANNOTATIONS = ("beat", "captions_only")


def native_profile(seconds, directed):
    """Bounded native samples; explicit direction gets up to 12 unique fps."""
    fps=min(12, int(48/seconds)) if directed else 8
    return fps, min(48, math.ceil(seconds*fps)), 480 if directed else 420


def cinematic_backdrop(size):
    """A cohesive quiet studio backdrop, independent of topic or label."""
    w,h=size
    # Small linear gradient plate, resampled to the output to avoid banded
    # heavy pixel loops at portrait Full HD. No text or fake scene imagery.
    base=Image.new("RGB",(128,128))
    pix=base.load()
    for y in range(128):
        for x in range(128):
            u,v=x/127,y/127
            glow=max(0,1-math.hypot((u-.48)/.69,(v-.33)/.66))
            lift=glow**1.4
            pix[x,y]=(int(5+17*lift),int(10+28*lift),int(18+38*lift))
    return base.resize((w,h),Image.Resampling.BICUBIC)


def review_studio_look(shots):
    """Metadata audit only; matching presets do not prove visual continuity."""
    directed=[s for s in shots if s.get("schematic_render_requested")=="studio_3d"]
    actual=[s.get("schematic_look_actual") for s in directed]
    requested=[s.get("schematic_look_requested") for s in directed]
    missing=sum(s.get("schematic_render_actual")!="studio_3d" or a not in STUDIO_LOOKS or a!=r
                for s,a,r in zip(directed,actual,requested))
    applied=sorted({a for a in actual if a in STUDIO_LOOKS})
    if not directed:
        status="not_applicable"
    elif missing:
        status="review_required"
    elif len(applied)>1:
        status="mixed_presets"
    else:
        status="matching_presets"
    return {"status":status,"native_requested_shots":len(directed),
            "other_shots":len(shots)-len(directed),"missing_or_mismatched":missing,
            "actual_presets":applied,"visual_continuity_verified":False}


def studio_enabled(profile=None):
    from .direction_profile import feature
    return feature(profile, "CREATOR_SCHEMATIC_3D")


def render_studio(path, labels, starts, motion, size, font, seconds, run, fit, *, model=None, camera="fixed", look="classic", annotation="beat", evidence=None, profile=None):
    """Return (actual method, reason); no partial frame or video is admitted."""
    if not studio_enabled(profile):
        return None, "studio_disabled"
    blender = shutil.which("blender")
    if not blender:
        return None, "blender_unavailable"
    if motion not in MOTIONS or not 1 <= seconds <= 6:
        return None, "studio_duration_outside_budget"
    if (model is not None and STUDIO_MODELS.get(model) != motion) or camera not in STUDIO_CAMERAS or look not in STUDIO_LOOKS or annotation not in STUDIO_ANNOTATIONS:
        raise ValueError("Incompatible studio direction")
    if camera == "story_reveal":
        from .cinematic_direction import reveal_pose
        if motion != "stage_progression":
            raise ValueError("Story reveal requires stage progression")
        reveal_pose(starts, seconds, 0.)
    if model in ("seed_germination", "component_assembly", "lid_tray", "gate_cart") and len(starts) != 3:
        raise ValueError("Selected model requires three stages")
    fps, frames, native_size=native_profile(seconds, model is not None or camera != "fixed" or look != "classic")
    w,h=size
    unit=min(w,h)
    try:
        with tempfile.TemporaryDirectory(prefix="studio-schematic-",dir=Path(path).parent) as tmp:
            root=Path(tmp).resolve()
            job=root/"job.json"
            job.write_text(json.dumps(dict(motion=motion,starts=starts,fps=fps,frames=frames,native_size=native_size,model=model,camera=camera,look=look,duration=seconds,output=str(root))))
            run([blender,"-b","--factory-startup","--disable-autoexec","-t","2",
                 "--python-exit-code","1","-P",str(Path(__file__).with_name("blender_schematic.py").resolve()),
                 "--",str(job)],timeout=180)
            # Make a high-resolution 2D composite with native 3D alpha and
            # separate typography, leaving the subtitle area empty.
            if look=="cinematic":
                bg=cinematic_backdrop(size)
            else:
                bg=Image.new("RGB",size)
                draw=ImageDraw.Draw(bg)
                for y in range(h):
                    f=max(0,1-abs(y/h-.36)*1.5)
                    draw.line((0,y,w,y),fill=(int(9+14*f),int(15+23*f),int(25+33*f)))
            # Fit the union of every frame's silhouette, not per-frame
            # bounds: this preserves motion scale and prevents camera jitter.
            boxes=[]
            for i in range(frames):
                with Image.open(root/f"native-{i:04}.png") as image:
                    if image.size != (native_size,native_size) or image.mode != "RGBA":
                        raise ValueError("Incomplete native render")
                    box=image.getchannel("A").getbbox()
                    if not box:
                        raise ValueError("Empty native render")
                    if camera == "story_reveal" and (min(box[:2]) < 2 or max(box[2:]) > native_size-2):
                        raise ValueError("Directed subject reached native frame edge")
                    boxes.append(box)
            bounds=(min(b[0] for b in boxes),min(b[1] for b in boxes),
                    max(b[2] for b in boxes),max(b[3] for b in boxes))
            bw,bh=bounds[2]-bounds[0],bounds[3]-bounds[1]
            cinematic=look=="cinematic"
            captions_only=annotation=="captions_only"
            # With no duplicate beat text, the animation can occupy more
            # of the caption-safe stage. The export still burns narration captions.
            scale=min(w*(.92 if captions_only else .90 if cinematic else .82)/bw,
                      h*(.60 if captions_only else .53 if cinematic else .43)/bh)
            pw,ph=max(1,round(bw*scale)),max(1,round(bh*scale))
            top=int(h*(.38 if captions_only else .37 if cinematic else .34)-ph/2)
            left=(w-pw)//2
            # A subtle composited grounding shadow gives the model a studio
            # surface without presenting it as real footage. It is constant
            # over the clip and does not alter the object's motion.
            if cinematic:
                shadow=Image.new("L",size)
                sd=ImageDraw.Draw(shadow)
                floor=top+ph
                half=int(pw*.42)
                sd.ellipse((w//2-half,floor-int(unit*.026),w//2+half,floor+int(unit*.027)),fill=155)
                shadow=shadow.filter(ImageFilter.GaussianBlur(max(2,unit*.018)))
                bg.paste((0,0,0),(0,0,w,h),shadow)
            for i in range(frames):
                with Image.open(root/f"native-{i:04}.png") as image:
                    plate=image.crop(bounds).resize((pw,ph),Image.Resampling.LANCZOS)
                im=bg.copy()
                im.paste(plate,(left,top),plate)
                active=max(k for k,t in enumerate(starts) if t<=i/fps)
                draw=ImageDraw.Draw(im)
                if captions_only:
                    pass
                elif cinematic:
                    # A compact beat annotation beneath the object. Keeps
                    # spoken captions separate and avoids a title-card look.
                    fit(draw,labels[active],(int(w*.07),int(h*.665),int(w*.86),int(h*.075)),
                        font,color=(217,232,239),max_size=int(unit*.057),center=True)
                else:
                    fit(draw,labels[active],(int(w*.08),int(h*.60),int(w*.84),int(h*.10)),
                        font,color=(236,244,248),max_size=int(unit*.075),center=True)
                im.save(root/f"frame-{i:04}.png",compress_level=1)
            target=root/"encoded.mp4"
            run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(root/"frame-%04d.png"),
                 "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p",
                 "-c:v","libx264","-preset","veryfast","-threads","1","-t",f"{seconds:.6f}",str(target)],timeout=60)
            target.replace(path)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        return None, "studio_render_failed"
    if evidence is not None:
        evidence.update(schematic_model_actual=model or "generic", schematic_camera_actual=camera,
                        schematic_native_fps=fps, schematic_native_frames=frames,
                        schematic_native_size=native_size, schematic_look_actual=look,
                        schematic_sample_limit=24 if look=="cinematic" else 16,
                        schematic_annotation_actual=annotation)
        if camera == "story_reveal":
            evidence["schematic_direction_actual"]="narration_beats_v1"
        if model == "component_assembly":
            evidence["schematic_choreography_actual"]="coordinated_assembly_v1"
        if model in ("lid_tray", "gate_cart"):
            evidence["schematic_choreography_actual"]="independent_actor_pose_tracks_v1"
    return "schematic_3d_"+motion, "studio_rendered"
