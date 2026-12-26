"""Explicit authored foreground occlusion for layered motion.

Restores original static foreground pixels over the moving layers, before
camera reframing. This is a bounded 2-D depth order, not segmentation or
automatic depth estimation. Thin opaque objects use anti-aliased contours.
"""
import re
from PIL import Image, ImageChops, ImageDraw, ImageFilter

METHOD = "static_plate_occlusion_v1"


def _turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _intersects(a,b,c,d):
    def sign(v):
        return 1 if v>1e-10 else -1 if v< -1e-10 else 0
    def on(p,q,r):
        return min(p[0],q[0])-1e-10<=r[0]<=max(p[0],q[0])+1e-10 and min(p[1],q[1])-1e-10<=r[1]<=max(p[1],q[1])+1e-10
    x,y,z,w=map(sign,(_turn(a,b,c),_turn(a,b,d),_turn(c,d,a),_turn(c,d,b)))
    return (x*y<0 and z*w<0 or x==0 and on(a,b,c) or y==0 and on(a,b,d)
            or z==0 and on(c,d,a) or w==0 and on(c,d,b))


def validate_regions(regions):
    from .layered_motion import _point
    if not isinstance(regions,list) or len(regions)>8:
        raise ValueError("Expected at most eight foreground contours per shot")
    result=[];ids=set();total=0.
    for r in regions:
        if not isinstance(r,dict) or not {"id","polygon"}<=set(r) or set(r)-{"id","polygon","refine"}:
            raise ValueError("Foreground contour requires id and polygon")
        rid=r["id"]
        if not isinstance(rid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}",rid) or rid in ids:
            raise ValueError("Unique foreground contour ID required")
        ids.add(rid)
        if not isinstance(r["polygon"],list) or not 3<=len(r["polygon"])<=24:
            raise ValueError("Expected 3–24 foreground contour vertices")
        p=[_point(v) for v in r["polygon"]]
        if len({tuple(v) for v in p})!=len(p):
            raise ValueError("Repeated foreground contour vertex")
        n=len(p)
        for i in range(n):
            if abs(_turn(p[i-1],p[i],p[(i+1)%n]))<1e-10:
                # Collinear vertices may continue the contour but may not
                # double back over an adjacent edge.
                a,b,c=p[i-1],p[i],p[(i+1)%n]
                if (a[0]-b[0])*(c[0]-b[0])+(a[1]-b[1])*(c[1]-b[1])>0:
                    raise ValueError("Foreground contour doubles back")
            for j in range(i+1,n):
                if j==i+1 or i==0 and j==n-1:
                    continue
                if _intersects(p[i],p[(i+1)%n],p[j],p[(j+1)%n]):
                    raise ValueError("Foreground contour must be simple")
        area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1])))/2
        if not .000025<=area<=.18:
            raise ValueError("Foreground contour area outside bounds")
        total+=area
        entry={"id":rid,"polygon":p}
        if "refine" in r:
            from .boundary_refinement import validate as validate_refinement
            entry["refine"]=validate_refinement(r["refine"])
        result.append(entry)
    if total>.25:
        raise ValueError("Foreground contour area budget exceeded")
    return result


def validate(value):
    if not isinstance(value,dict) or set(value)!={"wide","detail"}:
        raise ValueError("Foreground requires wide and detail contours")
    result={k:validate_regions(value[k]) for k in ("wide","detail")}
    if not any(result.values()):
        raise ValueError("Foreground requires at least one contour")
    return result


class Foreground:
    def __init__(self,plate,regions):
        self.regions=validate_regions(regions)
        self.size=plate.size
        w,h=self.size
        union=Image.new("L",self.size)
        self.refinement=[]
        # Supersample only the local rectangle. BOX reduction gives physical
        # subpixel coverage without ringing outside the contour.
        import math
        for r in self.regions:
            pts=[(x*w,y*h) for x,y in r["polygon"]]
            from .boundary_refinement import search_pixels,refine
            radius=search_pixels(r["refine"],self.size) if "refine" in r else 0
            margin=radius*5+2 if radius else 1
            l=max(0,math.floor(min(x for x,y in pts))-margin)
            t=max(0,math.floor(min(y for x,y in pts))-margin)
            rr=min(w,math.ceil(max(x for x,y in pts))+margin)
            b=min(h,math.ceil(max(y for x,y in pts))+margin)
            s=3
            mask=Image.new("L",((rr-l)*s,(b-t)*s))
            ImageDraw.Draw(mask).polygon([(round((x-l)*s),round((y-t)*s)) for x,y in pts],fill=255)
            mask=mask.resize((rr-l,b-t),Image.Resampling.BOX)
            if radius:
                mask,report=refine(plate.crop((l,t,rr,b)),mask,radius)
                self.refinement.append({"id":r["id"],**report})
            union.paste(ImageChops.lighter(union.crop((l,t,rr,b)),mask),(l,t))
        self.bounds=union.getbbox()
        if not self.bounds:
            raise ValueError("Foreground contour covers no pixels")
        self.alpha=union.crop(self.bounds)
        self.core=self.alpha.point(lambda p:255 if p==255 else 0)
        self.core_pixels=self.core.histogram()[255]
        if self.core_pixels==0:
            raise ValueError("Foreground contour has no opaque interior at render resolution")
        self.original=plate.crop(self.bounds)
        self.samples=[]

    def exclusion(self):
        alpha=Image.new("L",self.size)
        alpha.paste(self.alpha,self.bounds[:2])
        return alpha

    def apply(self,plate,*,sample_frame=None):
        if plate.size!=self.size:
            raise ValueError("Foreground plate dimensions changed")
        if sample_frame is not None:
            before=plate.crop(self.bounds)
            # An overlap is only proven when the opaque core actually needs
            # restoration; declared contours alone are not evidence.
            changed=ImageChops.difference(before,self.original).convert("L").point(lambda v:255 if v>=4 else 0)
            overlap=ImageChops.multiply(changed,self.core).histogram()[255]
        plate.paste(self.original,self.bounds[:2],self.alpha)
        if sample_frame is not None:
            after=ImageChops.difference(plate.crop(self.bounds),self.original)
            extrema=ImageChops.multiply(after,Image.merge("RGB",(self.core,)*3)).getextrema()
            if any(hi for lo,hi in extrema):
                raise RuntimeError("Opaque foreground restoration failed")
            self.samples.append({"frame":sample_frame,"changed_core_pixels_before":overlap,"changed_core_pixels_after":0})

    def receipt(self):
        return {"method":METHOD,"contour_ids":[r["id"] for r in self.regions],"opaque_core_pixels":self.core_pixels,
                "samples":self.samples,"overlap_observed":any(r["changed_core_pixels_before"]>0 for r in self.samples),
                "boundary_refinement":self.refinement,"automatic_segmentation":False,"requires_editorial_review":True}


def motion_guard(exclusion,bounds,radius):
    """Attenuate a motion source around static contours and keep its core zero.

    The guard includes a bounded neighborhood so warping and low-pass texture
    sampling do not drag foreground colors into adjacent moving material.
    This does not invent background behind the excluded object.
    """
    if exclusion is None:
        return None
    # Blur the full mask before cropping; a foreground just outside a moving
    # polygon may still contaminate its sampled texture near the boundary.
    protect=exclusion.filter(ImageFilter.GaussianBlur(max(1,radius))).point(
        lambda v:min(255,round(v*6)))
    protect=ImageChops.lighter(protect,exclusion).crop(bounds)
    return ImageChops.invert(protect)
