"""Offline realistic scene plates for a semiconductor mini-documentary.
   blender -b -t 7 -P vm_v3/blender_documentary.py -- /absolute/plates
"""
import bpy, math, sys, random
from pathlib import Path
from mathutils import Vector
out=Path(sys.argv[sys.argv.index('--')+1]);out.mkdir(parents=True,exist_ok=True)
random.seed(29)
def clear():
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
def mat(n,col,metal=0,rough=.35,emit=0,texture=False):
    m=bpy.data.materials.new(n);m.diffuse_color=(*col,1);m.use_nodes=True
    nodes=m.node_tree.nodes;links=m.node_tree.links;p=nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*col,1);p.inputs['Metallic'].default_value=metal;p.inputs['Roughness'].default_value=rough
    if emit:p.inputs['Emission Color'].default_value=(*col,1);p.inputs['Emission Strength'].default_value=emit
    if texture:
        noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=155;noise.inputs['Detail'].default_value=3
        bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.14;bump.inputs['Distance'].default_value=.027;links.new(noise.outputs['Fac'],bump.inputs['Height']);links.new(bump.outputs['Normal'],p.inputs['Normal'])
    return m
def wood():
    m=mat('Oiled walnut',(.055,.027,.015),.03,.4);n=m.node_tree.nodes;l=m.node_tree.links
    tex=n.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=4;tex.inputs['Detail'].default_value=4
    map=n.new('ShaderNodeMapping');coord=n.new('ShaderNodeTexCoord');map.inputs['Scale'].default_value=(4,85,7)
    l.new(coord.outputs['Generated'],map.inputs['Vector']);l.new(map.outputs['Vector'],tex.inputs['Vector'])
    ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.elements[0].position=.18;ramp.color_ramp.elements[0].color=(.025,.012,.008,1);ramp.color_ramp.elements[1].position=.86;ramp.color_ramp.elements[1].color=(.22,.115,.052,1)
    l.new(tex.outputs['Fac'],ramp.inputs[0]);l.new(ramp.outputs[0],n.get('Principled BSDF').inputs['Base Color'])
    bump=n.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.22;bump.inputs['Distance'].default_value=.05;l.new(tex.outputs['Fac'],bump.inputs['Height']);l.new(bump.outputs[0],n.get('Principled BSDF').inputs['Normal'])
    return m
def cube(n,loc,dim,m,r=.025):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=n;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(m)
    if r:
        mod=o.modifiers.new('Rounded machining','BEVEL');mod.width=r;mod.segments=4;o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return o
def cylinder(n,loc,r,depth,m,rot=(0,0,0)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=r,depth=depth,location=loc,rotation=rot);o=bpy.context.object;o.name=n;o.data.materials.append(m)
    bevel=o.modifiers.new('Edge','BEVEL');bevel.width=min(r*.12,.025);bevel.segments=3;o.modifiers.new('Normals','WEIGHTED_NORMAL');return o
def sphere(n,loc,r,m):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20,ring_count=12,radius=r,location=loc);o=bpy.context.object;o.name=n;o.data.materials.append(m)
    for f in o.data.polygons:f.use_smooth=True
    return o
def rod(n,a,b,r,m):
    v=Vector(b)-Vector(a);o=cylinder(n,(Vector(a)+Vector(b))*.5,r,v.length,m);o.rotation_euler=v.to_track_quat('Z','Y').to_euler();return o
def text_obj(n,text,loc,size,m,align='CENTER'):
    bpy.ops.object.text_add(location=loc);o=bpy.context.object;o.name=n;o.data.body=text;o.data.align_x=align;o.data.size=size;o.data.extrude=0;o.data.materials.append(m);return o
def point(o,loc):o.rotation_euler=(Vector(loc)-o.location).to_track_quat('-Z','Y').to_euler()
def lamp(n,loc,power,col,size,target):
    bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.name=n;o.data.energy=power;o.data.color=col;o.data.shape='DISK';o.data.size=size;point(o,target)
def setup(camera,target, lens=46, focus=None,fstop=6.5):
    sc=bpy.context.scene;sc.render.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=20;sc.cycles.use_denoising=False
    sc.cycles.max_bounces=5;sc.cycles.diffuse_bounces=2;sc.cycles.glossy_bounces=3
    sc.render.resolution_x=864;sc.render.resolution_y=1536;sc.render.resolution_percentage=100
    sc.world.use_nodes=True;sc.world.node_tree.nodes.get('Background').inputs[0].default_value=(.05,.063,.084,1);sc.world.node_tree.nodes.get('Background').inputs[1].default_value=.24
    bpy.ops.object.camera_add(location=camera);c=bpy.context.object;point(c,target);c.data.lens=lens;sc.camera=c
    if focus:
        c.data.dof.use_dof=True;c.data.dof.focus_distance=(Vector(camera)-Vector(focus)).length;c.data.dof.aperture_fstop=fstop
    sc.view_settings.view_transform='AgX';sc.render.image_settings.file_format='PNG';sc.render.film_transparent=False
    return sc
def save(n,sc):
    sc.render.filepath=str(out/(n+'.png'));bpy.ops.render.render(write_still=True)
# Phone on a wood desk. Shaped machined chassis, glass, tiny camera and screen UI.
def phone(close=False):
    clear()
    desk=wood();metal=mat('Anodized graphite aluminum',(.105,.12,.14),.85,.26,texture=True);black=mat('Screen glass',(.006,.009,.012),.15,.12);rim=mat('Reflective edges',(.24,.26,.30),.92,.19)
    display=mat('Display pixels',(.003,.025,.045),.1,.22,.18);white=mat('White lit text',(.7,.83,.88),.05,.35,.65);cyan=mat('Blue lit UI',(.015,.21,.42),.15,.3,.9)
    cube('Desktop',(0,0,-.22),(20,20,.4),desk,.12)
    cube('Phone body',(0,0,.24),(3.0,6.15,.48),metal,.20)
    cube('Thin bevel rim',(0,0,.49),(2.96,6.08,.065),rim,.16)
    cube('Front glass',(0,0,.535),(2.89,6.00,.052),black,.15)
    cube('Display',(0,0,.566),(2.70,5.77,.022),display,.14)
    # Dark photographic-style minimal screen. A small clock and a storage card structure are actual laid-out 3D pixels.
    text_obj('Time','10:24',(0,1.58,.587),.50,white)
    text_obj('Screen status','STORAGE',(0,.45,.589),.16,white)
    cube('Storage progress',(-.30,.12,.587),(1.40,.085,.016),cyan,.035)
    cube('Track',(0,.12,.582),(2.05,.08,.008),rim,.025)
    text_obj('Storage amount','128 GB',(0,-.16,.589),.23,white)
    for y in [-.91,-1.52,-2.13]:
        cube('UI list item',(-.2,y,.587),(1.94,.44,.018),mat('Muted display'+str(y),(.014,.038,.06),.05,.45,.14),.08)
        cube('UI dot',(-.93,y,.60),(.20,.20,.016),cyan,.055)
        cube('UI line',(-.1,y+.04,.60),(.95,.04,.014),white,.005)
        cube('UI small line',(-.27,y-.06,.60),(.61,.035,.014),rim,.005)
    cube('Front camera pill',(0,2.59,.59),(.68,.17,.025),black,.075)
    cylinder('Camera lens',(.19,2.59,.61),.052,.015,rim);cylinder('Camera glass',(.19,2.59,.62),.042,.008,black)
    # Buttons and USB opening-like recess.
    cube('Power key',(1.53,0.99,.26),(.075,.64,.14),rim,.04)
    cube('Volume key',(-1.53,1.13,.30),(.075,.87,.14),metal,.04)
    cube('USB port',(0,-3.078,.24),(.67,.014,.12),black,.04)
    for x in [-1.08,-.9,-.72,.72,.9,1.08]:
        cylinder('Speaker port',(x,-3.075,.25),.035,.022,black,(math.pi/2,0,0))
    # Nearby objects establish real-world scale, soft out of focus.
    ceramic=mat('Porcelain',(.70,.67,.56),.02,.26);coffee=mat('Coffee',(.055,.022,.008),.05,.17)
    cylinder('Coffee mug',(4.35,2.25,.98),.89,1.93,ceramic);cylinder('Coffee surface',(4.35,2.25,1.96),.72,.025,coffee)
    nib=mat('Brushed pen',(.19,.21,.24),.85,.28);rod('Desk pen',(-3.4,-2,0.16),(-2.4,1.3,.16),.095,nib)
    for i in range(4):
        cube('Notebook pages',(-4.2,2.55,.12+i*.03),(2.15,3.0,.029),ceramic,.015)
    cam=(3.8,-7.2,9.2) if not close else (-3.3,-5.4,8.1);target=(0,-.02,.38)
    sc=setup(cam,target,42 if not close else 46,target,4.0)
    lamp('Window softbox',(-4,-1,7),1400,(.73,.84,1),6,target);lamp('Warm edge',(5,4,5),1300,(1,.68,.39),4,target);lamp('Fill',(0,-7,4),500,(.80,.88,1),5,target)
    save('phone_close' if close else 'phone',sc)
# Stylized nanostructure: material surfaces and an insulating central film, not literal microscopy.
def barrier(thin):
    clear();si=mat('Silicon',(.085,.18,.23),.66,.23,texture=True);oxide=mat('Insulating layer',(.55,.24,.05),.30,.26,texture=True);gold=mat('Brushed contacts',(.57,.29,.07),.9,.24,texture=True);dark=mat('Base',(.022,.045,.062),.38,.35);blue=mat('Lattice atoms',(.09,.40,.55),.38,.3);amber=mat('Oxide lattice',(.67,.30,.075),.30,.28)
    d=.38 if thin else 1.20
    cube('Substrate',(0,0,-.24),(9.8,5.2,.48),dark,.10)
    cube('Left semiconductor',(-(4-d/2)/2-d/2,0,.40),(4-d/2,4.7,1.0),si,.08)
    cube('Right semiconductor',((4-d/2)/2+d/2,0,.40),(4-d/2,4.7,1.0),si,.08)
    cube('Insulating barrier',(0,0,.62),(d,4.7,1.43),oxide,.045)
    for i in range(6):
        y=-2.16+i*.86
        cube('Left electrode',(-2.0,y,.99),(2.7,.10,.07),gold,.025)
        cube('Right electrode',(2.0,y,.99),(2.7,.10,.07),gold,.025)
    # A schematic repeating lattice inside each material makes the scale change clear.
    for side in [-1,1]:
        for i in range(5):
            x=side*(d/2+.28+i*.61)
            for j in range(4):
                y=-1.65+j*1.10
                sphere('Silicon lattice',(x,y,1.24),.125,blue)
    for j in range(6):
        sphere('Oxide lattice',(0,-2+j*.8,1.42),.13,amber)
    sc=setup((3.2,-7.1,6.0),(0,0,.70),47,(0,0,.8),8.2)
    lamp('Large blue key',(-5,-4,7),1600,(.31,.74,1),5,(0,0,.4));lamp('Golden edge',(5,3,4),1500,(1,.52,.19),4,(0,0,.3));lamp('Fill',(0,-5,4),750,(.62,.87,1),4,(0,0,.3))
    save('barrier_thin' if thin else 'barrier_thick',sc)
def memory():
    clear();substrate=mat('Silicon base',(.12,.25,.32),.62,.3,texture=True);contact=mat('Machined aluminum contacts',(.42,.49,.54),.84,.23);oxide=mat('Tunnel oxide',(.63,.27,.07),.33,.29);gate=mat('Doped floating gate',(.055,.38,.42),.55,.23);ctrl=mat('Control metal',(.40,.44,.48),.80,.26);bright=mat('Stored charge symbolic',(.025,.65,.8),.2,.3,2);ground=mat('Dark chuck',(.024,.032,.046),.3,.4)
    cube('Wafer chuck',(0,0,-.45),(14,14,.4),ground,.1)
    cube('Silicon substrate',(0,0,.05),(7.5,4.2,.70),substrate,.08)
    for x in [-2.6,2.6]:cube('Source/drain contacts',(x,0,.57),(1.48,3.70,.67),contact,.1)
    cube('Semiconductor channel',(0,0,.46),(3.73,3.6,.12),gate,.04)
    cube('Tunnel oxide',(0,0,.64),(3.73,3.55,.20),oxide,.05)
    cube('Floating gate',(0,0,1.06),(3.72,3.48,.55),gate,.065)
    cube('Intergate dielectric',(0,0,1.42),(3.75,3.52,.15),oxide,.04)
    cube('Control gate',(0,0,1.78),(3.8,3.55,.55),ctrl,.07)
    for i in range(5):
        cube('Metal wiring left',(-3.4,-1.45+i*.72,.89),(1.35,.15,.065),contact,.03)
        cube('Metal wiring right',(3.4,-1.45+i*.72,.89),(1.35,.15,.065),contact,.03)
    for i in range(5):sphere('Stored charge illustrative',(-1.35+i*.68,-1.78,1.06),.095,bright)
    sc=setup((5.0,-8.8,5.7),(0,0,.8),46,(0,0,.9),7)
    lamp('Cool key',(-5,-4,7),1900,(.40,.78,1),5,(0,0,.8));lamp('Warm rim',(5,3,6),1800,(1,.53,.20),4,(0,0,1));lamp('Fill',(0,-6,3),780,(.7,.87,1),4,(0,0,1))
    save('memory',sc)
import os
wanted=os.getenv('VM_PLATES','phone,barrier_thick,barrier_thin,memory,phone_close').split(',')
for n in wanted:
    if n=='phone':phone()
    elif n=='phone_close':phone(True)
    elif n=='barrier_thick':barrier(False)
    elif n=='barrier_thin':barrier(True)
    elif n=='memory':memory()
    else:raise ValueError(n)
