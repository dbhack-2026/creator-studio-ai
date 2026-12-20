"""Trusted Blender worker: procedural geometry for abstract studio diagrams.

Invoked only by studio_schematic with a bounded JSON job, never user scripts,
models, URLs or text. Blender's Python environment supplies bpy.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def render(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.resolution_x = scene.render.resolution_y = 420
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.world = bpy.data.worlds.new("Studio ambient")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.12,.16,.22,1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = .35

    def material(name, color, metallic, roughness):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        p = m.node_tree.nodes.get("Principled BSDF")
        p.inputs["Base Color"].default_value = (*color,1)
        p.inputs["Metallic"].default_value = metallic
        p.inputs["Roughness"].default_value = roughness
        return m

    teal = material("Ceramic turquoise", (.025,.48,.42), .32,.27)
    gold = material("Brushed copper", (.92,.33,.075), .65,.29)
    steel = material("Graphite alloy", (.13,.20,.28), .68,.34)
    silver = material("Satin silver", (.58,.68,.76), .62,.28)

    def finish(obj, mat, bevel=.045):
        obj.data.materials.append(mat)
        b = obj.modifiers.new("Rounded machining edges", "BEVEL")
        b.width = bevel
        b.segments = 3
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
        for poly in obj.data.polygons:
            poly.use_smooth = True
        return obj

    def cube(loc, dims, mat, bevel=.045):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
        obj = bpy.context.object
        obj.dimensions = dims
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        return finish(obj,mat,bevel)

    def cylinder(loc, radius, depth, mat, axis=False):
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=radius, depth=depth,
            location=loc, rotation=(0,math.pi/2,0) if axis else (0,0,0))
        return finish(bpy.context.object,mat)

    def sphere(loc, radius, mat):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=radius, location=loc)
        return finish(bpy.context.object,mat,.005)

    def aim(obj, target):
        obj.rotation_euler = (Vector(target)-obj.location).to_track_quat("-Z","Y").to_euler()

    def light(name, pos, color, power, radius):
        d = bpy.data.lights.new(name,"AREA")
        d.color, d.energy, d.shape, d.size = color,power,"DISK",radius
        obj=bpy.data.objects.new(name,d)
        scene.collection.objects.link(obj)
        obj.location=pos
        aim(obj,(0,0,0))

    light("Key",(-3,-4,6),(1,.88,.76),950,4)
    light("Fill",(4,-2,3),(.64,.82,1),650,3.5)
    light("Rim",(1,4,5),(.52,.9,1),1150,3)
    data=bpy.data.cameras.new("Studio orthographic")
    camera=bpy.data.objects.new("Studio orthographic",data)
    scene.collection.objects.link(camera)
    scene.camera=camera
    camera.location=(2.6,-6.5,5.0)
    aim(camera,(0,0,.12))
    data.type="ORTHO"
    data.ortho_scale=5.25

    motion = job["motion"]
    starts = job["starts"]
    def smooth(t):
        t=max(0,min(1,t))
        return t*t*(3-2*t)

    if motion == "rotation":
        cylinder((0,0,-.24),1.58,.27,steel)
        cylinder((0,0,-.06),1.40,.18,silver)
        cylinder((0,0,.08),1.22,.16,steel)
        rotor=bpy.data.objects.new("Rotating group",None)
        scene.collection.objects.link(rotor)
        for k in range(5):
            a=k*math.tau/5
            blade=cube((.71*math.cos(a),.71*math.sin(a),.28),(1.03,.30,.26),
                       gold if k==0 else teal,.09)
            blade.rotation_euler.z=a+.18
            blade.parent=rotor
        hub=cylinder((0,0,.31),.36,.32,silver)
        hub.parent=rotor
        def move(t,p):
            rotor.rotation_euler.z=math.tau*p
    elif motion == "separation":
        # Two assemblies slide on a shared axle, not a real product design.
        cylinder((0,0,0),.20,3.65,silver,True)
        groups=[]
        for sign,mat in [(-1,teal),(1,gold)]:
            group=bpy.data.objects.new("Sliding assembly",None)
            scene.collection.objects.link(group)
            for offset,radius,depth,material_ in [(.0,.74,.68,mat),(.37,.57,.10,steel),(-.37,.60,.10,silver)]:
                obj=cylinder((sign*offset,0,0),radius,depth,material_,True)
                obj.parent=group
            for k in range(6):
                a=k*math.tau/6
                obj=cylinder((sign*.44,.43*math.cos(a),.43*math.sin(a)),.06,.09,silver,True)
                obj.parent=group
            groups.append((sign,group))
        def move(t,p):
            for sign,group in groups:
                group.location.x=sign*(.49+.91*smooth(p))
    elif motion == "stage_progression":
        n=len(starts)
        coords=[-1.42+2.84*i/(n-1) for i in range(n)]
        cube((0,0,-.26),(3.8,1.02,.24),steel,.12)
        cube((0,0,-.055),(3.25,.17,.15),silver)
        for x in coords:
            cylinder((x,0,.02),.40,.15,steel)
            cylinder((x,0,.14),.32,.14,teal)
        token=sphere((coords[0],0,.52),.27,gold)
        def move(t,p):
            k=min(n-2,max(i for i,x in enumerate(starts) if x<=t))
            f=smooth((t-starts[k])/max(.001,starts[k+1]-starts[k]))
            token.location.x=coords[k]+(coords[k+1]-coords[k])*f
    else:
        raise ValueError("Unknown studio motion")

    for i in range(job["frames"]):
        t=i/job["fps"]
        move(t,min(1,i/max(1,job["frames"]-1)))
        scene.render.filepath=str(Path(job["output"])/f"native-{i:04}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[sys.argv.index("--")+1]).read_text()))
