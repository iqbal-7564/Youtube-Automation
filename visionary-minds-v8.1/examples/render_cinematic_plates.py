"""Local original Blender camera/optics/sensor plates, no external assets.
blender -b -t 4 -P examples/render_cinematic_plates.py -- examples/cinematic-camera
"""
import bpy,math,sys
from pathlib import Path
from mathutils import Vector
out=Path(sys.argv[sys.argv.index("--")+1]).resolve();out.mkdir(parents=True,exist_ok=True)
# Reuse original unbranded camera modelling routines, but do not execute its render.
s=Path(__file__).with_name("render_camera_blender.py").read_text()
exec(s.split("# Original mirrorless-style body")[0])
def setup(camloc,target,look=50):
    sc=bpy.context.scene
    bpy.ops.object.camera_add(location=camloc);cam=bpy.context.object;cam.rotation_euler=(Vector(target)-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.lens=look;sc.camera=cam
    sc.render.engine="CYCLES";sc.cycles.samples=24;sc.cycles.use_denoising=False
    sc.render.resolution_x=720;sc.render.resolution_y=720;sc.render.resolution_percentage=100
    sc.render.image_settings.file_format="PNG";sc.world.color=(.18,.18,.18)
    return sc
def lamp(loc,target,energy,size,col):
    bpy.ops.object.light_add(type="AREA",location=loc);o=bpy.context.object;o.data.energy=energy;o.data.shape="DISK";o.data.size=size;o.data.color=col;o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
def save(sc,name):
    if (out/name).exists():return
    sc.render.filepath=str(out/name);bpy.ops.render.render(write_still=True)
# Sensor: bronze/gold traces, green PCB, glassy silicon pixel die. Schematic product model.
pcb=mat("PCB soldermask",(.025,.125,.082),.25,.31)
gold=mat("Gold pads",(.58,.32,.075),.82,.22)
silicon=mat("Silicon sensor",(.075,.17,.21),.75,.16)
copper=mat("Copper traces",(.44,.22,.075),.78,.28)
dark=mat("Chip carrier",(.018,.020,.022),.25,.4)
cube("board",(0,0,.08),(4.7,3.9,.14),pcb,.08)
cube("sensor package",(0,0,.24),(2.60,1.95,.20),dark,.06)
cube("gold surround",(0,0,.35),(2.04,1.48,.055),gold,.02)
cube("pixel die",(0,0,.389),(1.83,1.29,.035),silicon,.015)
for x in range(12):
  for y in range(8):
    matx=[silicon,mat("Pixel copper "+str(x)+"-"+str(y),(.09,.12,.13),.65,.22)][(x+y)%2]
    cube("Pixel",(-.83+x*.15,-.56+y*.16,.413),(.133,.143,.012),matx,.005)
for side in (-1,1):
  for j in range(12):
    x=-1.15+j*.21
    cube("contact",(x,side*1.00,.35),(.095,.17,.028),gold,.01)
    cube("trace",(x,side*1.45,.16),(.036,.90,.018),copper,.004)
for side in (-1,1):
  for j in range(6):
    y=-.76+j*.29
    cube("side resistor",(side*1.7,y,.20),(.37,.12,.08),dark,.015)
    cube("trace end",(side*2.00,y,.163),(.40,.055,.01),gold,.004)
cube("bench",(0,0,-.07),(200,200,.08),mat("Charcoal workbench",(.085,.085,.08),.05,.53),.01)
sc=setup((4.3,-5.3,6.5),(0,0,.23),57)
lamp((-3,-4,5),(0,0,0),750,4,(1,.80,.58));lamp((4,2,5),(0,0,0),600,3,(.76,.94,1))
save(sc,"sensor-board.png")
# Aperture: front-on machined lens ring and metallic iris. Original mechanical illustration.
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
cyl("outer lens barrel",1.62,.55,(0,0,.55),black,"z")
cyl("brushed outer ring",1.55,.14,(0,0,.87),metal,"z")
cyl("inner dark rim",1.36,.10,(0,0,.95),ring,"z")
cyl("underlying glass",1.19,.06,(0,0,1.01),glass,"z")
for i in range(8):
    a=2*math.pi*i/8
    pts=[(math.cos(a+k)*r,math.sin(a+k)*r,1.06+i*.002) for k,r in ((0,1.20),(.82,1.20),(.55,.41),(-.26,.41))]
    mesh=bpy.data.meshes.new("Iris blade");mesh.from_pydata(pts,[],[(0,1,2,3)]);mesh.update();o=bpy.data.objects.new("Iris blade",mesh);bpy.context.collection.objects.link(o);o.data.materials.append(metal if i%2 else black)
cyl("central glass opening",.39,.028,(0,0,1.09),glass,"z")
for i in range(80):
    a=2*math.pi*i/80;o=cube("Grip",(1.58*math.cos(a),1.58*math.sin(a),.55),(.035,.11,.42),rubber,.008);o.rotation_euler[2]=a
cube("work surface",(0,0,-.04),(200,200,.05),mat("Warm workshop",(.20,.12,.075),0,.56),.01)
sc=setup((.38,-.55,6.8),(0,0,.65),56)
lamp((-3,-3,5),(0,0,0),750,3.4,(1,.81,.60));lamp((3,2,4),(0,0,0),520,2,(.73,.92,1))
save(sc,"aperture-macro.png")
# Wide warm camera shot: original generic camera on an actual modeled desk, with props.
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
# Original camera modeling statements before its lighting/camera setup.
part=s.split('cube("Main body"',1)[1].split('cube("Table"')[0];exec('cube("Main body"'+part)
wood=mat("Warm oak desk",(.28,.13,.056),0,.44);nodes=wood.node_tree.nodes;links=wood.node_tree.links
noise=nodes.new("ShaderNodeTexNoise");noise.inputs["Scale"].default_value=3.6;noise.inputs["Detail"].default_value=5
mapping=nodes.new("ShaderNodeVectorMath");mapping.operation="MULTIPLY";mapping.inputs[1].default_value=(8,.35,5)
tex=nodes.new("ShaderNodeTexCoord");links.new(tex.outputs["Object"],mapping.inputs[0]);links.new(mapping.outputs[0],noise.inputs["Vector"])
ramp=nodes.new("ShaderNodeValToRGB");ramp.color_ramp.elements[0].position=.18;ramp.color_ramp.elements[0].color=(.11,.047,.019,1);ramp.color_ramp.elements[1].position=.8;ramp.color_ramp.elements[1].color=(.43,.23,.096,1);links.new(noise.outputs["Fac"],ramp.inputs[0]);links.new(ramp.outputs["Color"],nodes.get("Principled BSDF").inputs["Base Color"])
cube("Desk",(0,0,.02),(200,200,.08),wood,.001)
paper=mat("Ivory book pages",(.63,.58,.45),0,.65);cover=mat("Muted olive cover",(.09,.14,.09),0,.64)
book=cube("Book",(-2.25,.47,.15),(1.55,1.10,.25),cover,.05);book.rotation_euler[2]=.17
pages=cube("Pages",(-2.25,.47,.18),(1.43,1.00,.16),paper,.025);pages.rotation_euler[2]=.17
cube("Second background book",(2.15,1.35,.11),(1.30,.92,.18),mat("Warm rust cover",(.32,.11,.05),0,.52),.04)
wall=mat("Cream plaster wall",(.54,.45,.34),0,.77);cube("Rear wall",(0,5,3),(200,.20,6),wall,.01)
sc=setup((4.95,-7.7,4.4),(0,-.13,.92),47)
cam=sc.camera;cam.data.dof.use_dof=True;cam.data.dof.focus_distance=(cam.location-Vector((0,-.2,1))).length;cam.data.dof.aperture_fstop=5.0
lamp((-3,-4,6),(0,0,1),1300,4.5,(1,.78,.53));lamp((4,2,5),(0,0,1),600,4,(.90,.95,1));lamp((-1,4,4),(0,0,1),800,2.7,(1,.91,.74))
save(sc,"camera-desk.png")
