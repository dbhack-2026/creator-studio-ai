"""Inward-only, scale-aware compositing mattes for authored motion regions.

The exterior and the first interior pixel of a stationary-region boundary
remain unchanged. A smoothstep opacity ramp prevents a hard masked seam.
This does not infer an object's silhouette or register mismatched images.
"""
from PIL import Image, ImageChops, ImageFilter, ImageStat

VERSION = "inward_feather_v1"


def matte(hard, *, kind="environment", legacy_radius=None, mode=VERSION):
    if hard.mode != "L":
        raise ValueError("Expected monochrome motion matte")
    bounds = hard.getbbox()
    if not bounds:
        raise ValueError("Empty motion matte")
    width, height = bounds[2]-bounds[0], bounds[3]-bounds[1]
    span = min(width,height)
    if mode == "legacy":
        if legacy_radius is None:
            raise ValueError("Legacy radius is required")
        return ImageChops.multiply(hard,hard.filter(ImageFilter.GaussianBlur(legacy_radius))).crop(bounds), bounds
    if mode != VERSION or kind not in ("environment","state","silhouette"):
        raise ValueError("Unknown edge blend strategy")
    # Narrow effects such as a stream preserve their core; expansive water
    # surfaces receive a proportionally broader feather. Pad before blurring
    # so a polygon touching the image edge is not extended by Pillow.
    if kind == "silhouette":
        sigma = max(.55,min(1.5,span*.022))
    else:
        sigma = max(.7,min(min(hard.size)*.017,span*(.09 if kind=="state" else .065)))
    pad = max(4,round(sigma*4)+2)
    crop=hard.crop(bounds)
    work=Image.new("L",(width+2*pad,height+2*pad))
    work.paste(crop,(pad,pad))
    blur=work.filter(ImageFilter.GaussianBlur(sigma))
    if kind == "silhouette":
        # A thin ramp, not a broad dissolve on articulated solid objects.
        lo,hi=.41,.94
        support=work
    else:
        # Erode only the boundary pixel; the transition remains strictly
        # interior and cannot modify nearby stationary objects.
        lo,hi=.52,.965
        support=work.filter(ImageFilter.MinFilter(3))
    def smooth(v):
        t=max(0,min(1,(v/255-lo)/(hi-lo)))
        return round(255*t*t*(3-2*t))
    alpha=ImageChops.multiply(blur.point([smooth(v) for v in range(256)]),support)
    alpha=alpha.crop((pad,pad,pad+width,pad+height))
    if alpha.getextrema()[1] == 0:
        # Degenerate subpixel masks should not silently remove an effect.
        raise ValueError("Motion region too narrow for edge blending")
    return alpha,bounds


def evidence(alpha):
    return {"method":VERSION,"maximum_alpha":alpha.getextrema()[1],
            "mean_alpha":round(ImageStat.Stat(alpha).mean[0],2)}
