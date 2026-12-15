"""Original studio product render, executed only inside Blender."""
import bpy
import sys
import math
from mathutils import Vector
from pathlib import Path

out = Path(sys.argv[sys.argv.index("--")+1]).resolve()
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)

def material(name,color,metal=0,rough=.3):
    m=bpy.data.materials.new(name)
    m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1)
    p.inputs["Metallic"].default_value=metal
    p.inputs["Roughness"].default_value=rough
    return m

frame=material("Graphite",(.035,.045,.055),.65,.22)
lens=material("Tinted optical surface",(.07,.16,.22),.35,.12)
floor=material("Studio slate",(.025,.032,.045),.15,.4)

def cube(name,loc,scale,mat,bevel=.05):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object
    obj.name=name
    obj.dimensions=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    mod=obj.modifiers.new("Rounded edges","BEVEL")
    mod.width=bevel
    mod.segments=4
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    if hasattr(obj.data, "use_auto_smooth"):
        obj.data.use_auto_smooth = True
    obj.modifiers.new("Normals","WEIGHTED_NORMAL")
    obj.data.materials.append(mat)
    return obj

for x in (-.76,.76):
    bpy.ops.mesh.primitive_torus_add(major_radius=.59,minor_radius=.065,location=(x,0,1.05),rotation=(math.pi/2,0,0))
    obj=bpy.context.object
    obj.scale=(1.1,.72,1)
    obj.data.materials.append(frame)
    for p in obj.data.polygons: p.use_smooth=True
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,location=(x,.015,1.05))
    obj=bpy.context.object
    obj.scale=(.60,.035,.40)
    obj.data.materials.append(lens)
    for p in obj.data.polygons: p.use_smooth=True
cube("Bridge",(0,0,1.17),(.34,.14,.12),frame)
for x in (-1.42,1.42):
    cube("Temple",(x,.8,1.12),(.15,1.65,.15),frame)
cube("Camera module",(1.37,-.10,1.27),(.19,.13,.19),frame)
cube("Stage",(0,0,-.12),(200,200,.2),floor)
def aim(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()
def light(loc,power,color,size):
    bpy.ops.object.light_add(type="AREA",location=loc)
    obj=bpy.context.object
    obj.data.energy=power
    obj.data.color=color
    obj.data.shape="DISK"
    obj.data.size=size
    aim(obj,(0,.3,1))
light((1,-4,5),700,(.8,.9,1),4)
light((-4,2,3),900,(.35,.65,1),3)
light((3,3,4),1100,(1,.7,.4),3)
bpy.ops.object.camera_add()
cam=bpy.context.object
scene=bpy.context.scene
scene.camera=cam
scene.render.engine="CYCLES"
scene.cycles.device="CPU"
scene.cycles.max_bounces=4
scene.cycles.use_denoising=False  # Ubuntu Blender lacks OpenImageDenoiser
scene.cycles.samples=16
scene.render.threads_mode="FIXED"
scene.render.threads=2
scene.render.resolution_x=540
scene.render.resolution_y=960
scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG"
scene.world.color=(.12,.12,.12)
out.mkdir(parents=True,exist_ok=True)
for i,(loc,target,focal) in enumerate([((4,-6,3),(0,.3,1),52),((-3,-5,2),(0,.4,1),58),((2,-3,2),(1.1,0,1.2),75),((0,-5,2),(0,.2,1),58)]):
    cam.location=loc
    aim(cam,target)
    cam.data.lens=focal
    scene.render.filepath=str(out/f"studio-{i}.png")
    print(f"Rendering studio composition {i}", flush=True)
    bpy.ops.render.render(write_still=True)

# Additional independent engineering compositions, not reused glasses shots.
board=material("Circuit substrate",(.025,.16,.11),.2,.35)
gold=material("Contacts",(.65,.38,.09),.8,.28)
for obj in list(bpy.data.objects):
    if obj.type=="MESH" and obj.name!="Stage":
        bpy.data.objects.remove(obj,do_unlink=True)
cube("Circuit substrate",(0,0,.55),(2.5,1.65,.12),board)
for x in (-.8,0,.8):
    cube("Integrated circuit",(x,0,.69),(.48,.58,.15),frame)
    for j in range(7):
        for sign in (-1,1):
            cube("Contact",(x+(j-3)*.06,sign*.36,.64),(.025,.15,.035),gold,.008)
for i,loc,target,focal in [(4,(3,-4,4),(0,0,.55),58),(5,(1,-2,2),(.8,0,.69),75)]:
    cam.location=loc
    aim(cam,target)
    cam.data.lens=focal
    scene.render.filepath=str(out/f"studio-{i}.png")
    bpy.ops.render.render(write_still=True)
import json
(out/"manifest.json").write_text(json.dumps([{"file":f"studio-{i}.png","tags":tags,"source":f"original:studio-composition-{i}","photographer":"Creator Studio AI","license":"original","visual_type":"studio_3d"} for i,tags in enumerate(("smart glasses","eyeglasses","camera lens","augmented reality headset","printed circuit board","microchip"))]))

# Opt-in bounded camera animation prototype; stills remain the default.
if "--animate" in sys.argv[sys.argv.index("--")+2:]:
    scene.cycles.samples=12
    args = sys.argv[sys.argv.index("--animate")+1:]
    width, height, fps = map(int, args[:3]) if args else (540, 960, 12)
    if (width, height, fps) not in ((540, 960, 12), (720, 1280, 18)):
        raise ValueError("Unsupported bounded animation profile")
    scene.render.resolution_x=width
    scene.render.resolution_y=height
    scene.render.resolution_percentage=100
    scene.render.fps=fps
    scene.frame_start=1
    scene.frame_end=2*fps
    cam.data.lens=58
    for frame_number, loc in [(1,(3,-4,4)),(fps,(2.5,-4.3,3.7)),(2*fps,(1.8,-4.5,3.4))]:
        scene.frame_set(frame_number)
        cam.location=loc
        aim(cam,(0,0,.55))
        cam.keyframe_insert(data_path="location",frame=frame_number)
        cam.keyframe_insert(data_path="rotation_euler",frame=frame_number)
    animation_dir=out/"animation"
    animation_dir.mkdir(exist_ok=True)
    scene.render.filepath=str(animation_dir/"board-")
    bpy.ops.render.render(animation=True)
