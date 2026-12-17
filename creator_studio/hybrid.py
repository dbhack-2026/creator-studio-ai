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
    if not isinstance(value,dict) or set(value) not in ({"intent","subject","target"},{"intent","subject","target","action"},{"intent","subject","target","mechanism"},{"intent","subject","target","environment"}):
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
        if intent!="interaction" or not isinstance(action,str) or action not in INTERACTION_ACTIONS:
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
        c=Canvas(size,"#e0e8ef")
        c.rect(45,185,450,485,"#f4f0e2",25)
        # Recording control: moving switch corresponds to a visible indicator.
        c.rect(127,260,286,178,INK,23)
        c.rect(148,280,244,138,"#345465",12)
        c.ellipse(270,349,57,57,"#102a38")
        c.ellipse(270,349,39,39,TEAL)
        c.ellipse(258,338,16,16,MINT)
        stopped=t>=.55
        c.ellipse(366,302,13,13,"#8da5a3" if stopped else "#e15c4e")
        c.rect(111,484,168,66,"#8da5a3" if stopped else "#e15c4e",32)
        x=249-108*_ease((t-.18)/.37)
        c.ellipse(x,517,25,25,CREAM)
        _label(c,270,224,"RECORDING OFF" if stopped else "RECORDING ON",INK)
        # Shield is a protection symbol, not a claim of guaranteed privacy.
        icon(c,"shield",383,534,1.04)
        if not stopped:
            c.line([(350,586),(416,586)],"#b2a99b",4)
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
    n=round(seconds*FPS);deadline=time.monotonic()+90
    w,h=size; target=Path(target)
    cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-threads","2","-preset","veryfast","-crf","23","-pix_fmt","yuv420p",str(target)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for i in range(n):
            if time.monotonic()>deadline:raise TimeoutError("Explainer render budget exceeded")
            proc.stdin.write(draw_frame(plan,size,i/max(1,n-1)).tobytes())
        proc.stdin.close()
        if proc.wait(timeout=max(1,deadline-time.monotonic())):raise RuntimeError("Explainer encoding failed")
        if not target.is_file() or not 0<target.stat().st_size<=80*1024*1024:raise ValueError("Explainer output exceeded byte limit")
    except BaseException:
        proc.kill();proc.wait();target.unlink(missing_ok=True);raise
    return n
