"""Timed, localized transitions between reviewed matched original image states.

The state content comes from real authored pixels, not a synthetic fill shape.
Directional reveals and optional texture animation are illustrative, not physical
simulation or automatic image registration.
"""
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat


def validate_track(track):
    from .visual_asset import validate_asset
    from .layered_motion import _number, _point
    required={"source","polygon","start","end","reveal"}
    if not isinstance(track,dict) or not required<=set(track) or set(track)-required-{"texture"}:
        raise ValueError("Invalid action state track")
    if not isinstance(track["source"],dict) or "motion" in track["source"]:
        raise ValueError("State source must be a non-animated original image")
    source=validate_asset(track["source"])
    poly=track["polygon"]
    if not isinstance(poly,list) or not 3<=len(poly)<=12:
        raise ValueError("Expected 3–12 state polygon vertices")
    p=[_point(q) for q in poly]
    turns=[(b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]) for a,b,c in zip(p,p[1:]+p[:1],p[2:]+p[:2])]
    area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1])))/2
    if not .0003<=area<=.30 or not (all(v>1e-6 for v in turns) or all(v< -1e-6 for v in turns)):
        raise ValueError("State polygon must be a bounded convex region")
    start,end=(_number(track[k],0,1) for k in ("start","end"))
    if end-start<.04-1e-9: raise ValueError("State transition must span at least 4% of the shot")
    if track["reveal"] not in ("up","down","left","right","fade"):
        raise ValueError("Unsupported state reveal")
    out={"source":source,"polygon":p,"start":start,"end":end,"reveal":track["reveal"]}
    if "texture" in track:
        from .environment_motion import validate_effect
        tex=track["texture"]
        if not isinstance(tex,dict) or set(tex)!={"kind","direction","speed","strength"}:
            raise ValueError("Invalid state texture")
        effect=validate_effect({**tex,"polygon":p})
        out["texture"]={k:v for k,v in effect.items() if k!="polygon"}
    return out


class StateLayer:
    def __init__(self, base, target, track):
        from .environment_motion import EnvironmentLayer
        self.track=validate_track(track)
        # Matched images may differ in resolution, not in aspect ratio.
        if abs((target.width/target.height)/(base.width/base.height)-1)>.005:
            raise ValueError("State plate aspect ratio must match the primary plate")
        self.target=target.resize(base.size,Image.Resampling.LANCZOS)
        w,h=base.size
        hard=Image.new("L",base.size)
        ImageDraw.Draw(hard).polygon([(round(x*w),round(y*h)) for x,y in self.track["polygon"]],fill=255)
        self.bounds=hard.getbbox()
        if not self.bounds: raise ValueError("Empty state region")
        self.mask=ImageChops.multiply(hard,hard.filter(ImageFilter.GaussianBlur(max(1,min(w,h)*.0025)))).crop(self.bounds)
        self.region=self.target.crop(self.bounds)
        if min(self.region.size)<8: raise ValueError("State region too small")
        change=ImageChops.difference(base.crop(self.bounds),self.region)
        self.mean_pixel_difference=sum(ImageStat.Stat(change,self.mask).mean)/3
        if self.mean_pixel_difference<1:
            raise ValueError("State target has no meaningful local pixel difference")
        self.effect=EnvironmentLayer(self.target,{**self.track["texture"],"polygon":self.track["polygon"]}) if "texture" in self.track else None

    def progress(self,fraction):
        return max(0,min(1,(fraction-self.track["start"])/(self.track["end"]-self.track["start"])))

    def apply(self,plate,fraction,t):
        p=self.progress(fraction)
        if p<=0: return
        if self.effect:
            # Animate only the target material; its mask is then constrained
            # to the revealed region. The unrevealed base is untouched.
            target=self.target.copy()
            self.effect.apply(target,t)
            region=target.crop(self.bounds)
        else: region=self.region
        mask=self.mask
        if p<1:
            mode=self.track["reveal"]
            if mode=="fade":
                mask=mask.point(lambda v:round(v*p))
            else:
                w,h=mask.size
                vertical=mode in ("up","down")
                n=h if vertical else w
                feather=max(1,round(n*.035))
                edge=p*(n+2*feather)-feather
                ramp=Image.new("L",(n,1))
                ramp.putdata([round(255*max(0,min(1,(edge-i+feather)/(2*feather)))) for i in range(n)])
                if mode in ("up","left"): ramp=ramp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if vertical: ramp=ramp.transpose(Image.Transpose.ROTATE_270)
                ramp=ramp.resize((w,h),Image.Resampling.NEAREST)
                mask=ImageChops.multiply(mask,ramp)
        plate.paste(region,self.bounds[:2],mask)
