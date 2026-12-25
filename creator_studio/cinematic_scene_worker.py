"""Trusted Blender worker for original full-frame 3D documentary shots."""
import bpy
import math
import random
import sys
import json
from pathlib import Path
from mathutils import Vector

def build_pipe_scene(scene):
    def mat(name, color, metal=0, rough=.4):
        m=bpy.data.materials.new(name); m.use_nodes=True
        p=m.node_tree.nodes.get('Principled BSDF')
        p.inputs['Base Color'].default_value=(*color,1)
        p.inputs['Metallic'].default_value=metal
        p.inputs['Roughness'].default_value=rough
        return m
    steel=mat('Weathered iron',(.085,.105,.12),.82,.32)
    edge=mat('Machined bronze',(.42,.19,.065),.8,.27)
    dark=mat('Wet concrete',(.035,.045,.052),.05,.92)
    nodes=dark.node_tree.nodes
    tex=nodes.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=38;tex.inputs['Detail'].default_value=4
    ramp=nodes.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].color=(.012,.02,.025,1);ramp.color_ramp.elements[1].color=(.065,.075,.08,1)
    dark.node_tree.links.new(tex.outputs['Fac'],ramp.inputs[0]);dark.node_tree.links.new(ramp.outputs[0],nodes.get('Principled BSDF').inputs['Base Color'])
    db=nodes.new('ShaderNodeBump');db.inputs['Strength'].default_value=.35;db.inputs['Distance'].default_value=.08
    dark.node_tree.links.new(tex.outputs['Fac'],db.inputs['Height']);dark.node_tree.links.new(db.outputs['Normal'],nodes.get('Principled BSDF').inputs['Normal'])
    water=mat('Moving water',(.012,.19,.22),.25,.18)
    foam=mat('Reflected water highlights',(.48,.86,.78),.15,.24)
    p=water.node_tree.nodes.get('Principled BSDF')
    p.inputs['Coat Weight'].default_value=.35
    # Physical surface geometry is animated; additional fine texture changes
    # with the mesh's changing coordinates, not an overlay on a photograph.
    n=water.node_tree.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value=8; n.inputs['Detail'].default_value=3
    bump=water.node_tree.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=.24; bump.inputs['Distance'].default_value=.045
    water.node_tree.links.new(n.outputs['Fac'],bump.inputs['Height'])
    water.node_tree.links.new(bump.outputs['Normal'],p.inputs['Normal'])
    def mesh(name, verts, faces, material):
        m=bpy.data.meshes.new(name); m.from_pydata(verts,[],faces); m.update()
        o=bpy.data.objects.new(name,m); scene.collection.objects.link(o); o.data.materials.append(material)
        for f in m.polygons: f.use_smooth=True
        return o
    def cube(name, loc, scale, material):
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
        o=bpy.context.object; o.name=name; o.dimensions=scale
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        o.data.materials.append(material)
        bevel=o.modifiers.new('Worn edges','BEVEL'); bevel.width=.035; bevel.segments=2
        return o
    def shell(name,x0,x1,r0,r1,a0,a1,material):
        v=[]
        N=64
        for x,r in [(x0,r0),(x1,r0),(x1,r1),(x0,r1)]:
            v.extend((x,r*math.cos(a0+(a1-a0)*i/N),r*math.sin(a0+(a1-a0)*i/N)) for i in range(N+1))
        faces=[]
        for k in range(4):
            j=(k+1)%4
            for i in range(N): faces.append((k*(N+1)+i,k*(N+1)+i+1,j*(N+1)+i+1,j*(N+1)+i))
        faces.extend([(0,N+1,2*(N+1),3*(N+1)),(N,2*N+1,3*N+2,4*N+3)])
        return mesh(name,v,faces,material)
    # Open cutaway facing camera: front upper quadrant removed to expose flow.
    angle0=-math.pi; angle1=math.pi/2
    shell('Pipe cutaway',-4.8,4.8,1.02,1.20,angle0,angle1,steel)
    for x in (-3.9,-1.55,1.55,3.9):
        shell('Flange',x-.11,x+.11,1.18,1.38,angle0,angle1,edge)
        for i in range(9):
            a=angle0+(angle1-angle0)*i/8
            bpy.ops.mesh.primitive_cylinder_add(vertices=6,radius=.09,depth=.16,location=(x-.15,1.29*math.cos(a),1.29*math.sin(a)),rotation=(0,math.pi/2,0))
            bpy.context.object.data.materials.append(steel)
    # The straight cut lips catch warm light and clarify the cross-section.
    for a in (angle0,angle1):
        cube('Cut metal lip',(0,1.11*math.cos(a),1.11*math.sin(a)),(9.65,.08,.10),edge)
    cube('Concrete tunnel floor',(0,0,-1.5),(30,20,.35),dark)
    cube('Tunnel rear wall',(0,3.0,3.7),(30,.35,12),dark)
    for x in (-4,-2,0,2,4):
        cube('Support rib',(x,2.76,1.2),(.17,.24,5.4),steel)
    # Longitudinal surface fills the bottom of the open pipe. Wave vertices
    # move independently with time, and reflected details advect downstream.
    NX,NY=112,32
    grid=[(-4.76+9.52*i/NX,-.94+1.88*j/NY) for i in range(NX+1) for j in range(NY+1)]
    faces=[(i*(NY+1)+j,i*(NY+1)+j+1,(i+1)*(NY+1)+j+1,(i+1)*(NY+1)+j) for i in range(NX) for j in range(NY)]
    surf=mesh('Dynamic water surface',[(x,y,0) for x,y in grid],faces,water)
    # A lower translucent-looking body avoids a flat floating plane.
    shell('Water body',-4.76,4.76,.15,.98,math.pi,math.tau,water)
    rng=random.Random(38)
    drops=[]
    for i in range(110):
        x=rng.uniform(-4.7,4.7); y=rng.uniform(-.82,.82); phase=rng.uniform(0,math.tau); radius=rng.uniform(.018,.055)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8,ring_count=4,radius=radius)
        o=bpy.context.object; o.data.materials.append(foam); o.scale=(2.1,.72,.3)
        drops.append((o,x,y,phase))
    def wave(x,y,t):
        return -.12 + .105*math.sin(5*x-7*t+2*y)+.052*math.sin(10*x-13*t-5*y)+.035*math.sin(12*y+3*x-8*t)
    def update(t, speed):
        tt=t*speed
        for v,(x,y) in zip(surf.data.vertices,grid): v.co.z=wave(x,y,tt)
        surf.data.update()
        for o,x,y,phase in drops:
            px=-4.65+(x+4.65+tt*(1.4+.25*math.sin(phase)))%9.3
            py=y+.025*math.sin(tt*3+phase)
            o.location=(px,py,wave(px,py,tt)+.025)
    return update

def run(job):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=12;s.cycles.use_denoising=False
    s.render.threads_mode='FIXED';s.render.threads=6
    s.render.resolution_x,s.render.resolution_y=job['size'];s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB'
    s.world=bpy.data.worlds.new('Tunnel ambient');s.world.use_nodes=True
    s.world.node_tree.nodes['Background'].inputs[0].default_value=(.10,.17,.22,1)
    s.world.node_tree.nodes['Background'].inputs[1].default_value=.17
    def aim(o,loc): o.rotation_euler=(Vector(loc)-o.location).to_track_quat('-Z','Y').to_euler()
    def light(name,loc,target,energy,color,size):
        d=bpy.data.lights.new(name,'AREA');d.energy=energy;d.color=color;d.shape='DISK';d.size=size
        o=bpy.data.objects.new(name,d);s.collection.objects.link(o);o.location=loc;aim(o,target)
    light('Warm industrial overhead',(-3,-2,5),(0,0,0),1800,(1,.66,.38),4)
    light('Blue tunnel fill',(3,-3,2),(0,0,0),1200,(.28,.75,1),3.5)
    light('Surface reflections',(0,1,4),(0,0,0),1700,(.58,.9,1),2.5)
    light('Rim',(-5,2,2),(0,0,0),1100,(1,.47,.22),2)
    update=build_pipe_scene(s)
    data=bpy.data.cameras.new('Documentary camera');cam=bpy.data.objects.new('Documentary camera',data);s.collection.objects.link(cam);s.camera=cam
    fps=job['fps'];cut=job['cut_fraction']*job['seconds']
    for i in job.get('sample_frames',range(job['frames'])):
        t=i/fps;update(t,job['flow_speed'])
        if t<cut:
            p=t/cut;cam.location=(-4.9+.6*p,-6.9+.5*p,4.5);aim(cam,(0,0,0));data.lens=43
        else:
            p=(t-cut)/(job['seconds']-cut);cam.location=(2.7-.9*p,-4.1,3.0+.12*p);aim(cam,(.65+.5*p,0,-.05));data.lens=43
        s.render.filepath=str(Path(job['output'])/f'frame-{i:04}.png')
        bpy.ops.render.render(write_still=True)

if __name__=='__main__':
    run(json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text()))
