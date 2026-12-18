"""Fixed-camera, symbolic original mechanisms. Run with Blender, not Python."""
import sys
import math
from pathlib import Path
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from creator_studio.mechanism_3d import recipe, circuit_choreography, shutter_choreography, FRAMES, FPS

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
scene.cycles.max_bounces = 2
scene.cycles.glossy_bounces = 1
scene.cycles.diffuse_bounces = 1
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
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.35,.45,.58,1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = .45

def mat(name, color, metal=0., emission=0.):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*color,1)
    m.use_nodes=True
    n=m.node_tree.nodes.get("Principled BSDF")
    n.inputs["Base Color"].default_value=(*color,1)
    n.inputs["Metallic"].default_value=metal
    n.inputs["Roughness"].default_value=.48
    n.inputs["Emission Color"].default_value=(*color,1)
    n.inputs["Emission Strength"].default_value=emission
    return m

navy=mat("midnight",(.025,.055,.09),.25)
slate=mat("slate",(.14,.23,.30),.3)
metal=mat("brushed silver",(.53,.62,.68),.25)
gold=mat("copper contacts",(.74,.35,.08),.25)
green=mat("circuit substrate",(.025,.24,.18),.2)
teal=mat("energy illustration",(.04,.85,.54),.1,3.)
white=mat("ceramic",(.84,.89,.93),.1)
blue=mat("battery casing",(.035,.25,.62),.08)
black=mat("terminal insulation",(.045,.055,.065),.0)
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
    # Illustrative two-terminal DC circuit. The supply docks, then the
    # marked conventional-current direction runs out and back. Not an
    # electron-motion simulation or a literal semiconductor schematic.
    choreography=circuit_choreography()
    box("circuit board",(0,.45,.10),(3.0,3.4,.19),green,.10)
    for trace in choreography["traces"]:
        x=trace["x"]
        box("copper trace",(x,.38,.24),(.23,2.35,.06),gold,.02)
        box("connector",(x,choreography["contact_y"],.32),(.36,.38,.20),metal,.04)
        box("load contact",(x,1.52,.30),(.38,.40,.15),metal,.04)
    if target=="chip":
        box("chip package",(0,1.52,.40),(1.74,.98,.34),navy,.10)
        box("die",(0,1.52,.60),(.88,.64,.085),metal,.04)
        for x in (-1.,1.):
            for y in (1.18,1.40,1.62,1.84):
                box("chip pin",(x,y,.29),(.32,.10,.13),gold,.02)
        # Explicit conductors under the package extend into its contacts.
        for x in (-.62,.62):
            box("package terminal",(x,1.10,.30),(.24,.32,.14),gold,.02)
    else:
        box("lamp base",(0,1.52,.39),(1.65,.72,.33),metal)
        ball("lamp",(0,1.52,.92),.54,white)
    # A recognizable battery pack with polarity bars molded onto its casing.
    # Every part moves together; the terminals meet the board contacts.
    start_y=choreography["start_y"]
    end_y=choreography["dock_y"]
    dock=choreography["dock_frame"]
    parts=[
        box("battery body",(0,start_y,.66),(1.86,1.45,.85),blue,.14),
        box("battery end cap",(0,start_y+.62,.66),(1.79,.20,.77),black,.06),
        box("battery top panel",(0,start_y,1.10),(1.54,1.12,.06),slate,.04),
    ]
    for trace in choreography["traces"]:
        x=trace["x"]
        parts.append(box("battery terminal",(x,start_y+choreography["terminal_offset_y"],.36),(.32,.32,.20),gold,.04))
        parts.append(box("polarity horizontal",(x,start_y+.28,1.15),(.28,.07,.035),white,.012))
    for trace in choreography["traces"]:
        if trace["polarity"]=="+":
            parts.append(box("positive vertical",(trace["x"],start_y+.28,1.15),(.07,.28,.035),white,.012))
    for ob in parts:
        x,y,z=ob.location
        # Smooth physical docking occupies the first 2.5 seconds.
        move(ob,[(1,(x,y,z)),(dock,(x,y+end_y-start_y,z)),(FRAMES,(x,y+end_y-start_y,z))])
    # Large directional chevrons make the explanatory signal legible.
    # They represent current direction, not individual moving charges.
    for trace in choreography["traces"]:
        x,direction=trace["x"],trace["direction"]
        y0,y1=trace["start_y"],trace["end_y"]
        for side in (-1,1):
            arrow=box("current direction arrow",(x+side*.14,y0,-.55),(.13,.48,.10),teal,.025)
            arrow.rotation_euler.z=side*direction*.65
            move(arrow,[(1,(x+side*.14,y0,-.55)),(dock-1,(x+side*.14,y0,-.55)),
                         (dock,(x+side*.14,y0,.38)),(FRAMES,(x+side*.14,y1,.38))])
    if target=="bulb":
        lamp=bpy.data.objects["lamp"]
        glow=mat("lamp glow",(.95,.68,.16),0,0)
        lamp.data.materials[0]=glow
        socket=glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    else:
        die=bpy.data.objects["die"]; glow=mat("powered die",(.1,.73,.53),.25,0)
        die.data.materials[0]=glow
        socket=glow.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"]
    for f,v in [(1,0),(dock,0),(42,1.8),(FRAMES,1.8)]:
        socket.default_value=v;socket.keyframe_insert(data_path="default_value",frame=f)
elif mechanism=="recording":
    # An original conceptual camera module, stationary lens and moving opaque
    # mechanical cover. The indicator represents an illustrative interlock.
    plan=shutter_choreography()
    lx=plan["lens_x"]
    body=box("camera enclosure",(0,0,.40),(4.9,2.8,.70),slate,.20)
    box("inset camera face",(0,0,.79),(4.55,2.45,.12),navy,.15)
    glass=mat("blue optical glass",(.035,.16,.24),.65)
    rubber=mat("opaque shutter",(.12,.16,.20),.35)
    red=mat("recording indicator",(.95,.045,.025),0,2.)
    def disc(name,x,y,z,r,depth,material):
        bpy.ops.mesh.primitive_cylinder_add(vertices=64,radius=r,depth=depth,location=(x,y,z))
        ob=bpy.context.object;ob.name=name;ob.data.materials.append(material)
        bevel=ob.modifiers.new("machined edge","BEVEL");bevel.width=.025;bevel.segments=3
        for polygon in ob.data.polygons:polygon.use_smooth=True
        return ob
    disc("lens bezel",lx,0,.91,.78,.20,metal)
    disc("lens dark ring",lx,0,1.025,.69,.06,black)
    disc("optical surface",lx,0,1.06,.58,.07,glass)
    disc("inner optical element",lx,0,1.105,.30,.05,glass)
    for y in (-.87,.87):
        box("stationary shutter guide",(.40,y,1.04),(3.80,.13,.16),metal,.03)
    # The opaque panel travels across the guides, never through the lens.
    start=plan["open_x"]; end=plan["closed_x"]
    cover=box("opaque sliding shutter",(start,0,1.24),(2*plan["shutter_half_width"],1.64,.20),rubber,.10)
    pieces=[cover]
    for xoff in (-.32,-.16,0,.16,.32):
        pieces.append(box("machined grip",(start+xoff,0,1.36),(.075,.78,.055),metal,.021))
    for ob in pieces:
        x,y,z=ob.location
        move(ob,[(1,(x,y,z)),(plan["start_frame"],(x,y,z)),
                 (plan["closed_frame"],(x+end-start,y,z)),(FRAMES,(x+end-start,y,z))])
    disc("indicator bezel",1.92,-1.02,.91,.18,.09,metal)
    lamp=disc("recording indicator",1.92,-1.02,.981,.135,.06,red)
    node=red.node_tree.nodes["Principled BSDF"]
    for f,v in [(1,2.),(plan["closed_frame"]-1,2.),(plan["closed_frame"],0.),(FRAMES,0.)]:
        socket=node.inputs["Emission Strength"];socket.default_value=v;socket.keyframe_insert(data_path="default_value",frame=f)
        socket=node.inputs["Base Color"];socket.default_value=(.95,.045,.025,1) if v else (.09,.015,.012,1);socket.keyframe_insert(data_path="default_value",frame=f)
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
area("key",(-3,-4,7),1400,(.90,.95,1),5)
area("rim",(4,2,5),900,(1,.82,.59),4)
area("fill",(0,4,6),800,(.72,.85,1),5)
bpy.ops.object.camera_add(location=(1.7,-5.3,10))
camera=bpy.context.object;aim(camera,(0,-.60,.25));camera.data.type="ORTHO";camera.data.ortho_scale=8.4
if mechanism=="recording":
    camera.location=(.15,-3.1,10)
    aim(camera,(0,0,.7))
    camera.rotation_euler.rotate_axis("Z", math.pi/2)
    camera.data.ortho_scale=6.6
scene.camera=camera
bpy.ops.render.render(animation=True)

