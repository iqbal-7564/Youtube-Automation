"""Original generic camera product visualization. Blender 3.x/4.x, local rendering.
Usage: blender -b -t 3 -P examples/render_camera_blender.py -- /absolute/camera.png
Not actual camera footage or a manufacturer design.
"""
import bpy, math, sys
from mathutils import Vector
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
def mat(name,color,metal=0,rough=.35):
    m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF");p.inputs["Base Color"].default_value=(*color,1);p.inputs["Metallic"].default_value=metal;p.inputs["Roughness"].default_value=rough
    return m
black=mat("Black satin magnesium",(.025,.028,.035),.55,.34)
rubber=mat("Textured rubber",(.013,.016,.019),0,.65)
metal=mat("Machined aluminum",(.085,.094,.10),.86,.21)
glass=mat("Coated optical element",(.018,.10,.135),.72,.08)
ring=mat("Lens edge",(.013,.015,.021),.6,.22)
white=mat("Small silver control",(.30,.34,.36),.87,.25)
ground=mat("Slate studio table",(.075,.087,.095),.05,.38)
def cube(name,loc,scale,m,bevel=.07):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    b=o.modifiers.new("Soft machined edges","BEVEL");b.width=bevel;b.segments=4
    o.modifiers.new("Weighted normals","WEIGHTED_NORMAL");o.data.materials.append(m);return o
def cyl(name,r,depth,loc,m,axis="y",verts=96,bevel=.018):
    rot=(math.pi/2,0,0) if axis=="y" else (0,0,0)
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts,radius=r,depth=depth,location=loc,rotation=rot)
    o=bpy.context.object;o.name=name;o.data.materials.append(m)
    b=o.modifiers.new("Beveled edges","BEVEL");b.width=bevel;b.segments=3
    o.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    for p in o.data.polygons:p.use_smooth=True
    return o
# Original mirrorless-style body with rounded grip and lens assembly.
cube("Main body",(0,0,1.02),(2.9,.78,1.68),black,.12)
cube("Right grip",(1.15,-.23,1.00),(.67,.90,1.61),rubber,.16)
cube("Top plate",(0,.015,1.92),(2.70,.66,.21),metal,.05)
cube("Viewfinder housing",(-.08,.02,2.10),(.79,.60,.37),black,.085)
cyl("Lens mount",.86,.16,(-.22,-.48,1.05),metal)
cyl("Lens barrel",.77,.76,(-.22,-.94,1.05),black)
cyl("Focus ring",.81,.36,(-.22,-.97,1.05),rubber)
# Small physical grooves around focus ring.
for i in range(64):
    a=2*math.pi*i/64;loc=(-.22+.805*math.cos(a),-.97,1.05+.805*math.sin(a))
    o=cube("Focus grip",loc,(.032,.29,.065),black,.009);o.rotation_euler[1]=-a
cyl("Front rim",.82,.14,(-.22,-1.39,1.05),metal)
cyl("Inner bezel",.68,.07,(-.22,-1.48,1.05),ring)
cyl("Primary optical element",.57,.055,(-.22,-1.52,1.05),glass)
cyl("Central optical reflection",.34,.014,(-.22,-1.552,1.05),mat("Inner optic",(.018,.04,.055),.85,.07))
# Lens micro-reflections and realistic housing details.
cyl("Shutter",.13,.08,(1.06,-.25,2.065),white,"z")
cyl("Mode dial",.25,.12,(-1.03,.10,2.07),rubber,"z",verts=64)
cyl("Dial center",.17,.012,(-1.03,.1,2.137),metal,"z")
cyl("AF assist lamp",.065,.03,(.80,-.405,1.57),glass)
cube("Hot shoe",(-.07,.03,2.31),(.32,.38,.055),metal,.02)
cube("Table",(0,0,.02),(200,200,.08),ground,.001)
def light(name,loc,power,size,color):
    bpy.ops.object.light_add(type="AREA",location=loc);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape="DISK";o.data.size=size;o.data.color=color;o.rotation_euler=(Vector((0,0,1))-o.location).to_track_quat("-Z","Y").to_euler()
light("Large softbox",(-3,-4,5),650,4.0,(.92,.95,1))
light("Warm fill",(4,-2,3),420,3.0,(1,.89,.76))
light("Rim softbox",(1,3,4),850,2.5,(.78,.90,1))
bpy.ops.object.camera_add(location=(4.4,-7.0,3.65))
cam=bpy.context.object;cam.rotation_euler=(Vector((0,-.25,1.13))-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.lens=63
sc=bpy.context.scene;sc.camera=cam;sc.render.engine="CYCLES";sc.cycles.samples=32;sc.cycles.use_denoising=False;sc.render.resolution_x=540;sc.render.resolution_y=540;sc.render.resolution_percentage=100
sc.world.color=(.14,.14,.14);sc.render.image_settings.file_format="PNG"
sc.render.filepath=sys.argv[sys.argv.index("--")+1]
bpy.ops.render.render(write_still=True)
