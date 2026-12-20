"""Optional, bounded CPU-native 3D renderer for standalone abstract graphics."""
import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from .limits import cloud_mode
from .schematic_motion import MOTIONS


def studio_enabled():
    return not cloud_mode() and os.getenv("CREATOR_SCHEMATIC_3D") == "1"


def render_studio(path, labels, starts, motion, size, font, seconds, run, fit):
    """Return (actual method, reason); no partial frame or video is admitted."""
    if not studio_enabled():
        return None, "studio_disabled"
    blender = shutil.which("blender")
    if not blender:
        return None, "blender_unavailable"
    if motion not in MOTIONS or not 1 <= seconds <= 6:
        return None, "studio_duration_outside_budget"
    fps=8
    frames=math.ceil(seconds*fps)
    w,h=size
    unit=min(w,h)
    try:
        with tempfile.TemporaryDirectory(prefix="studio-schematic-",dir=Path(path).parent) as tmp:
            root=Path(tmp).resolve()
            job=root/"job.json"
            job.write_text(json.dumps(dict(motion=motion,starts=starts,fps=fps,frames=frames,output=str(root))))
            run([blender,"-b","--factory-startup","--disable-autoexec","-t","2",
                 "--python-exit-code","1","-P",str(Path(__file__).with_name("blender_schematic.py").resolve()),
                 "--",str(job)],timeout=180)
            # Make a high-resolution 2D composite with native 3D alpha and
            # separate typography, leaving the subtitle area empty.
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
                    if image.size != (420,420) or image.mode != "RGBA":
                        raise ValueError("Incomplete native render")
                    box=image.getchannel("A").getbbox()
                    if not box:
                        raise ValueError("Empty native render")
                    boxes.append(box)
            bounds=(min(b[0] for b in boxes),min(b[1] for b in boxes),
                    max(b[2] for b in boxes),max(b[3] for b in boxes))
            bw,bh=bounds[2]-bounds[0],bounds[3]-bounds[1]
            scale=min(w*.82/bw,h*.43/bh)
            pw,ph=max(1,round(bw*scale)),max(1,round(bh*scale))
            for i in range(frames):
                with Image.open(root/f"native-{i:04}.png") as image:
                    plate=image.crop(bounds).resize((pw,ph),Image.Resampling.LANCZOS)
                im=bg.copy()
                im.paste(plate,((w-pw)//2,int(h*.34-ph/2)),plate)
                active=max(k for k,t in enumerate(starts) if t<=i/fps)
                fit(ImageDraw.Draw(im),labels[active],(int(w*.08),int(h*.60),int(w*.84),int(h*.10)),
                    font,color=(236,244,248),max_size=int(unit*.075),center=True)
                im.save(root/f"frame-{i:04}.png",compress_level=1)
            target=root/"encoded.mp4"
            run(["ffmpeg","-y","-v","error","-framerate",str(fps),"-i",str(root/"frame-%04d.png"),
                 "-vf","fps=30,tpad=stop_mode=clone:stop_duration=0.1,format=yuv420p",
                 "-c:v","libx264","-preset","veryfast","-threads","1","-t",f"{seconds:.6f}",str(target)],timeout=60)
            target.replace(path)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        return None, "studio_render_failed"
    return "schematic_3d_"+motion, "studio_rendered"
