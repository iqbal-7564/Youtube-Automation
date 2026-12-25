"""Optional offline physically-lit CPU hero render; run with Blender -b -t 4 -P ... -- output.png."""
import bpy, math, random, sys
from mathutils import Vector
out=sys.argv[sys.argv.index('--')+1]
random.seed(9)
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
scene=bpy.context.scene
def mat(name,color,metal=0,rough=.35,em=0):
    m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
    b=m.node_tree.nodes.get('Principled BSDF');b.inputs['Base Color'].default_value=(*color,1);b.inputs['Metallic'].default_value=metal;b.inputs['Roughness'].default_value=rough
    if em: b.inputs['Emission Color'].default_value=(*color,1);b.inputs['Emission Strength'].default_value=em
    return m
board=mat('Deep blue solder mask',(.015,.055,.07),.24,.32)
gold=mat('Gold plated traces',(.65,.33,.075),.82,.27)
copper=mat('Rose copper',(.38,.125,.035),.75,.34)
dark=mat('Graphite ceramic',(.026,.035,.045),.45,.24)
silicon=mat('Silicon wafer',(.13,.35,.4),.78,.24)
glow=mat('Electric cyan',(.025,.65,.85),.15,.25,2)
white=mat('Ceramic component',(.32,.38,.43),.2,.48)
def cube(n,loc,dim,m,b=.02):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=n;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(m)
    if b: mod=o.modifiers.new('Machined edges','BEVEL');mod.width=b;mod.segments=2;o.modifiers.new('Normals','WEIGHTED_NORMAL')
    return o
def trace(x1,y1,x2,y2,m=gold,z=.17,w=.035):
    d=math.hypot(x2-x1,y2-y1)
    o=cube('Conductor',((x1+x2)/2,(y1+y2)/2,z),(d,w,.018),m,0)
    o.rotation_euler[2]=math.atan2(y2-y1,x2-x1)
cube('PCB',(0,0,-.02),(14,14,.32),board,.09)
cube('Chip package',(0,0,.32),(4.6,4.6,.38),dark,.12)
cube('Exposed die',(0,0,.58),(3.1,3.1,.16),silicon,.06)
for i in range(12):
    a=-1.98+i*.36
    for side in [-1,1]:
        cube('Bond contact',(a,side*2.23,.49),(.17,.44,.10),gold,.025)
        cube('Bond contact',(side*2.23,a,.49),(.44,.17,.10),gold,.025)
        far=side*(3.0+random.random()*2.8)
        trace(a,side*2.45,a,side*2.95,gold);trace(a,side*2.95,a+side*.28,side*3.27,gold);trace(a+side*.28,side*3.27,a+side*.28,far,gold)
        trace(side*2.45,a,side*2.95,a,copper);trace(side*2.95,a,side*3.27,a+side*.28,copper);trace(side*3.27,a+side*.28,far,a+side*.28,copper)
for i in range(15):
    x=-1.32+i*.19
    for j in range(15):
        y=-1.32+j*.19
        cube('Die interconnect',(x,y,.68),(.12,.12,.026),glow if ((i*7+j*5)%29==0) else (gold if (i+j)%4==0 else dark),.006)
for i in range(35):
    x=random.uniform(-5.9,5.9);y=random.uniform(-5.9,5.9)
    if abs(x)<3.5 and abs(y)<3.5: continue
    cube('Surface mount resistor',(x,y,.26),(.34,.18,.19),white,.025)
    for dx in [-.15,.15]:cube('End cap',(x+dx,y,.25),(.10,.20,.17),gold,.016)
def point(obj,target): obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add(location=(6,-8,9));cam=bpy.context.object;point(cam,(0,0,.33));cam.data.type='PERSP';cam.data.lens=46;scene.camera=cam
def light(name,loc,energy,color,size):
    bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.name=name;o.data.energy=energy;o.data.color=color;o.data.shape='DISK';o.data.size=size;point(o,(0,0,0))
light('Cool softbox',(-5,-3,7),1800,(.22,.70,1),7)
light('Warm rim',(5,4,5),2100,(1,.48,.18),5)
light('Fill',(0,-5,4),800,(.55,.78,1),5)
scene.world.color=(.08,.08,.08)
scene.render.engine='CYCLES';scene.cycles.samples=24;scene.cycles.use_denoising=False;scene.cycles.device='CPU'
scene.render.resolution_x=900;scene.render.resolution_y=1250;scene.render.resolution_percentage=100
scene.view_settings.view_transform='AgX';scene.render.image_settings.file_format='PNG';scene.render.filepath=out
bpy.ops.render.render(write_still=True)
