"""Original studio product render, executed only inside Blender."""
import bpy
import sys
import math
import json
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
batch = "--subject-motion" in sys.argv[sys.argv.index("--")+2:]
shots = []
extended = batch and "--extended-motion" in sys.argv[sys.argv.index("--")+2:]
if batch:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from subject_motion import render_subject_clip
    from studio_fixture_direction import GLASSES_REVEAL, CHIP_ASSEMBLY, PHONE_REVEAL, LENS_ASSEMBLY, LENS_ALIGN_AND_SEAT
    if "--animate" not in sys.argv or tuple(sys.argv[sys.argv.index("--animate")+1:][:3]) != ("540", "960", "12"):
        raise ValueError("Subject batch requires bounded draft profile")
    (out/"animation").mkdir(exist_ok=True)

frame_plan = {}
if "--frame-plan" in sys.argv:
    from studio_fixture_direction import MOTION_ASSETS
    frame_plan = json.loads(sys.argv[sys.argv.index("--frame-plan")+1])
    if (not extended or set(frame_plan) != set(MOTION_ASSETS) or
            any(type(n) is not int or not 18 <= n <= 48 for n in frame_plan.values()) or
            sum(frame_plan.values()) > 96):
        raise ValueError("Invalid bounded adaptive animation plan")

def subject_shot(index, objects, pivot, keyframes):
    if not batch:
        return
    if len(shots) >= (4 if extended else 3):
        raise ValueError("Subject animation budget exceeded")
    prefix = f"shot-{index}-"
    asset_id = f"original:studio-composition-{index}"
    frame_count = frame_plan.get(asset_id, 24)
    samples = scene.cycles.samples
    try:
        scene.cycles.samples = 12
        render_subject_clip(scene, objects, pivot, keyframes, 12, out/"animation"/prefix, frame_count)
    finally:
        scene.cycles.samples = samples
    shots.append({"asset_id": asset_id, "prefix": prefix, "frame_count": frame_count})
for i,(loc,target,focal) in enumerate([((4,-6,3),(0,.3,1),52),((-3,-5,2),(0,.4,1),58),((2,-3,2),(1.1,0,1.2),75),((0,-5,2),(0,.2,1),58)]):
    cam.location=loc
    aim(cam,target)
    cam.data.lens=focal
    scene.render.filepath=str(out/f"studio-{i}.png")
    print(f"Rendering studio composition {i}", flush=True)
    bpy.ops.render.render(write_still=True)

if batch:
    cam.location=(4,-6,3)
    aim(cam,(0,.3,1))
    cam.data.lens=40
    subject_shot(0, [o for o in bpy.data.objects if o.type=="MESH" and o.name!="Stage"],
                 (0,.35,1.05), GLASSES_REVEAL)


if extended:
    # Independent optical cutaway. Do not reuse the wide glasses mesh as a
    # macro lens shot. Keep a stationary housing and move only the front
    # element and its retaining ring along the optical axis.
    saved = [o for o in bpy.data.objects if o.type == "MESH" and o.name != "Stage"]
    for obj in saved:
        obj.hide_render = True
    before_optics = set(bpy.data.objects)
    chrome = material("Lens retaining ring", (.26,.33,.38), .83,.24)
    optical = material("Lens element", (.08,.32,.45), .45,.12)
    def ring(name, y, radius, thickness, mat):
        bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=thickness,
            location=(0,y,1.05), rotation=(math.pi/2,0,0), major_segments=48, minor_segments=12)
        obj = bpy.context.object
        obj.name = name
        obj.data.materials.append(mat)
        for poly in obj.data.polygons:
            poly.use_smooth = True
        return obj
    for y in (.16,.35,.54):
        ring("Stationary lens housing", y, .59, .10, frame)
    ring("Rear retaining ring", .58, .46, .06, chrome)
    ring("Front retaining ring", .04, .48, .065, chrome)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, location=(0,.04,1.05))
    element = bpy.context.object
    element.name = "Optical element"
    element.scale = (.46,.10,.46)
    element.data.materials.append(optical)
    for poly in element.data.polygons:
        poly.use_smooth = True
    moving = [element, bpy.data.objects["Front retaining ring"]]
    cam.location=(3.6,-5,2.6)
    aim(cam,(-.20,-.36,1.05) if frame_plan else (0,-.20,1.05))
    cam.data.lens=52 if frame_plan else 48
    scene.render.filepath=str(out/"studio-2.png")
    bpy.ops.render.render(write_still=True)
    subject_shot(2, moving, (0,.04,1.05), LENS_ALIGN_AND_SEAT if frame_plan else LENS_ASSEMBLY)
    for obj in set(bpy.data.objects)-before_optics:
        bpy.data.objects.remove(obj,do_unlink=True)
    for obj in saved:
        obj.hide_render = False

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
if batch:
    cam.location=(3,-4,4)
    aim(cam,(0,0,.75))
    cam.data.lens=58
    subject_shot(4, [o for o in bpy.data.objects if o.name.startswith("Integrated circuit")],
                 (0,0,.69), CHIP_ASSEMBLY)
# Independent original phone composition, after the board stills.
# Hide rather than delete the board so the existing animation can restore it.
board_objects = [obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name != "Stage"]
for obj in board_objects:
    obj.hide_render = True
before_phone = set(bpy.data.objects)
screen = material("Screen glass", (.035,.13,.19), .3,.16)
accent = material("Interface accents", (.12,.55,.65), .15,.35)
cube("Phone chassis",(0,0,1.05),(1.0,.16,1.85),frame,.075)
cube("Touch display",(0,-.09,1.05),(.89,.025,1.65),screen,.035)
for j in range(4):
    cube("Interface tile",(0,-.11,1.48-j*.25),(.68,.015,.16),accent,.025)
cam.location=(2.1,-5,2.6)
aim(cam,(0,0,1.05))
cam.data.lens=58
scene.render.filepath=str(out/"studio-6.png")
bpy.ops.render.render(write_still=True)
if batch:
    subject_shot(6, [o for o in set(bpy.data.objects)-before_phone if o.type=="MESH"],
                 (0,0,1.05), PHONE_REVEAL)
for obj in set(bpy.data.objects)-before_phone:
    obj.hide_render=True
for obj in board_objects:
    obj.hide_render=False
# Composition labels describe framing, not a unique asset number.
subjects = ("smart glasses", "eyeglasses", "camera lens", "augmented reality headset",
            "printed circuit board", "microchip", "mobile phone")
compositions = ("product-three-quarter", "product-three-quarter", "macro-detail",
                "front-product", "top-down-engineering", "macro-detail", "product-three-quarter")
(out/"manifest.json").write_text(json.dumps([
    {"file": f"studio-{i}.png", "tags": tags, "source": f"original:studio-composition-{i}",
     "photographer": "Creator Studio AI", "license": "original", "visual_type": "studio_3d",
     "composition_id": composition}
    for i, (tags, composition) in enumerate(zip(subjects, compositions))]))

# Opt-in bounded camera animation prototype; stills remain the default.
if batch:
    (out/"animation"/"manifest.json").write_text(json.dumps(shots))
elif "--animate" in sys.argv[sys.argv.index("--")+2:]:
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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from camera_motion import apply_camera_path
    from studio_fixture_direction import BOARD_CAMERA_PATH
    apply_camera_path(scene, cam, aim, BOARD_CAMERA_PATH, fps)
    animation_dir=out/"animation"
    animation_dir.mkdir(exist_ok=True)
    scene.render.filepath=str(animation_dir/"board-")
    bpy.ops.render.render(animation=True)
