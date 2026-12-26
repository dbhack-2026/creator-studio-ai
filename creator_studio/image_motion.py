"""CPU-local authored image-region flow effects and motivated reframing.

The input region is an operator-directed polygon in normalized source-image
coordinates. Only this region is animated; the surroundings remain unchanged
before camera reframing. It is an illustrative 2.5D effect, not fluid physics.
"""
import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter
from .edge_composite import VERSION

FPS = 24


def _number(v, low, high):
    if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high:
        raise ValueError("Image motion number outside bounds")
    return float(v)


def _point(p, low=0, high=1):
    if not isinstance(p,list) or len(p)!=2:
        raise ValueError("Expected normalized point")
    return [_number(v,low,high) for v in p]


def validate_motion(value):
    if isinstance(value,dict) and value.get("effect")=="layered_scene":
        from .layered_motion import validate
        return validate(value)
    required={"effect","polygon","direction","focus","zoom","cut_fraction"}
    if not isinstance(value,dict) or not required<=set(value) or set(value)-required-{"edge_blend"}:
        raise ValueError("Invalid image motion fields")
    if value["effect"]!="directional_flow":
        raise ValueError("Unsupported image motion effect")
    polygon=value["polygon"]
    if not isinstance(polygon,list) or not 3<=len(polygon)<=12:
        raise ValueError("Expected 3–12 polygon points")
    polygon=[_point(p) for p in polygon]
    # Reject degenerate or self-intersecting polygons via strict convexity.
    turns=[]
    for a,b,c in zip(polygon,polygon[1:]+polygon[:1],polygon[2:]+polygon[:2]):
        turns.append((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))
    area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(polygon,polygon[1:]+polygon[:1])))/2
    if not (all(t>1e-5 for t in turns) or all(t< -1e-5 for t in turns)) or not .005<=area<=.30:
        raise ValueError("Flow polygon must be a bounded convex area")
    direction=_point(value["direction"],-1,1)
    if math.hypot(*direction)<.1:
        raise ValueError("Flow direction must be nonzero")
    edge_blend=value.get("edge_blend",VERSION)
    if edge_blend not in (VERSION,"legacy"): raise ValueError("Unknown edge blend mode")
    return {"effect":"directional_flow","edge_blend":edge_blend,"polygon":polygon,"direction":direction,
            "focus":_point(value["focus"]), "zoom":_number(value["zoom"],1.2,2.4),
            "cut_fraction":_number(value["cut_fraction"],.25,.65)}


def _crop(im,ratio,focus,zoom,target):
    w,h=im.size
    cw=min(w,h*ratio)/zoom
    ch=cw/ratio
    x=max(0,min(w-cw,focus[0]*w-cw/2))
    y=max(0,min(h-ch,focus[1]*h-ch/2))
    return im.transform(target,Image.Transform.EXTENT,(x,y,x+cw,y+ch),Image.Resampling.BICUBIC)


class FlowLayer:
    """Prepared texture effect for a single reviewed polygon."""
    def __init__(self,base,m,edge_blend="inward_feather_v1",exclusion=None):
        w,h=base.size
        polygon=[(round(x*w),round(y*h)) for x,y in m["polygon"]]
        hard=Image.new("L",base.size)
        ImageDraw.Draw(hard).polygon(polygon,fill=255)
        from .edge_composite import matte
        local_mask,bounds=matte(hard,kind="environment",legacy_radius=max(1,min(w,h)*.003),mode=edge_blend)
        x0,y0,x1,y1=bounds
        rw,rh=x1-x0,y1-y0
        crop=base.crop(bounds)
        from .foreground_occlusion import motion_guard
        guard=motion_guard(exclusion,bounds,max(2,min(rw,rh)*.06))
        if guard is not None:
            from PIL import ImageChops
            local_mask=ImageChops.multiply(local_mask,guard)
        dx,dy=m["direction"]
        dx,dy=dx*w,dy*h
        norm=math.hypot(dx,dy)
        dx,dy=dx/norm,dy/norm
        # Moving fine highlights follow the flow direction through the authored
        # region. The region's existing texture also shimmers; no bars/labels.
        rng=random.Random(741)
        n=max(20,min(110,round(rw*rh/350)))
        points=[(rng.random()*rw,rng.random()*rh,rng.uniform(.3,1.0),
                 rng.uniform(.6,1.5),rng.uniform(0,math.tau)) for _ in range(n)]
        speed=max(8,min(rw,rh)*.65)
        self.params=(w,h,x0,y0,rw,rh,crop,local_mask,dx,dy,points,speed)

    def apply(self,plate,t):
        w,h,x0,y0,rw,rh,crop,local_mask,dx,dy,points,speed=self.params
        # A gentle refractive shift in the moving interior only.
        # Travelling, smoothly varying refraction field. Unlike a
        # single affine wiggle, different interior points move in
        # different phases, while bounded edges are left stable.
        amplitude=max(1,min(rw,rh)*.085)
        def warped(x,y):
            along=(x*dx+y*dy)/max(1,min(rw,rh))
            cross=(-x*dy+y*dx)/max(1,min(rw,rh))
            phase=math.tau*(along*1.25-t*.9)
            edge=min(1.,x/max(1,rw*.13),(rw-x)/max(1,rw*.13),
                     y/max(1,rh*.13),(rh-y)/max(1,rh*.13))
            a=math.sin(phase+cross*.8)*amplitude*edge
            b=math.sin(phase*.8+cross*2.4)*amplitude*.45*edge
            return (max(0,min(rw,x+dx*a-dy*b)),max(0,min(rh,y+dy*a+dx*b)))
        mesh=[]
        for cy in range(5):
            for cx in range(7):
                l,r=round(cx*rw/7),round((cx+1)*rw/7)
                u,b=round(cy*rh/5),round((cy+1)*rh/5)
                quad=[warped(x,y) for x,y in ((l,u),(l,b),(r,b),(r,u))]
                mesh.append(((l,u,r,b),tuple(v for point in quad for v in point)))
        moved=crop.transform(crop.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)
        region=Image.blend(crop,moved,.80)
        trail=Image.new("RGBA",crop.size)
        draw=ImageDraw.Draw(trail)
        for px,py,alpha,scale,phase in points:
            x=(px+dx*speed*t*scale)%rw
            y=(py+dy*speed*t*scale)%rh
            glow=max(0.,.55+.45*math.sin(t*2.5+phase))
            length=max(1,min(rw,rh)*.028*scale)
            draw.line((x-dx*length,y-dy*length,x+dx*length,y+dy*length),
                      fill=(205,249,246,round(190*alpha*glow)),width=max(1,round(min(rw,rh)*.007*scale)))
        region=Image.alpha_composite(region.convert("RGBA"),trail).convert("RGB")
        plate.paste(region,(x0,y0),local_mask)

def render(source, target, size, seconds, motion):
    m=validate_motion(motion)
    if m["effect"]=="layered_scene":
        from .layered_motion import render as render_layered
        return render_layered(source,target,size,seconds,m)
    if not 1.5<=seconds<=20:
        raise ValueError("Directed image motion requires 1.5–20 seconds")
    with Image.open(source) as im:
        base=im.convert("RGB")
    # Bound CPU render dimensions; the existing job encoder delivers requested
    # output resolution. Keep source texture and mask in identical coordinates.
    base.thumbnail((1280,1280),Image.Resampling.LANCZOS)
    flow=FlowLayer(base,m,m["edge_blend"])
    outw,outh=size
    native_scale=min(1,1280/max(size))
    target_size=(max(2,round(outw*native_scale/2)*2),max(2,round(outh*native_scale/2)*2))
    ratio=outw/outh
    frames=math.ceil(seconds*FPS)
    cut=round(frames*m["cut_fraction"])
    target=Path(target)
    # Stream RGB frames, no permanent image sequences or paid model calls.
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{target_size[0]}x{target_size[1]}",
         "-r",str(FPS),"-i","pipe:0","-vf","fps=30,format=yuv420p","-an",
         "-c:v","libx264","-preset","veryfast","-threads","2","-crf","19",str(target)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        try:
            for i in range(frames):
                t=i/FPS
                plate=base.copy()
                flow.apply(plate,t)
                # A motivated cut from context to detail (not zooming the
                # same composition for the entire narration).
                if i<cut:
                    focus=(.5,.5); zoom=1+.035*i/max(1,cut-1)
                else:
                    focus=m["focus"]; zoom=m["zoom"]*(1+.035*(i-cut)/max(1,frames-cut-1))
                frame=_crop(plate,ratio,focus,zoom,target_size)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close()
            error=proc.stderr.read()
            if proc.wait(timeout=60):
                raise RuntimeError("Image motion encoder failed: "+error.decode(errors="replace")[-500:])
        except BaseException:
            proc.kill()
            proc.wait()
            target.unlink(missing_ok=True)
            raise
    return {"effect":m["effect"],"region":m["polygon"],"direction":m["direction"],
            "cut_seconds":round(cut/FPS,3),"native_size":list(target_size),"native_fps":FPS,
            "rendered_frames":frames,"method":"masked_texture_and_directed_particles","edge_blend":m["edge_blend"],
            "physical_simulation":False,"subject_motion_verified":False,"requires_human_review":True}
