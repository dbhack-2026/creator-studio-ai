"""CPU-local articulated cutout rig driven by authored joint keyframes.

Each part is cropped from a reviewed original matched plate. Rest-space pivots
are connected by parent-relative rotations in pixel space, so child links,
grippers and held objects move with their parents. No automatic rigging,
inverse kinematics, collision resolution, or 3D geometry is implied.
"""
import math
import re
from PIL import Image, ImageDraw, ImageFilter, ImageChops


def validate_rig(value):
    from .layered_motion import _number, _point
    if not isinstance(value,list) or not 1<=len(value)<=8:
        raise ValueError("Expected 1–8 articulated parts")
    known=set();out=[];moving=False
    for part in value:
        if not isinstance(part,dict) or set(part)!={"id","parent","polygon","pivot","angles"}:
            raise ValueError("Invalid articulated part fields")
        pid=part["id"];parent=part["parent"]
        if not isinstance(pid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,32}",pid) or pid in known:
            raise ValueError("Invalid or duplicate articulated part ID")
        if (not out and parent is not None) or (out and (not isinstance(parent,str) or parent not in known)):
            raise ValueError("Articulated parts must form a parent-first rooted tree")
        poly=part["polygon"]
        if not isinstance(poly,list) or not 3<=len(poly)<=24:
            raise ValueError("Expected 3–24 articulated polygon points")
        p=[_point(v) for v in poly]
        area=abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(p,p[1:]+p[:1])))/2
        if not .00015<=area<=.22: raise ValueError("Articulated polygon outside bounds")
        pivot=_point(part["pivot"])
        if not all(min(v[i] for v in p)-.015<=pivot[i]<=max(v[i] for v in p)+.015 for i in (0,1)):
            raise ValueError("Joint pivot must be near its part")
        keys=part["angles"]
        if not isinstance(keys,list) or not 2<=len(keys)<=8:
            raise ValueError("Expected 2–8 angular keyframes")
        angles=[]
        for key in keys:
            if not isinstance(key,dict) or set(key)!={"at","degrees"}:
                raise ValueError("Invalid angular keyframe")
            angles.append({"at":_number(key["at"],0,1),"degrees":_number(key["degrees"],-150,150)})
        if angles[0]["at"]!=0 or angles[0]["degrees"]!=0 or angles[-1]["at"]!=1 or any(b["at"]<=a["at"] for a,b in zip(angles,angles[1:])):
            raise ValueError("Angular keys must start at rest and span 0–1")
        if any(k["degrees"]!=0 for k in angles): moving=True
        out.append({"id":pid,"parent":parent,"polygon":p,"pivot":pivot,"angles":angles})
        known.add(pid)
    if not moving: raise ValueError("At least one joint must rotate")
    return out


def angle_at(keys,fraction):
    for a,b in zip(keys,keys[1:]):
        if fraction<=b["at"]:
            p=max(0,min(1,(fraction-a["at"])/(b["at"]-a["at"])))
            p=p*p*(3-2*p)
            return a["degrees"]+(b["degrees"]-a["degrees"])*p
    return keys[-1]["degrees"]


def rotate(v,degrees):
    a=math.radians(degrees);c=math.cos(a);s=math.sin(a)
    return (c*v[0]-s*v[1],s*v[0]+c*v[1])


def joint_poses(parts,size,fraction):
    """Return pivot and world angle for each link, preserving parent offsets."""
    w,h=size;poses={};rest={}
    for part in parts:
        pid=part["id"];parent=part["parent"]
        x,y=part["pivot"];rest[pid]=(x*w,y*h)
        local=angle_at(part["angles"],fraction)
        if parent is None:
            poses[pid]=(rest[pid],local)
        else:
            pos,angle=poses[parent]
            offset=tuple(a-b for a,b in zip(rest[pid],rest[parent]))
            dx,dy=rotate(offset,angle)
            poses[pid]=((pos[0]+dx,pos[1]+dy),angle+local)
    return poses


class ArticulatedRig:
    def __init__(self,source,size,parts):
        self.parts=validate_rig(parts);self.size=size
        if abs((source.width/source.height)/(size[0]/size[1])-1)>.005:
            raise ValueError("Articulated source aspect ratio must match clean plate")
        source=source.resize(size,Image.Resampling.LANCZOS)
        w,h=size;self.sprites={}
        for p in self.parts:
            mask=Image.new("L",size)
            ImageDraw.Draw(mask).polygon([(round(x*w),round(y*h)) for x,y in p["polygon"]],fill=255)
            bounds=mask.getbbox()
            if not bounds or min(bounds[2]-bounds[0],bounds[3]-bounds[1])<4:
                raise ValueError("Articulated part mask too small")
            mask=ImageChops.multiply(mask,mask.filter(ImageFilter.GaussianBlur(.65))).crop(bounds)
            layer=source.crop(bounds).convert("RGBA");layer.putalpha(mask)
            pivot=(p["pivot"][0]*w-bounds[0],p["pivot"][1]*h-bounds[1])
            self.sprites[p["id"]]=(layer,pivot)

    def apply(self,plate,fraction):
        if plate.size!=self.size: raise ValueError("Rig canvas changed")
        poses=joint_poses(self.parts,self.size,fraction)
        out=plate.convert("RGBA");w,h=self.size
        for p in self.parts:
            layer,rest=self.sprites[p["id"]]
            pos,angle=poses[p["id"]]
            # Compute only the clipped transformed bounding box. The inverse
            # affine samples the original masked texture, not prior frames.
            corners=[rotate((x-rest[0],y-rest[1]),angle) for x,y in ((0,0),(layer.width,0),(0,layer.height),(layer.width,layer.height))]
            left=max(0,math.floor(pos[0]+min(x for x,y in corners))-2)
            top=max(0,math.floor(pos[1]+min(y for x,y in corners))-2)
            right=min(w,math.ceil(pos[0]+max(x for x,y in corners))+2)
            bottom=min(h,math.ceil(pos[1]+max(y for x,y in corners))+2)
            if right<=left or bottom<=top: continue
            a=math.radians(angle);c=math.cos(a);s=math.sin(a)
            dx,dy=left-pos[0],top-pos[1]
            transformed=layer.transform((right-left,bottom-top),Image.Transform.AFFINE,
                (c,s,rest[0]+c*dx+s*dy,-s,c,rest[1]-s*dx+c*dy),Image.Resampling.BICUBIC)
            out.alpha_composite(transformed,(left,top))
        plate.paste(out.convert("RGB"))
