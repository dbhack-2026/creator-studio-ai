"""Local-only, bounded procedural visual direction for authored explainers.

A director supplies an intent and two known visual entities, not executable
code or arbitrary media. No inferred factual/semantic certification.
"""
import hashlib
import json
import math
import subprocess
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

STYLES={"interaction":"character","spatial":"miniature","cause_effect":"metaphor"}
ICONS={"phone","glasses","battery","bulb","volcano","lava","train","station",
       "coin","wallet","camera","shield","chip","map","person"}
SPATIAL={"train","person","volcano"}
INTERACTION_ACTIONS={"compare","inspect","present"}
PERFORMANCE_PAIRS={"fit":{("glasses","map"),("glasses","phone")},
                   "observe":{("volcano","lava")},
                   "consult":{("map","train"),("map","station")}}
# Explicit spatial story staging, never inferred from keywords.
ENVIRONMENT_PAIRS={"street":{("person","map")}, "platform":{("train","station")},
                   "volcanic_landscape":{("volcano","lava")}}
MECHANISM_PAIRS={"power":{("battery","chip"),("battery","bulb")},
                 "eruption":{("volcano","lava")}, "rail":{("train","station")},
                 "recording":{("camera","shield")}}
MAX_FRAMES=1200
MAX_SHOT_SECONDS=8
FPS=30

def validate_explainer(value):
    if not isinstance(value,dict) or set(value) not in ({"intent","subject","target"},{"intent","subject","target","action"},{"intent","subject","target","mechanism"},{"intent","subject","target","environment"},{"intent","subject","target","action","coverage"}):
        raise ValueError("Explainer requires intent, subject and target")
    intent,subject,target=(value[k] for k in ("intent","subject","target"))
    if not all(isinstance(v,str) for v in (intent,subject,target)) or intent not in STYLES or subject not in ICONS or target not in ICONS or subject==target:
        raise ValueError("Unsupported explainer direction")
    if intent=="spatial" and ((subject not in SPATIAL) or
        (subject=="volcano" and target!="lava") or
        (subject=="train" and target!="station") or
        (subject=="person" and target not in ("map","station"))):
        raise ValueError("Spatial template requires a compatible subject and destination")
    result = {"intent":intent,"subject":subject,"target":target}
    if "action" in value:
        action=value["action"]
        if (intent!="interaction" or not isinstance(action,str) or (action not in INTERACTION_ACTIONS and
                (subject,target) not in PERFORMANCE_PAIRS.get(action,set()))):
            raise ValueError("Unsupported character action")
        result["action"]=action
    if "mechanism" in value:
        mechanism=value["mechanism"]
        if (intent!="cause_effect" or not isinstance(mechanism,str) or
                (subject,target) not in MECHANISM_PAIRS.get(mechanism,set())):
            raise ValueError("Unsupported cause-effect mechanism and entity pair")
        result["mechanism"]=mechanism
    if "environment" in value:
        environment=value["environment"]
        if (intent!="spatial" or not isinstance(environment,str) or
                (subject,target) not in ENVIRONMENT_PAIRS.get(environment,set())):
            raise ValueError("Unsupported spatial environment and entity pair")
        result["environment"]=environment
    if "coverage" in value:
        if (value["coverage"]!="detail_cut" or not isinstance(value["coverage"],str) or
                result.get("action") not in PERFORMANCE_PAIRS or
                (result["action"]=="fit" and target!="map")):
            raise ValueError("Detail coverage requires a supported performance action and subject pair")
        result["coverage"]="detail_cut"
    return result

def style_for(plan):
    return "environment" if "environment" in plan else STYLES[plan["intent"]]

def identity(plan):
    return "original:explainer:"+hashlib.sha256(json.dumps(plan,sort_keys=True).encode()).hexdigest()[:20]

class Canvas:
    """Normalized 540x960 art direction; draw directly at native output size."""
    def __init__(self,size,bg):
        self.image=Image.new("RGB",size,bg)
        self.d=ImageDraw.Draw(self.image)
        self.s=min(size[0]/540,size[1]/960)
        self.x=(size[0]-540*self.s)/2;self.y=(size[1]-960*self.s)/2
    def pt(self,x,y):
        return (round(self.x+x*self.s),round(self.y+y*self.s))
    def box(self,x,y,w,h):
        return (*self.pt(x,y),*self.pt(x+w,y+h))
    def rect(self,x,y,w,h,fill,r=0):
        self.d.rounded_rectangle(self.box(x,y,w,h),radius=max(0,round(r*self.s)),fill=fill)
    def ellipse(self,x,y,rx,ry,fill):
        self.d.ellipse(self.box(x-rx,y-ry,2*rx,2*ry),fill=fill)
    def poly(self,pts,fill):
        self.d.polygon([self.pt(*p) for p in pts],fill=fill)
    def line(self,pts,fill,width=4):
        self.d.line([self.pt(*p) for p in pts],fill=fill,width=max(1,round(width*self.s)),joint="curve")
        for x,y in (pts[0],pts[-1]): self.ellipse(x,y,width/2,width/2,fill)

INK="#183746";TEAL="#27877d";MINT="#a9e1c7";CREAM="#f6e8c6";GOLD="#f6bc66";CORAL="#d96e58"

def icon(c,name,x,y,s=1):
    # Explicit reusable original symbols. Shapes have no topic-specific text.
    R=lambda a,b,w,h,col,r=0:c.rect(x+a*s,y+b*s,w*s,h*s,col,r*s)
    E=lambda a,b,rx,ry,col:c.ellipse(x+a*s,y+b*s,rx*s,ry*s,col)
    P=lambda pts,col:c.poly([(x+a*s,y+b*s) for a,b in pts],col)
    L=lambda pts,col,w=5:c.line([(x+a*s,y+b*s) for a,b in pts],col,w*s)
    if name=="phone":
        R(-35,-58,70,116,INK,11);R(-29,-52,58,104,MINT,7)
        for i in range(3):R(-21,-31+i*21,42,10,TEAL,5)
    elif name=="glasses":
        for xx in (-34,34):R(xx-28,-24,56,48,INK,12);R(xx-23,-19,46,38,MINT,8)
        L([(-6,-6),(6,-6)],INK,7);L([(-62,-10),(-80,-19)],INK,6);L([(62,-10),(80,-19)],INK,6)
    elif name=="battery":
        R(-37,-56,74,112,INK,8);R(-15,-64,30,9,INK,2);R(-31,-49,62,98,MINT,5)
        P([(5,-35),(-19,5),(-2,5),(-8,35),(22,-8),(4,-8)],GOLD)
    elif name=="bulb":
        E(0,-15,37,39,GOLD);R(-18,12,36,35,INK,8);L([(-13,28),(13,28)],MINT,4)
        for a in range(0,360,45):L([(49*math.cos(math.radians(a)),-15+49*math.sin(math.radians(a))),(62*math.cos(math.radians(a)),-15+62*math.sin(math.radians(a)))],GOLD,3)
    elif name=="volcano":
        P([(-66,48),(-21,-49),(17,-49),(66,48)],"#6e7972");P([(-21,-49),(-5,-35),(17,-49),(26,-24),(8,-10),(0,17),(-15,-12),(-29,-24)],CORAL)
        E(0,-47,19,6,GOLD)
    elif name=="lava":
        P([(-6,-55),(24,-18),(31,7),(17,42),(-17,42),(-35,9),(-25,-17)],CORAL);P([(-4,-16),(13,12),(9,33),(-11,33),(-16,13)],GOLD)
    elif name=="train":
        R(-65,-42,130,74,TEAL,12);R(-54,-31,32,28,MINT,4);R(-14,-31,32,28,MINT,4);R(26,-31,29,28,MINT,4)
        R(-65,3,130,13,GOLD,3)
        for xx in (-39,38):E(xx,32,12,12,INK)
    elif name=="station":
        R(-52,-16,104,62,TEAL,4);P([(-63,-16),(0,-59),(63,-16)],INK)
        R(-13,10,26,36,CREAM,3);R(-42,-2,19,19,MINT,3);R(23,-2,19,19,MINT,3);E(0,-27,9,9,GOLD)
    elif name=="coin":
        E(0,0,48,48,INK);E(0,0,43,43,GOLD);E(0,0,31,31,"#e9a34f");L([(0,-21),(0,21)],CREAM,7)
    elif name=="wallet":
        R(-55,-38,110,76,INK,10);R(13,-15,43,30,TEAL,6);E(39,0,6,6,GOLD)
    elif name=="camera":
        R(-59,-35,118,70,INK,10);R(-31,-45,34,14,INK,3);E(11,0,26,26,TEAL);E(11,0,15,15,MINT);E(45,-20,5,5,CORAL)
    elif name=="shield":
        P([(0,-54),(48,-33),(42,18),(0,54),(-42,18),(-48,-33)],TEAL);L([(-22,0),(-8,16),(23,-18)],CREAM,8)
    elif name=="chip":
        R(-38,-38,76,76,INK,7);R(-24,-24,48,48,TEAL,4)
        for v in (-24,0,24):
            L([(v,-38),(v,-51)],GOLD,5);L([(v,38),(v,51)],GOLD,5);L([(-38,v),(-51,v)],GOLD,5);L([(38,v),(51,v)],GOLD,5)
    elif name=="map":
        P([(-55,-38),(-20,-51),(20,-34),(55,-47),(55,38),(20,51),(-20,34),(-55,47)],MINT);L([(-20,-51),(-20,34)],TEAL,2);L([(20,-34),(20,51)],TEAL,2)
        L([(-42,18),(-10,-19),(23,7),(43,-14)],CORAL,5);E(43,-14,7,7,GOLD)
    elif name=="person":
        E(0,-35,18,18,"#b98568");R(-24,-18,48,55,TEAL,11);L([(-10,37),(-12,57)],INK,9);L([(10,37),(12,57)],INK,9)

def _ease(t):
    t=max(0.,min(1.,t))
    return t*t*(3-2*t)


def _hand(c, shoulder, elbow, wrist, color=TEAL):
    c.line([shoulder,elbow,wrist],color,22)
    c.ellipse(*wrist,12,12,"#c68d6b")


def character_action(plan,size,t):
    """Distinct authored staging and attached hand/prop paths, no camera movement.

    Actions describe visual staging, not a claim of a scientifically accurate
    mechanism. Keep the lower caption band clear in every composition.
    """
    action=plan["action"]
    if action in PERFORMANCE_PAIRS:
        return performance_frame(plan,size,t)
    c=Canvas(size,"#d7ece8" if action=="compare" else "#e9e3d1" if action=="inspect" else "#c9dfeb")
    u=_ease(t)
    if action=="compare":
        # Two-handed demonstration: lift alternative objects on opposite sides.
        c.rect(32,170,476,510,"#e9f5ed",32)
        c.line([(48,626),(492,626)],"#98bcb0",4)
        c.ellipse(270,350,48,55,"#c68d6b");c.ellipse(270,310,46,24,INK)
        c.ellipse(253,350,5,6,INK);c.ellipse(287,350,5,6,INK)
        c.rect(205,411,130,215,TEAL,28)
        c.line([(253,375),(270,380),(287,375)],INK,3)
        a=(96+65*u,505-160*u)
        b=(444-65*u,340+150*u)
        _hand(c,(215,437),(135,480-65*u),a)
        _hand(c,(325,437),(405,410+65*u),b)
        icon(c,plan["subject"],a[0],a[1]-64,1.08)
        icon(c,plan["target"],b[0],b[1]-64,1.08)
    elif action=="inspect":
        # Overhead workbench: hands bring an object and a reference together.
        c.rect(28,210,484,480,"#b48d66",26)
        c.rect(49,234,442,432,"#f4ead4",19)
        for x in (66,474):
            c.line([(x,264),(x,636)],"#d8cbb0",3)
        a=(125+96*u,365+73*u)
        b=(416-44*u,555-57*u)
        _hand(c,(72,642),(104,535),a,INK)
        _hand(c,(480,642),(440,565),b,TEAL)
        icon(c,plan["subject"],a[0],a[1]-62,1.30)
        icon(c,plan["target"],b[0],b[1]-62,1.12)
    else:
        # Side-on presentation: lift a prop from a pedestal and hold it beside the reference.
        c.rect(300,190,202,480,"#eef1dd",26)
        c.rect(310,558,175,28,"#7fa6a2",8)
        c.rect(351,586,95,74,"#91b8ac",10)
        c.ellipse(129,303,48,55,"#c68d6b");c.ellipse(122,270,45,27,INK)
        c.ellipse(149,305,5,6,INK)
        c.rect(77,361,112,277,TEAL,26)
        a=(373-130*u,515-236*u)
        _hand(c,(169,389),(230+55*(1-u),460-80*u),a)
        icon(c,plan["subject"],a[0],a[1]-65,1.25)
        icon(c,plan["target"],406,390,1.1)
        c.line([(103,637),(103,681)],INK,24);c.line([(162,637),(162,681)],INK,24)
    return c.image


def _mix(a,b,u):
    return tuple(x+(y-x)*u for x,y in zip(a,b))


def _actor(c,x,y,look,t,smile=False):
    """Reusable upper-body actor with independently posed gaze and expression."""
    skin="#d8a078"; shadow="#ae7056"; hair="#273a46"
    # Neck and tailored jacket; torso remains stable while hands act.
    c.rect(x-29,y+57,58,67,shadow,15)
    c.poly([(x-54,y+103),(x+56,y+103),(x+101,y+158),(x+109,y+314),
            (x-109,y+314),(x-100,y+158)],"#3b7377")
    c.poly([(x-54,y+103),(x,y+160),(x-22,y+219),(x-78,y+130)],"#548b89")
    c.poly([(x+56,y+103),(x,y+160),(x+22,y+219),(x+78,y+130)],"#295b64")
    c.poly([(x-26,y+112),(x,y+153),(x+26,y+112),(x+10,y+224),(x-10,y+224)],"#e9dfc8")
    c.ellipse(x-68,y+5,16,25,shadow);c.ellipse(x+68,y+5,16,25,shadow)
    c.ellipse(x,y,70,82,skin)
    c.ellipse(x-4,y-57,67,39,hair)
    c.poly([(x-67,y-55),(x-53,y-12),(x-39,y-40),(x+47,y-56),(x+65,y-21),(x+72,y-60)],hair)
    # Blink is brief; pupils move with intended eye-line, not random motion.
    blink=abs(t-.22)<.022 or abs(t-.78)<.022
    for dx in (-29,29):
        ey=y-5
        c.line([(x+dx-13,ey-21),(x+dx+12,ey-20+(4 if smile else 0))],hair,4)
        if blink:
            c.line([(x+dx-14,ey),(x+dx+14,ey)],hair,4)
        else:
            c.ellipse(x+dx,ey,16,9,"#fff0d6")
            c.ellipse(x+dx+look[0]*7,ey+look[1]*4,6,7,hair)
    c.line([(x,y+5),(x-5,y+22),(x+6,y+23)],shadow,4)
    if smile:
        c.line([(x-19,y+40),(x,y+49),(x+19,y+40)],"#834d49",5)
    else:
        c.line([(x-15,y+43),(x+15,y+43)],"#834d49",4)


def _arm(c,shoulder,elbow,wrist,front=True):
    c.line([shoulder,elbow,wrist],"#285861" if front else "#32666b",32)
    c.line([elbow,wrist],"#417b7e",23)
    c.ellipse(*wrist,14,17,"#d8a078")


def performance_frame(plan,size,t):
    """Authored contact actions with staged anticipation, contact and response."""
    action=plan["action"]
    c=Canvas(size,"#243e4d")
    # All scene motion belongs to the acting subject or interacted-with prop.
    _sky(c,"#263b4d","#b9a88b")
    if action=="fit":
        # Warm interior, close shot: lift the actual frame from hand to eyes,
        # then release it and look toward a deliberately drawn information cue.
        c.rect(25,170,132,310,"#516d73",12)
        c.rect(36,180,110,288,"#b1c2b5",8)
        c.line([(91,181),(91,467)],"#6e918e",6)
        c.rect(374,194,143,315,"#526b6d",9)
        c.rect(389,208,114,287,"#788d87",4)
        for y in (286,382,468):
            c.line([(390,y),(502,y)],"#354e56",7)
        u=_ease(t/.58); release=_ease((t-.58)/.40)
        eye=(237,341)
        prop=_mix((237,630),eye,u)
        lean=36*math.sin(math.pi*u)
        _actor(c,237,346+lean,(.75*release,.8*(1-u)),t,t>.62)
        # Both hands track the temples during lift; then withdraw, leaving
        # glasses stationary on the face. No floating frame after release.
        left=_mix((prop[0]-72,prop[1]+3),(114,657),release)
        right=_mix((prop[0]+72,prop[1]+3),(365,657),release)
        _arm(c,(165,470+lean),(110,541-85*u),left,False)
        _arm(c,(308,470+lean),(376,540-82*u),right)
        # Transparent lenses preserve eyes once the glasses are worn.
        for xx in (-33,33):
            c.line([(prop[0]+xx-27,prop[1]-19),(prop[0]+xx+27,prop[1]-19),
                    (prop[0]+xx+24,prop[1]+17),(prop[0]+xx-23,prop[1]+17),
                    (prop[0]+xx-27,prop[1]-19)],"#513c60",7)
        c.line([(prop[0]-6,prop[1]-7),(prop[0]+6,prop[1]-7)],"#513c60",6)
        # Small illustrated information cue anchored beside line of sight.
        if t>.60:
            c.rect(379,317,128,103,"#d9e9d6",12)
            icon(c,plan["target"],443,369,.71)
        c.rect(0,701,540,259,"#243e4d")
    elif action=="observe":
        # Scientist at a specimen bench: attention moves from the model to
        # a cooled sample, which is picked up from a stationary tray.
        c.rect(293,197,211,302,"#56757c",12)
        c.rect(306,210,185,276,"#97adb0",7)
        for x in (332,368,405,441):
            c.line([(x,214),(x,483)],"#809b9b",2)
        reach=_ease(t/.30); lift=_ease((t-.30)/.62)
        lean=46*reach*(1-lift)
        _actor(c,152+lean,329+lean*.45,(.9,.7*(1-lift)),t,t>.65)
        c.rect(0,620,540,340,"#735c47")
        c.rect(0,608,540,22,"#c0a078")
        # Scale model and separate sample dish on the same fixed tabletop.
        c.ellipse(365,606,117,15,"#4d4d45")
        icon(c,plan["subject"],333,523,1.33)
        c.ellipse(445,598,58,14,"#d5ddcf")
        # The sample is stationary until contact, then carried to eye level.
        sample=_mix((447,567),(273,353),lift)
        wrist=_mix((251,604),(425,586),reach) if t<.30 else (sample[0]-22,sample[1]+19)
        _arm(c,(225+lean,461+lean*.45),(270+27*reach,538-43*lift),wrist)
        # A cooled volcanic rock specimen, not a person handling molten lava.
        sx,sy=sample
        c.poly([(sx-24,sy+16),(sx-26,sy-3),(sx-10,sy-21),(sx+13,sy-18),
                (sx+26,sy+6),(sx+13,sy+21)],"#5d5754")
        c.poly([(sx-10,sy-21),(sx+13,sy-18),(sx+26,sy+6),(sx+3,sy+9)],"#93644f")
        c.line([(sx-17,sy+4),(sx-4,sy-6),(sx+8,sy+8),(sx+15,sy+6)],"#b78565",5)
        if t>=.30:
            c.ellipse(wrist[0]+10,wrist[1]-6,12,9,"#d8a078")
    else:
        # Traveler at a station window: raise and study the map, then look up
        # toward the train/station sign. Hands stay attached to map edges.
        c.rect(272,187,248,280,"#263e4b",18)
        c.rect(287,202,218,250,"#a7bdb6",9)
        c.poly([(289,380),(373,299),(449,350),(504,313),(504,450),(289,450)],"#66868a")
        c.line([(289,425),(504,425)],"#4d626b",8)
        icon(c,plan["target"],397,386,1.35)
        c.line([(397,204),(397,449)],"#385761",6)
        u=_ease((t-.08)/.53); look=_ease((t-.60)/.28)
        lean=30*u*(1-look)
        _actor(c,174+lean*.4,343+lean,(.35+.65*look,.8*(1-look)),t,t>.66)
        center=_mix((190,653),(230,496),u)
        _arm(c,(102+lean*.4,474+lean),(80,566),(center[0]-64,center[1]+14),False)
        _arm(c,(247+lean*.4,474+lean),(296,553),(center[0]+64,center[1]+13))
        icon(c,"map",*center,1.15)
        c.ellipse(center[0]-62,center[1]+13,11,13,"#d8a078")
        c.ellipse(center[0]+62,center[1]+13,11,13,"#d8a078")
        c.rect(0,701,540,259,"#243e4d")
    return c.image


def cut_frame(plan,seconds):
    """Frame-exact single edit, at least 1.2 seconds either side."""
    if plan.get("coverage")!="detail_cut":
        return None
    n=round(seconds*FPS)
    cut=round(n*.56)
    if min(cut,n-cut)<36:
        raise ValueError("Detail coverage requires at least 1.2 seconds per shot")
    return cut


def performance_detail(plan,size,t):
    """A separately authored second composition, not an enlarged first frame."""
    c=Canvas(size,"#243d49")
    action=plan["action"]
    if action=="fit":
        # First-person schematic of the approaching street turn. The fixed
        # view provides context; a pedestrian crosses, independent of HUD.
        _sky(c,"#304956","#efbf88")
        c.poly([(0,120),(183,308),(183,515),(0,662)],"#465c61")
        c.poly([(540,100),(356,303),(356,515),(540,662)],"#596d6d")
        for x,y in ((26,210),(90,275),(410,278),(474,209)):
            for k in range(3):
                c.rect(x,y+62*k,36,45,"#a1b4ae",4)
        c.poly([(0,661),(183,514),(356,514),(540,661),(540,960),(0,960)],"#647979")
        c.poly([(135,728),(229,518),(310,518),(427,728),(427,960),(135,960)],"#354b54")
        for y,w in ((545,43),(580,70),(623,97),(676,128)):
            c.rect(270-w,y,w*2,10,"#dbbe8c",2)
        _walker(c,65+374*t,646,t)
        # Fixed screen-space illustrative route cue, not real AR output.
        c.rect(320,248,180,137,"#193744",16)
        c.rect(327,255,166,123,"#c6e4d2",12)
        icon(c,"map",410,316,1.05)
        c.line([(343,351),(420,351),(420,284)],"#2e706e",8)
        c.poly([(420,273),(408,292),(432,292)],"#2e706e")
    elif action=="observe":
        # A hand holds a cooled specimen and tilts it under a bench light.
        _sky(c,"#2b4651","#89998d")
        c.ellipse(270,645,180,24,"#35484b")
        c.rect(0,692,540,268,"#765c47")
        c.line([(105,680),(205,520),(258,474)],"#3b7377",82)
        c.ellipse(254,477,55,62,"#d8a078")
        angle=-.28+.68*_ease(t)
        def rock(points):
            return [(268+x*math.cos(angle)-y*math.sin(angle),435+x*math.sin(angle)+y*math.cos(angle))
                    for x,y in points]
        c.poly(rock([(-115,53),(-108,-38),(-39,-97),(68,-76),(119,15),(55,95)]),"#5d5754")
        c.poly(rock([(-39,-97),(68,-76),(119,15),(16,39)]),"#93644f")
        c.line(rock([(-91,8),(-25,-35),(43,44),(75,31)]),"#b78565",12)
        c.ellipse(207,491,26,38,"#d8a078")
    else:
        # Over-map insert: a fingertip follows the marked route toward the
        # destination drawn on the paper, rather than a floating travel icon.
        c.rect(0,0,540,960,"#75614d")
        for y in range(60,960,112):
            c.line([(0,y),(540,y-22)],"#6a5645",3)
        c.poly([(42,267),(168,231),(345,257),(489,220),(492,651),(345,692),(170,660),(42,696)],"#dce6c9")
        c.poly([(168,231),(345,257),(345,692),(170,660)],"#a8c7b5")
        for x in (169,345):c.line([(x,242),(x,660)],"#769b8b",3)
        c.line([(65,446),(464,423)],"#9bb4a1",12)
        c.line([(266,266),(244,668)],"#9bb4a1",12)
        path=[(105,589),(191,530),(255,555),(323,444),(429,349)]
        c.line(path,"#bc8066",12)
        icon(c,plan["target"],426,311,.76)
        tip=_progress_path(c,path,_ease(t),"#287b72",10)
        c.line([(500,740),(446,650),(tip[0]+19,tip[1]+35)],"#3b7377",75)
        c.ellipse(tip[0]+16,tip[1]+25,29,32,"#d8a078")
        c.line([(tip[0]+13,tip[1]+19),tip],"#d8a078",22)
    return c.image


def _progress_path(c, points, progress, color, width):
    """Draw a growing path with continuous position across unequal segments."""
    lengths=[math.hypot(b[0]-a[0], b[1]-a[1]) for a,b in zip(points,points[1:])]
    remaining=max(0.,min(1.,progress))*sum(lengths)
    active=[points[0]]
    for a,b,length in zip(points,points[1:],lengths):
        if remaining>=length:
            active.append(b); remaining-=length
        else:
            f=remaining/length
            active.append((a[0]+f*(b[0]-a[0]),a[1]+f*(b[1]-a[1])))
            break
    if len(active)>1:
        c.line(active,color,width)
    return active[-1]


def _label(c,x,y,text,color):
    font=ImageFont.load_default(size=max(10,round(19*c.s)))
    c.d.text(c.pt(x,y),text,font=font,fill=color,anchor="mm")


def _recording_frame(size, t):
    """Illustrative camera interlock. Finger approaches, slides, then releases.

    Keep all moving parts above the lower caption band. The LED goes dark
    when the mechanical cover reaches its closed detent. This is a concept
    design, not a claim about any particular recording device.
    """
    c = Canvas(size, "#345061")
    _sky(c, "#081728", "#345061", 680)
    # Machined housing, gasket, and recessed horizontal shutter track.
    for y, color in ((237, "#0a1926"), (220, "#78939c"), (225, "#425c6b")):
        c.rect(22, y, 496, 394, color, 68)
    c.rect(30, 232, 480, 376, "#243d50", 61)
    c.rect(44, 331, 452, 255, "#10202e", 42)
    c.rect(48, 335, 444, 247, "#536b78", 39)
    c.rect(48, 335, 444, 242, "#081824", 39)
    for x in (77, 463):
        c.ellipse(x, 283, 10, 10, "#122637")
        c.line([(x-4, 287), (x+4, 279)], "#63808e", 3)

    # Fixed optical assembly with layered reflections behind the opaque door.
    for radius, color in ((102, "#647f90"), (99, "#142c3b"), (89, "#3e6978"),
                          (85, "#091b2c"), (76, "#226175"), (68, "#184058"),
                          (55, "#358692"), (50, "#0b273a"), (35, "#061622")):
        c.ellipse(165, 456, radius, radius, color)
    for i in range(24):
        angle = i * math.tau / 24
        c.line([(165+r*math.cos(angle), 456+r*math.sin(angle)) for r in (91, 95)],
               "#678897", 2)
    c.ellipse(137, 420, 20, 13, "#83d5d3")
    c.ellipse(157, 412, 7, 5, "#dff6ea")
    c.ellipse(194, 492, 12, 7, "#437d93")

    # Engraved camera-off mark on the exposed half of the track.
    c.rect(344, 434, 49, 38, "#89b5bf", 7)
    c.poly([(397, 444), (415, 434), (415, 472), (397, 462)], "#89b5bf")
    c.line([(340, 421), (414, 487)], "#081824", 12)
    c.line([(340, 421), (414, 487)], "#efbe84", 5)

    # The travel limits are the centres of the two halves of the track.
    travel = _ease((t-.28)/.32)
    closed = travel >= 1
    x = 378 - 216*travel
    c.rect(x-108, 342, 216, 229, "#88543b", 32)
    c.rect(x-108, 342, 216, 222, "#ffe0af", 32)
    c.rect(x-108, 348, 216, 216, "#daa16d", 31)
    c.rect(x-101, 352, 202, 202, "#efbe84", 26)
    for dx in range(-32, 33, 16):
        c.rect(x+dx-4, 404, 9, 103, "#bb7951", 4)
        c.rect(x+dx+2, 404, 4, 103, "#ffe1ac", 2)
    c.ellipse(366, 302, 20, 20, "#121f2a")
    c.ellipse(366, 302, 14, 14, "#8da5a3" if closed else "#e15c4e")
    _label(c, 223, 293, "RECORDING OFF" if closed else "RECORDING ON", "#e7f1ed")

    # Approach and retreat from the right edge. During contact the finger
    # follows the ridged grip exactly, with no independent camera movement.
    reach = _ease(t/.28) * (1-_ease((t-.60)/.33))
    tip = x + (1-reach)*(627-x)
    y = 459 + 112*(1-reach)
    if tip < 605:
        c.line([(tip, y+10), (tip+420, y+122)], "#603e37", 109)
        c.line([(tip, y), (tip+420, y+112)], "#bf7252", 105)
        c.line([(tip, y-7), (tip+420, y+105)], "#e5a17a", 91)
        c.line([(tip-7, y-12), (tip+43, y+5)], "#b66953", 59)
        c.line([(tip-7, y-15), (tip+43, y+2)], "#ffcfad", 54)
        c.line([(tip-16, y-26), (tip+16, y-16)], "#ffe4cb", 6)
        for dx in (114, 124):
            c.line([(tip+dx, y+15), (tip+dx-9, y+41)], "#c77f61", 3)
    return c.image


def mechanism_frame(plan,size,t):
    """Four bounded, authored explanatory diagrams, not simulated physics.

    Motion depicts a causal process, with a source, a path and a visible
    consequence. The director must explicitly choose a compatible mechanism.
    """
    mode=plan["mechanism"]
    if mode=="power":
        c=Canvas(size,"#102b38")
        c.rect(35,190,470,485,"#214957",27)
        # Closed loop is schematic, not a literal PCB wiring layout.
        upper=[(114,365),(114,278),(427,278),(427,365)]
        lower=[(427,493),(427,586),(114,586),(114,493)]
        for path in (upper,lower):
            c.line(path,"#56818a",14)
        icon(c,"battery",114,429,1.0)
        # Receiver turns on only when the highlighted supply route reaches it.
        on=t>=.58
        if on:
            c.ellipse(427,429,77,77,"#3b756d")
        icon(c,plan["target"],427,429,1.06)
        _label(c,114,533,"SUPPLY",CREAM)
        _label(c,427,533,"LOAD",CREAM)
        end=_progress_path(c,upper,t/.58,GOLD,10)
        if t<.58:
            c.ellipse(*end,10,10,CREAM)
        if on:
            end=_progress_path(c,lower,(t-.58)/.42,MINT,10)
            c.ellipse(*end,10,10,CREAM)
            if plan["target"]=="chip":
                c.rect(410,412,34,34,GOLD,7)
    elif mode=="eruption":
        c=Canvas(size,"#cce4df")
        c.rect(0,570,540,130,"#886c54")
        c.poly([(35,570),(216,270),(322,270),(505,570)],"#645c61")
        # Cutaway reveals a magma chamber and central conduit.
        c.poly([(177,570),(244,278),(294,278),(365,570)],"#a18a78")
        c.ellipse(270,570,82,58,"#673b39")
        c.ellipse(270,577+16*t,76-12*t,45-18*t,CORAL)
        route=[(270,570),(270,468),(270,360),(270,278)]
        c.line(route,"#6e4341",35)
        q=min(1.,t/.53)
        end=_progress_path(c,route,q,CORAL,25)
        c.ellipse(*end,15,15,GOLD)
        if t>.53:
            spill=[(270,278),(321,308),(365,386),(408,470),(460,560)]
            end=_progress_path(c,spill,(t-.53)/.47,CORAL,22)
            c.ellipse(*end,12,12,GOLD)
            # Widen the molten flow behind the front as it descends.
            if t>.75:
                _progress_path(c,spill,min(1.,(t-.75)/.25),"#e97d49",34)
        _label(c,270,651,"MAGMA CHAMBER",CREAM)
    elif mode=="rail":
        c=Canvas(size,"#cfe6df")
        c.poly([(0,420),(115,240),(255,420)],"#86aaa0")
        c.poly([(200,420),(388,205),(540,420)],"#739a94")
        c.rect(0,477,540,175,"#b9ccb3")
        for x in range(24,540,35):
            c.rect(x,535,15,47,"#8c7560",2)
        for y in (543,570):
            c.line([(18,y),(522,y)],INK,7)
        icon(c,"station",412,430,1.38)
        c.rect(345,480,155,14,"#eee3cb",3)
        _label(c,412,345,"STATION",INK)
        x=89+318*_ease(t)
        icon(c,"train",x,499,1.15)
    else:
        return _recording_frame(size, t)
    return c.image


def _sky(c,top,bottom,end=650):
    # Bounded, full-bleed atmospheric layers; no moving background proxy.
    a=tuple(int(top[i:i+2],16) for i in (1,3,5))
    b=tuple(int(bottom[i:i+2],16) for i in (1,3,5))
    for y in range(0,end,12):
        u=y/end
        color=tuple(round(x+(z-x)*u) for x,z in zip(a,b))
        c.rect(0,y,540,12,color)


def _walker(c,x,y,t):
    """Side-on articulated gait with grounded alternating stance and swing."""
    phase=t*math.tau*2
    bob=3*(1-math.cos(phase*2))
    hip=(x,y-102-bob)
    c.ellipse(x,y+3,54,7,"#354b50")
    for offset,col in ((math.pi,"#344d53"),(0,"#20383e")):
        a=phase+offset
        stride=31*math.sin(a)
        lift=13*max(0,math.cos(a))
        ankle=(x+stride,y-8-lift)
        knee=(x+stride*.55+12,y-52-bob*.5-lift*.4)
        c.line([hip,knee,ankle],col,18)
        c.rect(ankle[0]-9,ankle[1]-4,32,11,"#d8bf8b",5)
    shoulder=(x+6,y-186-bob)
    c.poly([(x-27,y-183-bob),(x+22,y-191-bob),(x+35,y-109-bob),
            (x-24,y-101-bob)],"#cd8155")
    c.line([(x-17,y-168-bob),(x-28,y-127-bob)],"#8e4b3f",16)
    hand=(x-30*math.sin(phase),y-117-bob)
    c.line([shoulder,(x+14-17*math.sin(phase),y-147-bob),hand],"#edab73",15)
    c.ellipse(*hand,8,9,"#c98b65")
    head=(x+8,y-222-bob)
    c.ellipse(*head,28,32,"#c98b65")
    c.ellipse(x+1,y-239-bob,28,18,"#20383e")
    c.poly([(x+27,y-226-bob),(x+41,y-214-bob),(x+25,y-211-bob)],"#c98b65")
    c.line([(x+3,y-222-bob),(x+31,y-222-bob)],"#263d49",5)
    c.ellipse(x+24,y-221-bob,4,4,"#e6e6c4")


def environment_frame(plan,size,t):
    """Scene-specific full-bleed staging: visible subject acts in a fixed world."""
    mode=plan["environment"]
    if mode=="street":
        c=Canvas(size,"#1d3443")
        _sky(c,"#233f55","#f0bb83")
        # Layered skyline and detailed street-level facades, uninterrupted sidewalk.
        for x,w,h in ((-30,116,270),(76,82,230),(145,102,320),(240,85,250),(320,123,330),(435,120,275)):
            c.rect(x,510-h,w,h,"#7c8e99")
            for xx in range(x+12,x+w-10,24):
                for yy in range(530-h,488,30):
                    c.rect(xx,yy,10,17,"#b2b2a5",2)
        for x,w,h,col in ((-15,139,285,"#425966"),(118,126,348,"#6d776e"),(350,198,310,"#405866")):
            y=552-h
            c.rect(x,y,w,h,col)
            c.rect(x,y,w,14,"#d5ab76")
            for xx in range(x+16,x+w-23,40):
                for yy in range(y+37,477,49):
                    c.rect(xx,yy,27,31,"#283f4a",3)
                    c.line([(xx+13,yy+1),(xx+13,yy+30)],"#9b9986",2)
            c.rect(x+22,480,w-44,72,"#324b4f",5)
            c.line([(x+20,478),(x+w-22,478)],"#d9a36b",6)
        c.rect(0,552,540,143,"#8e9a8b")
        c.rect(0,692,540,268,"#344b50")
        c.line([(0,691),(540,691)],"#d9bf8d",6)
        for x in range(-90,650,96):
            c.line([(x,553),(x+55,687)],"#73817c",2)
        # Fixed destination / route cue; the traveler approaches it.
        c.line([(442,385),(442,650)],"#263d49",9)
        c.rect(390,357,104,105,"#324d58",9)
        icon(c,"map",442,408,.76)
        c.ellipse(442,651,18,5,"#5b6e69")
        _walker(c,82+285*t,650,t)
    elif mode=="platform":
        c=Canvas(size,"#1c3243")
        _sky(c,"#20394c","#e9b67e")
        c.poly([(0,420),(143,281),(269,394),(405,260),(540,392),(540,590),(0,590)],"#617c7d")
        c.poly([(0,467),(103,382),(251,455),(350,340),(540,454),(540,590),(0,590)],"#405e66")
        c.rect(0,550,540,410,"#344b4f")
        c.rect(279,344,261,221,"#ad9f86")
        c.poly([(250,344),(411,275),(540,329),(540,357),(250,357)],"#2b454e")
        for x in (304,390,476):
            c.rect(x,379,51,96,"#37525e",4)
            c.line([(x+25,381),(x+25,472)],"#b2b7a1",3)
        c.rect(288,489,252,36,"#7d887f")
        c.rect(0,560,540,22,"#e1bb79")
        c.rect(0,583,540,98,"#59666a")
        for x in range(-10,550,42):
            c.rect(x,596,19,72,"#34474b",3)
        for y in (610,650):
            c.line([(0,y),(540,y)],"#c8c3ab",6)
        # Moving train, fixed platform, no camera zoom or fake background motion.
        x=-195+360*_ease(t)
        c.ellipse(x+175,655,174,12,"#293e44")
        c.rect(x,478,322,147,"#3d6e73",24)
        c.rect(x+15,491,304,76,"#b9d9ce",15)
        c.rect(x+8,578,306,20,"#e8b271",4)
        for k in range(4):
            c.rect(x+30+k*70,504,52,48,"#2c4854",5)
            c.line([(x+35+k*70,544),(x+70+k*70,510)],"#739aa0",3)
        for axle in (58,257):
            cx=x+axle
            c.ellipse(cx,628,25,25,"#263a43")
            c.ellipse(cx,628,15,15,"#9da7a1")
            for k in range(5):
                a=(x/25)+math.tau*k/5
                c.line([(cx,628),(cx+13*math.cos(a),628+13*math.sin(a))],"#40545a",3)
        c.ellipse(x+306,581,7,7,"#f5da9d")
    else:
        c=Canvas(size,"#2a3d4a")
        _sky(c,"#2b4053","#e9aa78")
        c.ellipse(431,233,58,58,"#f3c991")
        c.poly([(0,493),(147,354),(268,470),(383,320),(540,467),(540,720),(0,720)],"#7c8580")
        c.poly([(0,570),(123,446),(237,531),(390,437),(540,555),(540,960),(0,960)],"#4e6060")
        c.poly([(15,690),(196,331),(244,301),(300,327),(530,690)],"#34494d")
        c.poly([(15,690),(196,331),(244,301),(211,402),(162,546),(134,690)],"#576967")
        c.poly([(244,301),(300,327),(530,690),(353,690),(308,520),(273,420)],"#273d45")
        c.ellipse(248,325,51,18,"#523f3c")
        # Rising expanding ash from the vent, with wind drift and coherent
        # overlapping silhouettes; no movement of the surrounding landscape.
        for i in range(6):
            age=(t*.70+i/6)%1
            ay=306-167*age
            ax=247+91*age+11*math.sin(age*math.pi*2+i)
            rx=14+35*age
            c.ellipse(ax,ay,rx,rx*.72,"#596068")
            c.ellipse(ax-8,ay-7,rx*.65,rx*.55,"#777b79")
        # Growing lava front follows the terrain, stays through shot end.
        path=[(248,329),(278,390),(250,449),(309,502),(298,570),(363,625),(406,676)]
        progress=_ease(t)
        end=_progress_path(c,path,max(.04,progress),"#a44538",63)
        _progress_path(c,path,max(.04,progress),"#ed8a4d",39)
        _progress_path(c,path,max(.04,progress),"#ffd087",12)
        c.ellipse(*end,28,17,"#e8814b")
        # Stable foreground rock strata provide scale, not a slideshow card.
        c.poly([(0,698),(100,663),(171,705),(268,688),(360,720),(540,683),(540,960),(0,960)],"#253e43")
        for x,y in ((50,724),(155,758),(430,725),(315,785)):
            c.poly([(x-27,y),(x-4,y-15),(x+25,y-2),(x+13,y+13)],"#415759")
    return c.image


def draw_frame(plan,size,t):
    """All key objects are visible throughout the shot. t spans [0,1]."""
    if "environment" in plan:
        return environment_frame(plan,size,t)
    if "mechanism" in plan:
        return mechanism_frame(plan,size,t)
    if "action" in plan:
        return character_action(plan,size,t)
    style=style_for(plan); c=Canvas(size,"#d5eee2" if style=="character" else "#123642" if style=="miniature" else "#f5dfb5")
    if style=="character":
        # Keep character feet and secondary objects above the burned-caption band.
        c.y-=92*c.s
        c.ellipse(438,210,54,54,GOLD)
        for i in range(6):
            x=18+i*89;y=320+(i%3)*38
            c.rect(x,y,68,600-y,"#91bdb4",6)
            for j in range(2):
                for k in range(4):c.rect(x+12+j*23,y+20+k*37,11,16,MINT,3)
        c.rect(0,598,540,180,"#e9dfc4")
        c.ellipse(144,700,68,12,"#a8b9a1")
        # Character points toward a visible subject, then towards the consequence.
        c.line([(130,588),(118,650),(110,696)],INK,24);c.line([(164,588),(177,650),(192,696)],INK,24)
        c.rect(96,687,34,16,CREAM,7);c.rect(181,687,34,16,CREAM,7)
        c.rect(108,461,81,134,TEAL,24);c.ellipse(148,410,47,51,"#c68d6b");c.ellipse(147,378,44,20,INK)
        c.ellipse(138,412,4,5,INK);c.ellipse(166,412,4,5,INK)
        c.line([(141,437),(158,440),(170,435)],INK,3)
        c.line([(114,481),(88,530),(94,571)],TEAL,19)
        y=485-48*math.sin(math.pi*t);c.line([(183,482),(215,507),(254,y)],TEAL,20);c.ellipse(254,y,9,9,"#c68d6b")
        c.ellipse(384,467,118,118,"#f8edcc");icon(c,plan["subject"],380-116*t,420+68*t,1.55)
        # Response icon slides naturally into a visible adjacent position.
        c.ellipse(385,680,64,64,MINT);icon(c,plan["target"],385,680-75*t,.88)
        c.line([(371,589),(385,613)],TEAL,6);c.ellipse(373+12*t,589+24*t,6,6,GOLD)
    elif style=="miniature":
        # Isometric stage with an actual route or eruption, no camera pan.
        def iso(x,y,z=0):return (270+(x-y)*.84,470+(x+y)*.42-z)
        def cube(x,y,w,d,h):
            p=lambda a,b,z:iso(a,b,z)
            c.poly([p(x,y+d,0),p(x+w,y+d,0),p(x+w,y+d,h),p(x,y+d,h)],"#719e97")
            c.poly([p(x+w,y,0),p(x+w,y+d,0),p(x+w,y+d,h),p(x+w,y,h)],"#4d7c7e")
            c.poly([p(x,y,h),p(x+w,y,h),p(x+w,y+d,h),p(x,y+d,h)],MINT)
        c.poly([iso(-150,-150),iso(150,-150),iso(150,150),iso(-150,150)],"#8cbca4")
        c.poly([iso(-150,-22),iso(150,-22),iso(150,22),iso(-150,22)],CREAM)
        if plan["subject"]=="volcano":
            for x,y in [(-107,-94),(105,100),(-100,110)]:cube(x,y,34,36,20)
            icon(c,"volcano",270,460,2.2)
            for j in range(7):
                u=(t*2+j/7)%1
                c.ellipse(270+math.sin(j*2.7)*135*u,359-180*u+100*u*u,25-10*u,25-10*u,CORAL if j%2 else GOLD)
            for j in range(4):
                u=(t+j/4)%1; c.ellipse(276+130*u,470+92*u,30,17,CORAL)
            icon(c,"lava",399,621,.67)
        else:
            for x,y in [(-125,-125),(65,-122),(-120,65),(76,64)]:cube(x,y,54,53,60 if x<0 else 93)
            pts=[iso(-120,0),iso(120,0)];c.line(pts,INK,12);c.line(pts,CREAM,5)
            x,y=iso(-148+280*t,0);icon(c,plan["subject"],x,y-40,1.3)
            x,y=iso(120,0);icon(c,plan["target"],x+12,y-22,.67)
    else:
        c.ellipse(270,480,204,204,"#faedcf"); c.ellipse(270,480,178,178,"#eabf8a")
        c.ellipse(135,400,93,93,CREAM);c.ellipse(405,595,93,93,MINT)
        icon(c,plan["subject"],135,400,1.2);icon(c,plan["target"],405,595,1.2)
        c.line([(187,452),(337,555)],INK,12);c.poly([(337,555),(304,550),(323,525)],INK)
        # A visible token represents a transfer, not a camera or text animation.
        u=(t*1.5)%1
        x=190+147*u;y=450+108*u
        c.ellipse(x,y,54,54,INK);c.ellipse(x,y,48,48,GOLD)
        if plan["subject"]=="battery":
            c.poly([(x+4,y-33),(x-24,y+5),(x-4,y+5),(x-9,y+33),(x+25,y-9),(x+6,y-9)],CREAM)
        else:
            token={"train":"person","volcano":"lava","wallet":"coin","camera":"shield"}.get(plan["subject"],plan["target"])
            icon(c,token,x,y,.68)
    if style=="character" and plan["subject"] in ("camera","glasses"):
        return c.image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return c.image

def render_explainer(plan,target,size,seconds):
    """30 native vector raster frames/s, bounded per shot; no external media."""
    plan=validate_explainer(plan)
    if not .8<=seconds<=MAX_SHOT_SECONDS or any(type(v) is not int or v<=0 or v%2 or v>1920 for v in size):
        raise ValueError("Explainer shot exceeds render limits")
    n=round(seconds*FPS); cut=cut_frame(plan,seconds);deadline=time.monotonic()+90
    w,h=size; target=Path(target)
    cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-threads","2","-preset","veryfast","-crf","23","-pix_fmt","yuv420p",str(target)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for i in range(n):
            if time.monotonic()>deadline:raise TimeoutError("Explainer render budget exceeded")
            if cut is None:
                image=draw_frame(plan,size,i/max(1,n-1))
            elif i<cut:
                # First composition reaches the contact phase before editorial cut.
                contact={"fit":.64,"observe":.94,"consult":.69}[plan["action"]]
                image=draw_frame(plan,size,contact*i/max(1,cut-1))
            else:
                image=performance_detail(plan,size,(i-cut)/max(1,n-cut-1))
            proc.stdin.write(image.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=max(1,deadline-time.monotonic())):raise RuntimeError("Explainer encoding failed")
        if not target.is_file() or not 0<target.stat().st_size<=80*1024*1024:raise ValueError("Explainer output exceeded byte limit")
    except BaseException:
        proc.kill();proc.wait();target.unlink(missing_ok=True);raise
    return n
