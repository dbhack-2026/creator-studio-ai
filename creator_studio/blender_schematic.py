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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cinematic_direction import reveal_pose
from object_choreography import assembly_poses, lid_tray_poses, gate_cart_poses


def render(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    cinematic=job.get("look")=="cinematic"
    scene.cycles.samples = 24 if cinematic else 16
    if cinematic:
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = .035
    scene.cycles.use_denoising = False
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.resolution_x = scene.render.resolution_y = job.get("native_size",420)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.world = bpy.data.worlds.new("Studio ambient")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (.12,.16,.22,1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = .19 if cinematic else .35

    def material(name, color, metallic, roughness):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        p = m.node_tree.nodes.get("Principled BSDF")
        p.inputs["Base Color"].default_value = (*color,1)
        p.inputs["Metallic"].default_value = metallic
        p.inputs["Roughness"].default_value = roughness
        return m

    if cinematic:
        teal = material("Deep enamel", (.012,.25,.22), .55,.26)
        gold = material("Amber alloy", (.62,.21,.035), .68,.25)
        steel = material("Dark anodized alloy", (.055,.075,.095), .55,.30)
        silver = material("Satin nickel", (.40,.48,.55), .70,.24)
    else:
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

    if cinematic:
        light("Key softbox",(-3,-4,6),(1,.86,.71),1100,3.5)
        light("Cool fill",(4,-3,2),(.56,.76,1),440,4)
        light("Warm rim",(1,4,3),(1,.60,.28),1050,2.5)
        light("Top strip",(-2,2,6),(.58,.86,1),650,3.5)
    else:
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

    model=job.get("model")
    if model == "component_assembly":
        # Original conceptual modular assembly, not a real product or mechanism.
        assembly_poses(starts,job["duration"],0.)
        cube((0,0,-.22),(3.24,1.66,.28),steel,.08)
        for x in (-.66,.66):
            cube((x,0,-.065),(1.08,1.05,.08),silver,.04)
        for x in (-1.48,1.48):
            for y in (-.69,.69):
                cube((x,y,.155),(.15,.15,.47),steel,.025)
        actors={}
        for name,mat in (("left",teal),("right",gold)):
            group=bpy.data.objects.new("Independent module "+name,None)
            scene.collection.objects.link(group)
            body=cube((0,0,0),(1.04,.98,.30),mat,.06)
            body.parent=group
            cap=cube((0,0,.17),(.73,.73,.06),silver,.035)
            cap.parent=group
            actors[name]=group
        # Open perimeter frame, leaving both modules visible after closure.
        cover=bpy.data.objects.new("Open assembly cover",None)
        scene.collection.objects.link(cover)
        for y in (-.72,.72):
            bar=cube((0,y,0),(3.23,.18,.16),silver,.045)
            bar.parent=cover
        for x in (-1.52,1.52):
            bar=cube((x,0,0),(.19,1.28,.16),silver,.04)
            bar.parent=cover
        actors["cover"]=cover
        data.ortho_scale=5.7
        def move(t,p):
            for name,location in assembly_poses(starts,job["duration"],t).items():
                actors[name].location=location
    elif model in ("lid_tray", "gate_cart"):
        # Two separately timed actors on independent local pose tracks.
        # Fixed camera and base preserve visible phase ordering.
        actors={}
        def actor(name, origin):
            obj=bpy.data.objects.new("Choreographed "+name,None)
            scene.collection.objects.link(obj)
            actors[name]=(obj,Vector(origin))
            return obj
        if model=="lid_tray":
            poses=lid_tray_poses
            cube((0,0,-.38),(2.55,1.65,.18),steel,.06)
            for x in (-1.19,1.19):
                cube((x,0,-.02),(.16,1.65,.60),silver,.035)
            for y in (-.75,.75):
                cube((0,y,-.02),(2.23,.15,.60),silver,.035)
            lid=actor("lid",(0,.82,.34))
            cube((0,-.82,0),(2.55,1.64,.15),teal,.045).parent=lid
            cube((0,-1.26,.12),(.62,.14,.11),silver,.03).parent=lid
            tray=actor("tray",(0,0,0))
            cube((0,0,0),(1.92,.96,.16),gold,.055).parent=tray
            for x in (-.91,.91):
                cube((x,0,.10),(.10,.96,.18),gold,.025).parent=tray
            for y in (-.43,.43):
                cube((0,y,.10),(1.72,.10,.18),gold,.025).parent=tray
            camera.location=(3.3,-6.8,4.7)
            aim(camera,(0,0,.42))
            data.ortho_scale=5.4
        else:
            poses=gate_cart_poses
            cube((0,0,-.23),(3.10,5.55,.22),steel,.10)
            for x in (-1.14,1.14):
                cube((x,0,.54),(.23,.25,1.52),silver,.04)
            for x in (-.58,.58):
                cube((x,0,-.105),(.035,5.40,.025),silver,.006)
            gate=actor("gate",(-1.02,0,0))
            for z in (.28,.75,1.18):
                cube((1.02,0,z),(2.04,.12,.12),teal,.025).parent=gate
            for x in (.07,1.96):
                cube((x,0,.74),(.13,.13,1.10),teal,.025).parent=gate
            for x in (.52,1.02,1.52):
                cube((x,0,.74),(.075,.095,.95),teal,.02).parent=gate
            cart=actor("cart",(0,0,0))
            cube((0,0,.22),(.74,.60,.35),gold,.055).parent=cart
            cube((0,0,.45),(.60,.47,.12),silver,.03).parent=cart
            for x in (-.34,.34):
                for y in (-.19,.19):
                    cylinder((x,y,.08),.14,.09,steel,True).parent=cart
            camera.location=(4.4,-6.5,5.2)
            aim(camera,(0,0,.19))
            data.ortho_scale=7.1
        poses(starts,job["duration"],0.)
        def move(t,p):
            for name,(pos,rot) in poses(starts,job["duration"],t).items():
                obj,origin=actors[name]
                obj.location=origin+Vector(pos)
                obj.rotation_euler=rot
    elif model == "seed_germination":
        # Symbolic soil cross-section: no species, scale or actual growth rate.
        # Root/shoot are revealed along distinct paths, not translated tokens.
        if len(starts) != 3:
            raise ValueError("Seed germination requires three stages")
        earth=material("Cut soil",(.19,.085,.035),0,.9)
        earth_top=material("Topsoil",(.27,.135,.055),0,.85)
        seed_mat=material("Seed coat",(.66,.35,.095),0,.48)
        root_mat=material("Young root",(.88,.66,.34),0,.6)
        shoot_mat=material("Young shoot",(.11,.46,.055),0,.46)
        leaf_mat=material("Cotyledon",(.19,.63,.045),0,.38)
        # Soil front is a cutaway plane. The visible root lies just in front,
        # representing the underground region without transparent artifacts.
        cube((0,.21,-.54),(3.72,.88,1.58),earth,.08)
        cube((0,.21,.27),(3.72,.88,.13),earth_top,.05)
        # Soft organic flecks, deterministic and not individual soil particles.
        for i,(x,z) in enumerate(((-1.42,-.17),(-.91,-.89),(.97,-.47),
                                   (1.45,-1.02),(.69,.03),(-1.31,-.69))):
            ob=sphere((x,-.25,z),.052,earth_top)
            ob.scale=(1.5,.5,.8)
        seed=sphere((0,-.39,.02),.24,seed_mat)
        seed.scale=(1.38,.70,.87)
        seed.rotation_euler.y=-.27

        def growing_curve(name, points, mat, depth):
            cr=bpy.data.curves.new(name,"CURVE")
            cr.dimensions="3D";cr.resolution_u=16
            cr.bevel_depth=depth;cr.bevel_resolution=3
            cr.use_fill_caps=True
            spline=cr.splines.new("BEZIER")
            spline.bezier_points.add(len(points)-1)
            for i,(bp,co) in enumerate(zip(spline.bezier_points,points)):
                bp.co=co;bp.handle_left_type="AUTO";bp.handle_right_type="AUTO"
                bp.radius=1-.75*i/(len(points)-1)
            obj=bpy.data.objects.new(name,cr);scene.collection.objects.link(obj)
            cr.materials.append(mat)
            return obj

        root=growing_curve("Primary root",[(.06,-.48,-.10),(.17,-.52,-.36),
            (.05,-.53,-.70),(.15,-.53,-1.08)],root_mat,.072)
        branch=growing_curve("Root branch",[(.08,-.53,-.64),(-.13,-.53,-.79),
            (-.40,-.53,-.93)],root_mat,.038)
        shoot=growing_curve("Emerging shoot",[(-.08,-.47,.13),(-.19,-.47,.40),
            (-.06,-.45,.80),(.02,-.43,1.25)],shoot_mat,.072)
        leaves=[]
        for sign in (-1,1):
            ob=sphere((.02,-.43,1.25),.36,leaf_mat)
            ob.rotation_euler.y=sign*-.48
            leaves.append((sign,ob))
        # Fixed more front-on view exposes the root path through the section.
        camera.location=(.8,-7,3.1)
        aim(camera,(0,0,.05))
        data.ortho_scale=4.8

        def move(t,p):
            hydrate=smooth(t/max(.001,starts[1]))
            seed.scale=(1.38+.17*hydrate,.70+.10*hydrate,.87+.12*hydrate)
            root_progress=smooth((t-starts[1])/max(.001,starts[2]-starts[1]))
            end=max(starts[2]+.001,(job["frames"]-1)/job["fps"])
            final_progress=(t-starts[2])/max(.001,end-starts[2])
            # Finish the stem before unfolding leaves at its actual tip.
            shoot_progress=smooth(final_progress/.72)
            root.data.bevel_factor_end=root_progress
            root.hide_render=root_progress<.002
            side=smooth((root_progress-.58)/.42)
            branch.data.bevel_factor_end=side
            branch.hide_render=side<.002
            shoot.data.bevel_factor_end=shoot_progress
            shoot.hide_render=shoot_progress<.002
            leaf_progress=smooth((final_progress-.72)/.28)
            for sign,ob in leaves:
                ob.hide_render=leaf_progress<.002
                ob.location=(.02+sign*.30*leaf_progress,-.43,1.25+.10*leaf_progress)
                ob.scale=(max(.001,leaf_progress),max(.001,.36*leaf_progress),max(.001,.16*leaf_progress))
    elif model == "network_relay":
        # Illustrative network stages, not a physical circuit or actual
        # packet protocol. A single marker moves from node to node at
        # the estimated spoken stage boundaries.
        count=len(starts)
        coords=[Vector((x,y,.31)) for x,y in (
            [(-1.38,-.48),(1.38,.48)] if count==2 else
            [(-1.38,-.58),(0,.60),(1.38,-.58)])]
        cube((0,0,-.29),(4.15,2.30,.22),steel,.12)
        dim=material("Inactive indicator",(.045,.105,.12),.25,.35)
        active=material("Active indicator",(.025,.42,.27),.18,.23)
        ap=active.node_tree.nodes.get("Principled BSDF")
        ap.inputs["Emission Color"].default_value=(.025,.70,.36,1)
        ap.inputs["Emission Strength"].default_value=.65
        packet_mat=material("Moving packet",(.85,.26,.025),.35,.25)
        pp=packet_mat.node_tree.nodes.get("Principled BSDF")
        pp.inputs["Emission Color"].default_value=(1,.35,.025,1)
        pp.inputs["Emission Strength"].default_value=.45

        def cable(a,b,radius,mat):
            delta=b-a
            bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=radius,depth=delta.length,
                                               location=(a+b)/2)
            obj=bpy.context.object
            obj.rotation_euler=delta.to_track_quat("Z","Y").to_euler()
            return finish(obj,mat,.008)

        # Links and edge traces are explicit relationships between the
        # bounded stage nodes. There are no invented extra network hops.
        links=[]
        for a,b in zip(coords,coords[1:]):
            aa,bb=a.copy(),b.copy()
            aa.z=bb.z=.04
            cable(aa,bb,.085,silver)
            aa.z=bb.z=.105
            links.append(cable(aa,bb,.035,dim))
        lamps=[]
        for pos in coords:
            x,y,_=pos
            cube((x,y,-.045),(.86,.72,.21),silver,.07)
            cube((x,y,.095),(.77,.64,.20),teal,.06)
            lamps.append(cube((x,y,.215),(.57,.44,.055),dim,.04))
            for dx in (-.29,.29):
                for dy in (-.23,.23):
                    cylinder((x+dx,y+dy,.22),.035,.04,silver)
            cube((x,y-.22,.246),(.36,.075,.045),silver,.013)
        packet=cube(tuple(coords[0]+Vector((0,0,.12))),(.35,.31,.24),packet_mat,.055)
        def move(t,p):
            stage=max(i for i,x in enumerate(starts) if x<=t)
            k=min(count-2,stage)
            f=smooth((t-starts[k])/max(.001,starts[k+1]-starts[k]))
            point=coords[k].lerp(coords[k+1],f)
            point.z+=.12+.11*math.sin(math.pi*f)
            packet.location=point
            packet.rotation_euler.z=math.pi/4+.45*math.sin(math.pi*f)
            for i,lamp in enumerate(lamps):
                lamp.data.materials[0]=active if i==stage else dim
            for i,link in enumerate(links):
                link.data.materials[0]=active if i<stage or (i==k and f>0) else dim
    elif motion in ("hinge_open", "hinge_close"):
        # The moving panel is parented to its hinge rather than spun
        # about its centre. Stationary frame, constant camera and light.
        # No real device dimensions or opening speed are implied.
        pivot=bpy.data.objects.new("Fixed hinge pivot",None)
        scene.collection.objects.link(pivot)
        if model in ("lid_open", "lid_close"):
            # Open container with an edge-hinged lid moving upward.
            cube((0,0,-.36),(2.48,1.55,.18),steel,.055)
            for x in (-1.15,1.15):
                cube((x,0,-.02),(.16,1.55,.60),silver,.035)
            for y in (-.70,.70):
                cube((0,y,-.02),(2.18,.15,.60),silver,.035)
            pivot.location=(0,.76,.34)
            panel=cube((0,-.76,0),(2.48,1.52,.15),teal,.045)
            panel.parent=pivot
            handle=cube((0,-1.19,.12),(.62,.14,.11),gold,.035)
            handle.parent=pivot
            camera.location=(3.0,-6.2,4.6)
            aim(camera,(0,0,.25))
            data.ortho_scale=4.9
            axis="x"
            sign=-1
        else:
            # Upright frame; door opens around the left vertical edge.
            cube((0,0,-.12),(2.84,1.25,.20),steel,.06)
            for x in (-1.24,1.24):
                cube((x,0,1.13),(.21,.26,2.44),silver,.04)
            cube((0,0,2.35),(2.63,.26,.20),silver,.035)
            pivot.location=(-1.10,-.02,0)
            panel=cube((1.10,-.08,1.12),(2.16,.16,2.21),teal,.045)
            panel.parent=pivot
            handle=cube((1.88,-.23,1.14),(.22,.18,.14),gold,.035)
            handle.parent=pivot
            camera.location=(4.2,-7,4.0)
            aim(camera,(0,-.3,1.06))
            data.ortho_scale=5.8
            axis="z"
            sign=-1
        def move(t,p):
            amount=smooth(p)
            if motion=="hinge_close":
                amount=1-amount
            setattr(pivot.rotation_euler,axis,sign*math.pi*.46*amount)
    elif model in ("spoked_wheel", "turbine_rotor"):
        # Isolated conceptual close-up, with a stationary axle/support.
        # Geometry, scale and rotation speed are illustrative, not engineering data.
        cube((0,0,-.39),(2.0,1.15,.20),steel,.09)
        cylinder((0,0,-.15),.30,.42,steel)
        rotor=bpy.data.objects.new("Rotating subject",None)
        scene.collection.objects.link(rotor)
        if model == "spoked_wheel":
            bpy.ops.mesh.primitive_torus_add(major_segments=64,minor_segments=16,
                location=(0,0,.22),major_radius=1.23,minor_radius=.15)
            rim=finish(bpy.context.object,steel,.025)
            rim.parent=rotor
            for k in range(8):
                a=k*math.tau/8
                spoke=cube((.67*math.cos(a),.67*math.sin(a),.22),
                           (1.08,.105,.10),gold if k==0 else silver,.025)
                spoke.rotation_euler.z=a
                spoke.parent=rotor
            hub=cylinder((0,0,.22),.32,.23,teal)
        else:
            # Three tapered, swept blades on an isolated rotor hub. The
            # blade outline is extruded; no fabricated airfoil performance.
            outline=[(.25,-.12),(.64,-.19),(1.18,-.14),(1.66,.01),
                     (1.57,.13),(.96,.23),(.45,.18)]
            n=len(outline)
            for k in range(3):
                verts=[(x,y,z) for z in (.10,.23) for x,y in outline]
                faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]
                faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
                mesh=bpy.data.meshes.new("Swept blade")
                mesh.from_pydata(verts,[],faces);mesh.update()
                blade=bpy.data.objects.new("Rotor blade",mesh)
                scene.collection.objects.link(blade)
                finish(blade,gold if k==0 else silver,.035)
                blade.rotation_euler.z=k*math.tau/3
                blade.parent=rotor
            hub=sphere((0,0,.17),.37,teal)
            hub.scale.z=.72
        hub.parent=rotor
        data.ortho_scale=4.85
        def move(t,p):
            rotor.rotation_euler.z=math.tau*p
    elif model == "gear_pair":
        # Two toothed bodies on distinct axes, counter-rotating in an
        # illustrative equal ratio. Not an engineering-grade gear simulation.
        cube((0,0,-.36),(3.95,2.05,.22),steel,.12)
        gears=[]
        teeth=12
        for j, x in enumerate((-0.87,.87)):
            cylinder((x,0,-.12),.37,.24,silver)
            group=bpy.data.objects.new("Gear assembly",None)
            scene.collection.objects.link(group)
            group.location=(x,0,0)
            # Build the closed extruded tooth outline as a single mesh.
            angles=[]; radii=[]
            for k in range(teeth):
                for offset,r in ((-.5,.76),(-.27,.76),(-.19,.94),(.19,.94),(.27,.76)):
                    angles.append((k+offset)*math.tau/teeth);radii.append(r)
            n=len(angles)
            verts=[(r*math.cos(a),r*math.sin(a),z)
                   for z in (.02,.29) for a,r in zip(angles,radii)]
            faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]
            faces += [(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
            mesh=bpy.data.meshes.new("Extruded gear outline")
            mesh.from_pydata(verts,[],faces);mesh.update()
            wheel=bpy.data.objects.new("Toothed wheel",mesh)
            scene.collection.objects.link(wheel)
            wheel.parent=group
            finish(wheel,teal if j==0 else silver,.025)
            hub=cylinder((0,0,.31),.29,.20,gold if j==0 else steel)
            hub.parent=group
            # A contrasting marker makes angular motion visible.
            marker=cylinder((.57,0,.30),.10,.08,gold if j==1 else silver)
            marker.parent=group
            gears.append(group)
        def move(t,p):
            gears[0].rotation_euler.z=math.tau*p
            gears[1].rotation_euler.z=math.pi/teeth-math.tau*p
    elif model == "transport_channel":
        # Open channel and moving cargo, with visible source and destination.
        # Does not assert a real pipeline design or imply fluid simulation.
        n=len(starts)
        coords=[-1.45+2.9*i/(n-1) for i in range(n)]
        cube((0,0,-.28),(4.12,1.20,.23),steel,.10)
        cube((0,0,-.08),(3.86,.75,.13),silver,.035)
        for y in (-.48,.48):
            cube((0,y,.11),(3.84,.14,.33),teal,.035)
        for i,x in enumerate(coords):
            cube((x,0,-.005),(.53,.70,.055),gold if i==n-1 else steel,.02)
            for y in (-.57,.57):
                cylinder((x,y,.27),.12,.10,silver)
        token=cube((coords[0],0,.16),(.43,.43,.35),gold,.07)
        stripe=cube((0,0,.18),(.10,.40,.027),silver,.01)
        stripe.parent=token
        def move(t,p):
            k=min(n-2,max(i for i,x in enumerate(starts) if x<=t))
            f=smooth((t-starts[k])/max(.001,starts[k+1]-starts[k]))
            token.location.x=coords[k]+(coords[k+1]-coords[k])*f
    elif model == "layer_stack":
        # Exploded assembly with three real depth-separated layers.
        cube((0,0,-.70),(2.65,1.75,.20),steel,.10)
        layers=[]
        for j in range(3):
            group=bpy.data.objects.new("Layer assembly",None)
            scene.collection.objects.link(group)
            plate=cube((0,0,0),(2.38,1.46,.17),[silver,teal,gold][j],.07)
            plate.parent=group
            for x in (-.92,.92):
                for y in (-.51,.51):
                    stud=cylinder((x,y,.105),.09,.07,steel)
                    stud.parent=group
            if j==1:
                for x in (-.45,0,.45):
                    rib=cube((x,0,.12),(.11,.74,.10),silver,.025)
                    rib.parent=group
            layers.append(group)
        def move(t,p):
            for j,group in enumerate(layers):
                group.location.z=-.46+j*(.25+.51*smooth(p))
    elif motion == "rotation":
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

    # Retain the model's authored reference camera and light energies.
    base_location=camera.location.copy()
    base_scale=data.ortho_scale
    # Model-specific focus, including the organic cutaway if explicitly requested.
    target=Vector((0,0,.05 if model=="seed_germination" else .12))
    light_names=("Key softbox","Cool fill","Warm rim") if cinematic else ("Key","Fill","Rim")
    light_tracks=[(bpy.data.lights[name],bpy.data.lights[name].energy) for name in light_names]
    for i in range(job["frames"]):
        t=i/job["fps"]
        p=min(1,i/max(1,job["frames"]-1))
        move(t,p)
        if job.get("camera") == "arc":
            # A small true camera orbit, never 2D zoom or assumed action.
            angle=.22+.33*smooth(p)
            camera.location=(7*math.sin(angle),-7*math.cos(angle),5.0)
            aim(camera,(0,0,.12))
        elif job.get("camera") == "story_reveal":
            yaw, scale, key, fill, rim=reveal_pose(starts,job["duration"],t)
            x,y,z=base_location
            camera.location=(x*math.cos(yaw)-y*math.sin(yaw),
                             x*math.sin(yaw)+y*math.cos(yaw),z)
            data.ortho_scale=base_scale*scale
            aim(camera,target)
            for (lamp,energy),gain in zip(light_tracks,(key,fill,rim)):
                lamp.energy=energy*gain
        scene.render.filepath=str(Path(job["output"])/f"native-{i:04}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    render(json.loads(Path(sys.argv[sys.argv.index("--")+1]).read_text()))
