"""Fixed-camera, symbolic original mechanisms. Run with Blender, not Python."""
import math
import sys
from pathlib import Path
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from creator_studio.mechanism_3d import recipe, FRAMES, FPS

folder, mechanism, subject, target = sys.argv[sys.argv.index("--")+1:]
recipe(dict(mechanism=mechanism, subject=subject, target=target))
folder = Path(folder)
if not folder.is_dir() or any(folder.iterdir()):
    raise ValueError("Fresh output directory required")

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 12
scene.cycles.max_bounces = 3
scene.cycles.use_denoising = False
scene.render.threads_mode = "FIXED"
scene.render.threads = 2
scene.render.resolution_x = 360
scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = FRAMES
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(folder / "frame-")
scene.world.color = (.12,.12,.12)

def mat(name, color, metal=0., emission=0.):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*color,1)
    m.use_nodes=True
    n=m.node_tree.nodes.get("Principled BSDF")
    n.inputs["Base Color"].default_value=(*color,1)
    n.inputs["Metallic"].default_value=metal
    n.inputs["Roughness"].default_value=.32
    n.inputs["Emission Color"].default_value=(*color,1)
    n.inputs["Emission Strength"].default_value=emission
    return m

navy=mat("midnight",(.025,.055,.09),.25)
slate=mat("slate",(.14,.23,.30),.3)
metal=mat("brushed silver",(.53,.62,.68),.7)
gold=mat("copper contacts",(.74,.35,.08),.55)
green=mat("circuit substrate",(.025,.24,.18),.2)
teal=mat("energy illustration",(.04,.85,.54),.1,3.)
white=mat("ceramic",(.84,.89,.93),.1)
def box(name,loc,size,material,bevel=.05):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    ob=bpy.context.object; ob.name=name; ob.dimensions=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    ob.data.materials.append(material)
    if bevel:
        mod=ob.modifiers.new("rounded edges","BEVEL");mod.width=bevel;mod.segments=3
        ob.modifiers.new("weighted normals","WEIGHTED_NORMAL")
    return ob

def ball(name,loc,r,material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12,radius=r,location=loc)
    ob=bpy.context.object;ob.name=name;ob.data.materials.append(material)
    for p in ob.data.polygons:p.use_smooth=True
    return ob

def move(ob, points):
    for f, loc in points:
        ob.location=loc;ob.keyframe_insert(data_path="location",frame=f)

box("studio floor",(0,0,-.23),(200,200,.4),navy)
if mechanism=="power":
    box("circuit board",(0,0,.10),(3.45,3.4,.19),green,.12)
    for x in (-1.25,1.25):
        box("rail",(x,0,.23),(.13,2.9,.05),gold,.02)
    # Two physical conductors, each with visibly distinct contacts.
    for x in (-.42,.42):
        box("copper trace",(x,.15,.24),(.15,2.2,.08),gold,.02)
        box("connector",(x,-.95,.29),(.27,.35,.14),metal,.04)
    if target=="chip":
        box("chip package",(0,.98,.39),(1.45,.97,.32),navy,.10)
        box("die",(0,.98,.58),(.62,.48,.085),metal,.04)
        for x in (-.84,.84):
            for y in (.64,.87,1.10,1.33):
                box("chip pin",(x,y,.29),(.3,.10,.13),gold,.02)
    else:
        box("lamp base",(0,.98,.37),(.73,.62,.31),metal)
        ball("lamp",(0,.98,.82),.42,white)
    # The battery visibly docks along the board. No camera motion.
    battery=box("battery body",(0,-2.90,.60),(1.55,1.30,.75),metal,.12)
    cap=box("battery top",(0,-2.90,1.0),(1.40,1.15,.11),slate,.06)
    parts=[battery,cap]
    for x in (-.42,.42):
        parts.append(box("battery terminal",(x,-2.14,.39),(.28,.25,.25),gold,.03))
    for ob in parts:
        x,y,z=ob.location
        move(ob,[(1,(x,y,z)),(25,(x,y+1.19,z)),(48,(x,y+1.19,z))])
    # Symbolic indicators travel along both traces after the connection.
    for j,x in enumerate((-.42,.42)):
        pulse=ball("symbolic energy indicator",(x,-.95,.35),.16,teal)
        move(pulse,[(1,(x,-.95,-.8)),(25,(x,-.95,-.8)),(26,(x,-.95,.35)),(48,(x,1.0,.35))])
    # Material changes only after contact, rather than pre-lit decoration.
    if target=="bulb":
        lamp=bpy.data.objects["lamp"]
        glow=mat("lamp glow",(.95,.68,.16),0,0)
        lamp.data.materials[0]=glow
        socket=glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    else:
        die=bpy.data.objects["die"]; glow=mat("powered die",(.1,.73,.53),.4,0)
        die.data.materials[0]=glow
        socket=glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for f,v in [(1,0),(31,0),(48,2.5)]:
        socket.default_value=v;socket.keyframe_insert(data_path="default_value",frame=f)
else:
    # Original railway model: train enters a stationary platform.
    for x in (-.48,.48):
        box("rail",(x,0,.14),(.12,7,.17),metal,.02)
    for y in range(-3,4):
        box("sleeper",(0,y,.05),(1.65,.23,.12),slate,.03)
    box("platform",(1.34,.75,.25),(1.30,4.2,.5),slate)
    box("platform edge",(.76,.75,.52),(.13,4.2,.04),gold,.01)
    parts=[box("carriage",(0,-3.25,.77),(1.05,2.20,1.1),white,.18),
           box("roof",(0,-3.25,1.36),(1.02,1.9,.22),slate,.08)]
    for y in (-3.92,-3.25,-2.60):
        parts.append(box("window",(.535,y,.93),(.035,.43,.40),navy,.025))
    parts.append(box("front window",(0,-2.14,1.0),(.70,.04,.42),navy,.03))
    for ob in parts:
        x,y,z=ob.location
        move(ob,[(1,(x,y,z)),(42,(x,y+4.1,z)),(48,(x,y+4.1,z))])

def aim(ob,point):
    ob.rotation_euler=(Vector(point)-ob.location).to_track_quat("-Z","Y").to_euler()
def area(name,pos,power,color,size):
    bpy.ops.object.light_add(type="AREA",location=pos)
    l=bpy.context.object;l.name=name;l.data.energy=power;l.data.color=color;l.data.shape="DISK";l.data.size=size
    aim(l,(0,0,0))
area("key",(-3,-4,7),1200,(.80,.90,1),4)
area("rim",(4,2,5),1000,(1,.63,.32),3)
area("fill",(0,4,6),650,(.48,.75,1),4)
bpy.ops.object.camera_add(location=(3,-7,9))
camera=bpy.context.object;aim(camera,(0,-.35,.25));camera.data.type="ORTHO";camera.data.ortho_scale=7.5
scene.camera=camera
bpy.ops.render.render(animation=True)
