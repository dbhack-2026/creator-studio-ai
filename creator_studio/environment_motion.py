"""Bounded 2.5D environmental motion using original image texture.

Traveling texture is composited only inside an authored convex region.
It models visual advection and reflected highlights, not real fluid physics.
"""
import math
import random
from PIL import Image, ImageChops, ImageDraw, ImageFilter

def validate_effect(effect):
    from .image_motion import validate_motion
    if not isinstance(effect,dict) or set(effect)!={"kind","polygon","direction","speed","strength"}:
        raise ValueError("Invalid environment effect")
    if effect["kind"] not in ("advected_water","reflected_light"):
        raise ValueError("Unsupported environment motion")
    p=validate_motion({"effect":"directional_flow","polygon":effect["polygon"],"direction":effect["direction"],
                       "focus":[.5,.5],"zoom":1.5,"cut_fraction":.5})
    for name,lo,hi in (("speed",.15,2.),("strength",.05,1.)):
        v=effect[name]
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
            raise ValueError("Environment effect outside bounds")
    return {"kind":effect["kind"],"polygon":p["polygon"],"direction":p["direction"],
            "speed":float(effect["speed"]),"strength":float(effect["strength"])}

class EnvironmentLayer:
    def __init__(self,base,effect,edge_blend="inward_feather_v1",exclusion=None):
        self.effect=validate_effect(effect)
        w,h=base.size
        polygon=[(round(x*w),round(y*h)) for x,y in self.effect["polygon"]]
        mask=Image.new("L",base.size);ImageDraw.Draw(mask).polygon(polygon,fill=255)
        from .edge_composite import matte
        self.mask,self.bounds=matte(mask,kind="environment",legacy_radius=max(1,min(w,h)*.006),mode=edge_blend)
        self.crop=base.crop(self.bounds)
        rw,rh=self.crop.size
        self.scale=min(rw,rh)
        if self.scale<8: raise ValueError("Environment region too small")
        # The broad shape and lighting stay fixed; only the texture detail is
        # transported. Neutral pixels outside the mask prevent metal/soil
        # pixels from being dragged inside the moving material.
        self.low=self.crop.filter(ImageFilter.GaussianBlur(max(2,self.scale*.022)))
        detail=ImageChops.subtract(self.crop,self.low,scale=1,offset=128)
        neutral=Image.new("RGB",self.crop.size,(128,128,128))
        from .foreground_occlusion import motion_guard
        guard=motion_guard(exclusion,self.bounds,max(2,self.scale*.028))
        source_mask=ImageChops.multiply(self.mask,guard) if guard is not None else self.mask
        self.texture=Image.composite(detail,neutral,source_mask)
        self.broad_guard=motion_guard(exclusion,self.bounds,max(2,self.scale*.060))
        dx,dy=self.effect["direction"];norm=math.hypot(dx*w,dy*h)
        self.dx,self.dy=dx*w/norm,dy*h/norm
        rng=random.Random(411)
        # Independent tiny highlights with continuous trajectories. Individual
        # particles are faded in and out; no abrupt border wrap.
        self.particles=[(rng.random()*rw,rng.random()*rh,rng.uniform(.65,1.3),
                         rng.uniform(.8,2.2),rng.random()) for _ in range(38)]

    def apply(self,plate,t):
        rw,rh=self.crop.size
        strength=self.effect["strength"];speed=self.effect["speed"]
        travel=self.scale*.50
        phase=(t*speed*.85)%1
        def shifted(p):
            distance=(p-.5)*travel
            return self.texture.transform(self.texture.size,Image.Transform.AFFINE,
                (1,0,-self.dx*distance,0,1,-self.dy*distance),
                resample=Image.Resampling.BILINEAR,fillcolor=(128,128,128))
        # Two overlapping, smoothly crossfaded source patterns keep the
        # direction continuous while avoiding obvious texture resets.
        a=shifted(phase);b=shifted((phase+.5)%1)
        cross=.5-.5*math.cos(math.tau*phase)
        advected=Image.blend(b,a,cross)
        if self.effect["kind"]=="advected_water":
            # A traveling wave also changes the broad water surface; this
            # follows the same direction as the small advected detail.
            def displaced(x,y):
                along=(x*self.dx+y*self.dy)/self.scale
                crosspos=(-x*self.dy+y*self.dx)/self.scale
                edge=max(0,min(1,x/(rw*.15),(rw-x)/(rw*.15),y/(rh*.15),(rh-y)/(rh*.15)))
                phase2=math.tau*(along*1.8-t*speed*1.15+crosspos*.27)
                shift=math.sin(phase2)*self.scale*.075*edge
                lateral=math.sin(phase2*.75+crosspos*2.1)*self.scale*.038*edge
                return (max(0,min(rw,x+self.dx*shift-self.dy*lateral)),
                        max(0,min(rh,y+self.dy*shift+self.dx*lateral)))
            mesh=[]
            for j in range(7):
                for i in range(9):
                    l,r=round(i*rw/9),round((i+1)*rw/9)
                    u,b=round(j*rh/7),round((j+1)*rh/7)
                    mesh.append(((l,u,r,b),tuple(v for q in ((l,u),(l,b),(r,b),(r,u)) for v in displaced(*q))))
            low=self.low.transform(self.low.size,Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)
            if self.broad_guard is not None:
                low=Image.composite(low,self.low,self.broad_guard)
        else:
            low=self.low
        moved=ImageChops.add(low,advected,scale=1,offset=-128)
        if self.effect["kind"]=="advected_water":
            region=Image.blend(self.crop,moved,strength*.90)
            highlights=Image.new("RGBA",self.crop.size);draw=ImageDraw.Draw(highlights)
            for x,y,v,r,offset in self.particles:
                f=(t*speed*.42*v+offset)%1
                opacity=math.sin(math.pi*f)**2
                px=(x+self.dx*travel*2*f)%rw;py=(y+self.dy*travel*2*f)%rh
                radius=max(.7,r*self.scale/260)
                draw.arc((px-radius,py-radius,px+radius,py+radius),30,235,
                         fill=(205,250,244,round(120*opacity*strength)),width=max(1,round(radius/2)))
            region=Image.alpha_composite(region.convert("RGBA"),highlights).convert("RGB")
        else:
            # Lighting on an adjacent authored surface varies with the
            # transported fine texture, remaining weaker than the water.
            region=Image.blend(self.crop,moved,strength*.65)
        if self.broad_guard is not None:
            region=Image.composite(region,self.crop,self.broad_guard)
        plate.paste(region,self.bounds[:2],self.mask)
