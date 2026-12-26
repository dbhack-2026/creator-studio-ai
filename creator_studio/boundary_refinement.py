"""Bounded CPU-local seeded color boundary refinement.

A reviewed coarse contour supplies an eroded foreground seed and an
expanded background seed. Only an uncertain edge band can change.
No model weights, semantic object detection, or depth estimation are used.
"""
import math
from PIL import Image, ImageChops, ImageFilter, ImageStat

METHOD = "seeded_color_v1"


def validate(value):
    if not isinstance(value,dict) or set(value)!={"method","radius"} or value["method"]!=METHOD:
        raise ValueError("Invalid foreground refinement")
    radius=value["radius"]
    if type(radius) not in (int,float) or not math.isfinite(radius) or not .002<=radius<=.018:
        raise ValueError("Refinement radius must be .002–.018 of short plate edge")
    return {"method":METHOD,"radius":float(radius)}


def search_pixels(spec,size):
    return max(2,min(12,round(min(size)*validate(spec)["radius"])))


def _blur_seed(rgb,seed,radius):
    """Normalized local color samples; masked-out pixels do not become black."""
    weight=seed.filter(ImageFilter.GaussianBlur(radius))
    weighted=[ImageChops.multiply(c,seed).filter(ImageFilter.GaussianBlur(radius)) for c in rgb.split()]
    return weight.tobytes(),[c.tobytes() for c in weighted]


def _edge_score(rgb,mask):
    """Measure color contrast exactly across contour crossings (no wrap)."""
    w,h=mask.size
    count=strong=0
    total=0.
    for a,b in (((0,0,w-1,h),(1,0,w,h)),((0,0,w,h-1),(0,1,w,h))):
        crossings=ImageChops.difference(mask.crop(a),mask.crop(b))
        n=crossings.histogram()[255]
        if not n:
            continue
        diff=ImageChops.difference(rgb.crop(a),rgb.crop(b)).convert("L")
        total+=ImageStat.Stat(diff,crossings).mean[0]*n
        strong+=ImageChops.multiply(diff.point(lambda v:255 if v>=15 else 0),crossings).histogram()[255]
        count+=n
    return {"edge_contrast":round(total/max(1,count),3),"strong_edge_fraction":round(strong/max(1,count),4),
            "perimeter_pixels":count}


def refine(rgb, authored_alpha, radius):
    if rgb.mode!="RGB" or authored_alpha.mode!="L" or rgb.size!=authored_alpha.size or not 2<=radius<=12:
        raise ValueError("Invalid refinement image, matte, or radius")
    if rgb.width*rgb.height>1500000:
        return authored_alpha,{"method":METHOD,"status":"refinement_pixel_budget","accepted":False,"changed_pixels":0,"requires_editorial_review":True}
    initial=authored_alpha.point(lambda v:255 if v>=128 else 0)
    initial_area=initial.histogram()[255]
    if not initial_area:
        raise ValueError("Refinement contour is empty")
    radius_requested=radius
    # Thin objects may not support a large eroded core. Decrease radius
    # rather than treating the object's neighboring colors as foreground.
    while radius>=2:
        foreground=initial.filter(ImageFilter.MinFilter(2*radius+1))
        background=ImageChops.invert(initial.filter(ImageFilter.MaxFilter(2*radius+1)))
        if foreground.histogram()[255]>=max(8,initial_area*.12):
            break
        radius-=1
    evidence={"method":METHOD,"requested_radius_pixels":radius_requested,
              "effective_radius_pixels":max(0,radius),"initial_core_area":initial_area,
              "accepted":False,"changed_pixels":0,"requires_editorial_review":True}
    if radius<2:
        return authored_alpha,{**evidence,"status":"insufficient_foreground_seed"}
    search=ImageChops.invert(ImageChops.lighter(foreground,background))
    band=search.tobytes()
    band_count=search.histogram()[255]
    evidence["uncertain_band_pixels"]=band_count
    # Local means respond to changing material/light along a contour. A
    # wide but bounded kernel can see the definite seeds on both sides.
    fw,fc=_blur_seed(rgb,foreground,max(2,radius*2.2))
    bw,bc=_blur_seed(rgb,background,max(2,radius*2.2))
    pixels=rgb.tobytes()
    old=initial.tobytes()
    candidate=bytearray(old)
    confident=ambiguous=0
    for i,in_band in enumerate(band):
        if not in_band:
            continue
        if min(fw[i],bw[i])<14:
            ambiguous+=1;continue
        f=[min(255,c[i]*255/fw[i]) for c in fc]
        b=[min(255,c[i]*255/bw[i]) for c in bc]
        # Do not guess in flat, reflective, or similar-color neighborhoods.
        if sum((x-y)**2 for x,y in zip(f,b))<30**2:
            ambiguous+=1;continue
        p=pixels[i*3:i*3+3]
        df=sum((x-y)**2 for x,y in zip(p,f))
        db=sum((x-y)**2 for x,y in zip(p,b))
        if abs(df-db)<max(18**2,.22*(df+db)):
            ambiguous+=1;continue
        confident+=1
        candidate[i]=255 if df<db else 0
    evidence.update(confident_band_pixels=confident,ambiguous_band_pixels=ambiguous)
    # Remove isolated one-pixel flips without changing uncertain or
    # definite seed pixels. Nonconfident pixels keep their reviewed label.
    filtered=Image.frombytes("L",rgb.size,bytes(candidate)).filter(ImageFilter.MedianFilter(3)).tobytes()
    flips=0
    for i,(before,after) in enumerate(zip(old,candidate)):
        if before!=after and filtered[i]==after:
            flips+=1
        else:
            candidate[i]=before
    # Regularize the candidate contour before scoring. Color confidence can
    # create ragged highlight islands; smooth only within the uncertain band.
    # Definite inside/outside pixels are restored exactly.
    rough=Image.frombytes("L",rgb.size,bytes(candidate))
    regular=rough.filter(ImageFilter.GaussianBlur(max(.8,radius*.38))).point(lambda v:255 if v>=128 else 0)
    regular=Image.composite(regular,initial,search)
    flips=ImageChops.difference(initial,regular).histogram()[255]
    if flips<max(6,round(initial_area*.001)):
        return authored_alpha,{**evidence,"status":"no_supported_boundary_change"}
    if flips>max(20,initial_area*.30):
        return authored_alpha,{**evidence,"status":"change_budget_exceeded","proposed_changed_pixels":flips}
    new=regular
    after_area=new.histogram()[255]
    if not .75*initial_area<=after_area<=1.25*initial_area:
        return authored_alpha,{**evidence,"status":"area_change_rejected","proposed_area":after_area}
    before_score,after_score=_edge_score(rgb,initial),_edge_score(rgb,new)
    evidence.update(edge_before=before_score,edge_after=after_score)
    # A color classifier can mistake reflections or the same-colored
    # adjoining object for a boundary. Require stronger actual image-edge
    # support, not just confident classification, and reject jagged outlines.
    if (after_score["edge_contrast"]<max(before_score["edge_contrast"]*1.06,before_score["edge_contrast"]+1.5) or
        after_score["strong_edge_fraction"]<before_score["strong_edge_fraction"] or
        after_score["perimeter_pixels"]>before_score["perimeter_pixels"]*1.18):
        return authored_alpha,{**evidence,"status":"edge_evidence_rejected","proposed_changed_pixels":flips}
    # Anti-alias only where a change was accepted (including its one-pixel
    # neighborhood); the rest of the operator-authored matte stays exact.
    changed=ImageChops.multiply(ImageChops.difference(initial,new).filter(ImageFilter.MaxFilter(3)),search)
    aa=new.filter(ImageFilter.GaussianBlur(.55)).point(lambda p:0 if p<10 else 255 if p>245 else p)
    out=Image.composite(aa,authored_alpha,changed)
    return out,{**evidence,"status":"refined_candidate","accepted":True,"changed_pixels":flips,
                "refined_core_area":after_area,"semantic_segmentation":False}
