"""Original, parametric CGI male host. Blender Python only, no models or external assets.
All coordinates, materials, and hair curves are generated procedurally.
Run: blender -b -t 6 -P studio/blender_presenter.py -- <output-directory>
"""
import bpy, math, random, sys, os
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
import json
from pathlib import Path
from math import sin, cos, pi, sqrt, exp
random.seed(18)
OUT=Path(sys.argv[sys.argv.index("--")+1]).resolve();OUT.mkdir(parents=True,exist_ok=True)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
def material(name,color,rough=.48,sub=0,noise=False):
    m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
    n=m.node_tree.nodes;links=m.node_tree.links;p=n.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1);p.inputs["Roughness"].default_value=rough
    p.inputs["Subsurface Weight"].default_value=sub
    if noise:
        tex=n.new("ShaderNodeTexNoise");tex.inputs["Scale"].default_value=65;tex.inputs["Detail"].default_value=3
        ramp=n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position=.18;ramp.color_ramp.elements[0].color=(*(x*.79 for x in color),1)
        ramp.color_ramp.elements[1].position=.83;ramp.color_ramp.elements[1].color=(*(min(1,x*1.13) for x in color),1)
        links.new(tex.outputs["Fac"],ramp.inputs[0]);links.new(ramp.outputs[0],p.inputs["Base Color"])
        bump=n.new("ShaderNodeBump");bump.inputs["Strength"].default_value=.14;bump.inputs["Distance"].default_value=.008
        links.new(tex.outputs["Fac"],bump.inputs["Height"]);links.new(bump.outputs[0],p.inputs["Normal"])
    return m
skin=material("Warm skin with pore texture",(.39,.211,.145),.48,.072,True)
skin2=material("Ear and eyelid",(.36,.19,.135),.53,.047,True)
lipmat=material("Natural muted lip",(.33,.125,.101),.53,.045,True)
liphi=material("Lower lip",(.42,.175,.143),.48,.05,True)
dark=material("Mouth cavity",(.025,.009,.009),.7)
tooth=material("Teeth, warm ivory",(.78,.72,.59),.30,.025)
tongue=material("Tongue",(.42,.115,.105),.58,.05)
sclera=material("Warm sclera",(.59,.56,.51),.32)
iris=material("Hazel brown iris",(.056,.033,.018),.32,0,True)
pupil=material("Pupil",(.003,.002,.001),.2)
hair=material("Espresso hair",(.011,.008,.006),.66,0,True)
hair2=material("Hair subtle warm strands",(.021,.015,.011),.71)
brow=material("Brows",(.051,.025,.016),.73)
nostril=material("Nostril shadow",(.069,.024,.017),.74)
stubble=material("Beard follicles",(.066,.043,.031),.85)
shirt=material("Slate green fabric",(.027,.075,.081),.82,0,True)
jacket=material("Charcoal woven",(.032,.040,.044),.85,0,True)
wall=material("Deep studio blue",(.025,.047,.05),.8)
wood=material("Walnut",(.14,.061,.025),.64,0,True)
metal=material("Brushed black",(.025,.034,.035),.46)
def mesh(name,vertices,faces,mat,group=None):
    m=bpy.data.meshes.new(name);m.from_pydata(vertices,[],faces);m.update()
    o=bpy.data.objects.new(name,m);bpy.context.collection.objects.link(o);o.data.materials.append(mat)
    for p in m.polygons:p.use_smooth=True
    if group is not None:group.append(o)
    return o
def ell(name,loc,scale,mat,group=None,rot=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24,location=loc)
    o=bpy.context.object;o.name=name;o.scale=scale
    if rot:o.rotation_euler=rot
    o.data.materials.append(mat)
    for p in o.data.polygons:p.use_smooth=True
    if group is not None:group.append(o)
    return o
def curve(name,pts,mat,r=.009,group=None):
    c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.resolution_u=3;c.bevel_depth=r;c.bevel_resolution=2
    s=c.splines.new('POLY');s.points.add(len(pts)-1)
    for q,(x,y,z) in zip(s.points,pts):q.co=(x,y,z,1)
    obj=bpy.data.objects.new(name,c);bpy.context.collection.objects.link(obj);obj.data.materials.append(mat)
    if group is not None:group.append(obj)
    return obj
def many_curves(name,lines,mat,r=.004):
    c=bpy.data.curves.new(name,'CURVE');c.dimensions='3D';c.resolution_u=2;c.bevel_depth=r;c.bevel_resolution=1
    for line in lines:
        s=c.splines.new('POLY');s.points.add(len(line)-1)
        for p,co in zip(s.points,line):p.co=(*co,1)
    o=bpy.data.objects.new(name,c);bpy.context.collection.objects.link(o);o.data.materials.append(mat);return o

def box(name,loc,scale,mat,bevel=.025):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);o.data.materials.append(mat)
    if bevel:
        b=o.modifiers.new("Rounded edges","BEVEL");b.width=bevel;b.segments=3
        o.modifiers.new("Weighted normals","WEIGHTED_NORMAL")
    return o
# Cross-section of a modeled adult head, bottom to top.
# z, half-width, front depth, rear depth; camera looks from negative Y.
PROFILE=[(1.94,.06,.16,.17),(2.01,.27,.37,.24),(2.12,.43,.48,.34),(2.30,.54,.48,.49),
 (2.49,.62,.47,.61),(2.67,.665,.48,.68),(2.86,.66,.45,.69),(3.03,.65,.47,.68),
 (3.20,.63,.47,.66),(3.38,.59,.43,.61),(3.54,.50,.35,.51),(3.65,.32,.23,.34),(3.72,.015,.02,.02)]
def interp(z,col):
    for a,b in zip(PROFILE,PROFILE[1:]):
        if a[0]<=z<=b[0]:
            p=(z-a[0])/(b[0]-a[0]);return a[col]*(1-p)+b[col]*p
    return PROFILE[0 if z<PROFILE[0][0] else -1][col]
def g(x,z,ax,az,sx,sz):return exp(-((x-ax)/sx)**2-((z-az)/sz)**2)
def sculpt(x,z):
    # Smooth continuous cheeks, brow ridge, bridge, nose tip, chin and orbital hollows.
    v=.05*g(x,z,0,2.06,.32,.12)+.075*g(x,z,0,2.38,.29,.22)
    v+=.13*g(x,z,0,2.83,.12,.23)+.30*g(x,z,0,2.65,.13,.115)
    v+=.10*(g(x,z,-.125,2.59,.075,.063)+g(x,z,.125,2.59,.075,.063))
    v+=.085*(g(x,z,-.37,2.60,.22,.18)+g(x,z,.37,2.60,.22,.18))
    v+=.065*(g(x,z,-.28,3.07,.26,.11)+g(x,z,.28,3.07,.26,.11))
    v-=.080*(g(x,z,-.28,2.90,.23,.13)+g(x,z,.28,2.90,.23,.13))
    v-=.025*g(x,z,0,2.23,.17,.06)
    return v
def fy(x,z):
    w=max(.015,interp(z,1));return -interp(z,2)*sqrt(max(.015,1-(x/w)**2))-sculpt(x,z)
def surface(z,t):
    w=interp(z,1);x=w*sin(t);f=cos(t)
    y=-interp(z,2)*f-sculpt(x,z)*max(0,f)**1.9 if f>=0 else -interp(z,3)*f
    # The exact frontal sculpt is used near face center, and fader blends to sides.
    if f>.5:y=-interp(z,2)*f-sculpt(x,z)*(1 if f>.75 else (f-.5)/.25)
    return (x,y,z)
vs=[];fs=[];nr=115;nt=160
for j in range(nr):
    z=1.94+(3.72-1.94)*j/(nr-1)
    for k in range(nt):vs.append(surface(z,2*pi*k/nt))
for j in range(nr-1):
    for k in range(nt):
        a=j*nt+k;b=j*nt+(k+1)%nt;fs.append((a,b,b+nt,a+nt))
head=mesh("Continuous sculpted face",vs,fs,skin)
sub=head.modifiers.new("Surface smoothing","SUBSURF");sub.levels=1;sub.render_levels=1
# Thin dark pores on lower cheeks and jaw, subtle short beard.
lines=[]
for _ in range(350):
    z=random.uniform(2.10,2.53);x=random.uniform(-.53,.53)
    if abs(x)>.78*interp(z,1):continue
    if abs(x)<.30 and z>2.26:continue
    if random.random()>(.68 if z<2.23 else .38):continue
    y=fy(x,z)-.004
    lines.append([(x,y,z),(x+random.uniform(-.006,.006),y-.001,z+.007)])
many_curves("Fine lower-face stubble",lines,stubble,.0012)
# Neck and torso.
ell("Neck",(0,.08,1.88),(.37,.33,.57),skin)
ell("Upper torso",(0,.12,.72),(1.46,.54,1.13),shirt)

# shoulder regions overlap chest smoothly

# Minimal, clean knit collar, no disconnected lapel pieces.
curve("Crew neck seam",[(.41*cos(pi+i*pi/50),-.10+.29*sin(pi+i*pi/50),1.67+.067*sin(pi+i*pi/50)) for i in range(51)],jacket,.026)
# Ears with inner contour.
for sign in (-1,1):
    ell("Ear",(sign*.637,.035,2.68),(.113,.102,.201),skin,rot=(0,sign*.14,0))
    ell("Ear inner",(sign*.681,-.078,2.69),(.049,.018,.12),skin2)
    pts=[(sign*(.664+.045*cos(2*pi*k/32)),-.098,2.68+.132*sin(2*pi*k/32)) for k in range(33)]
    curve("Ear helix",pts,skin,.021)
# Eyes constructed as gently curved almond surfaces (no protruding eyeballs).
def eyez(u):return 2.91+.012*u
def eye_patch(cx,closed,group):
    # true curved scleral patch, clean eyelid boundaries
    vertices=[];faces=[];n=40;m=12
    for i in range(n+1):
        u=-1+2*i/n;x=cx+u*.151
        center=eyez(u)
        for j in range(m+1):
            v=-1+2*j/m
            z=center+(.046 if v>0 else .034)*v*max(0,1-u*u)**.70
            y=fy(x,z)-.012-.053*max(0,1-u*u)*max(0,1-v*v)
            vertices.append((x,y,z))
    for i in range(n):
        for j in range(m):
            a=i*(m+1)+j;faces.append((a,a+1,a+m+2,a+m+1))
    if not closed:
        mesh("Sclera",vertices,faces,sclera,group)
        z=eyez(0);y=fy(cx,z)-.061
        ell("Iris",(cx,y,z),(.044,.012,.044),iris,group)
        ell("Pupil",(cx,y-.014,z),(.022,.008,.022),pupil,group)
    # lids around almond
    for upper in (True,False):
        points=[]
        for i in range(41):
            u=-1+2*i/40;x=cx+u*.151;z=eyez(u)
            if not closed:z+=(.046 if upper else -.034)*max(0,1-u*u)**.70
            elif not upper:continue
            points.append((x,fy(x,z)-.025,z))
        if points:curve("Eyelid rim",points,skin2,.010 if upper else .008,group)
        if upper and not closed:curve("Upper lash line",[(x,y-.005,z-.009) for x,y,z in points],brow,.005,group)
    if not closed:
        curve("Upper eyelid crease",[(cx+u*.139,fy(cx+u*.139,eyez(u)+.067*sqrt(max(0,1-u*u)))-.006,eyez(u)+.067*sqrt(max(0,1-u*u))) for u in [(-1+2*i/30) for i in range(31)]],skin2,.008,group)
# Brows: individual soft short hairs following a natural arc.
brows=[]
for cx in (-.28,.28):
    for i in range(92):
        u=-1+2*i/91;x=cx+u*.214;z=3.065+.04*(1-u*u)+random.uniform(-.015,.014)
        dx=.015 if cx>0 else -.015
        brows.append([(x,fy(x,z)-.013,z),(x+dx,fy(x+dx,z+.018)-.016,z+.018),(x+dx*1.5,fy(x+dx*1.5,z+.012)-.014,z+.012)])
many_curves("Individual eyebrows",brows,brow,.0028)
# Nasal apertures, integrated into ridge.
for sx in (-1,1):
    x=sx*.092;z=2.579
    ell("Nostril",(x,fy(x,z)-.004,z),(.033,.008,.012),nostril,rot=(0,sx*.13,0))
# Hair scalp: mesh covering rear and sides, higher irregular front hairline.
hv=[];hf=[];N=128;R=40
for j in range(R):
    q=j/(R-1)
    for i in range(N):
        t=2*pi*i/N;front=max(0,cos(t));hairline=2.78+.65*(front**.65)+.035*sin(t*3)*front
        z=hairline+(3.72-hairline)*q
        x,y,_=surface(z,t)
        extra=.037+.055*sin(pi*q)
        hv.append((x*(1+extra),y*(1+extra),z+.012+.065*sin(pi*q*.83)))
for j in range(R-1):
    for i in range(N):a=j*N+i;b=j*N+(i+1)%N;hf.append((a,b,b+N,a+N))
mesh("Sculpted short swept hair",hv,hf,hair)
strands=[]
for i in range(430):
    t=random.uniform(-pi,pi);q0=random.uniform(0,.75);q1=min(.98,q0+random.uniform(.12,.34));line=[]
    for j in range(13):
        q=q0+(q1-q0)*j/12;ang=t+.36*(q-q0);front=max(0,cos(ang));hl=2.78+.65*front**.65+.035*sin(ang*3)*front
        z=hl+(3.72-hl)*q;x,y,_=surface(z,ang);extra=.056+.057*sin(pi*q)
        line.append((x*(1+extra),y*(1+extra),z+.019+.07*sin(pi*q*.83)))
    strands.append(line)
many_curves("Groomed individual hair strands",strands,hair2,.0032)
# Mouth geometry. A fully occluding interior surface and separate sculpted upper/lower lips.
def mouth(name,opening,width,roundness):
    group=[];n=96;m=5;center=2.365
    def edge(theta,outer=False):
        x=width*cos(theta)*(1.12 if outer else 1)
        upper=sin(theta)>=0
        h=opening*(.42 if upper else .58)
        if outer:h+=.029 if upper else .041
        z=center+(h*sin(theta)) + (.010*exp(-((abs(x)-width*.30)/.038)**2) if upper and outer else 0)
        # modest commissure taper and cupid contour
        y=fy(x,z)-(.012 if outer else .034)-(.014 if roundness else 0)
        return x,y,z
    ring=[edge(2*pi*i/n) for i in range(n)]
    if opening>.005:
        vertices=[(0,fy(0,center)-.021,center)]+ring
        faces=[(0,i+1,(i+1)%n+1) for i in range(n)]
        mesh(name+" mouth interior",vertices,faces,dark,group)
        # Dental band across the visible upper region; individual teeth, positioned behind lip surface.
        if opening>.027:
            for k in range(8):
                x=(k-3.5)*width*.155
                z=center+opening*.23
                y=fy(x,z)-.040
                ell("Upper tooth",(x,y,z),(width*.079,.010,min(.019,opening*.21)),tooth,group)
            if opening>.105:
                ell("Tongue",(0,fy(0,center-opening*.29)-.035,center-opening*.29),(width*.45,.010,.021),tongue,group)
    else:
        curve("Closed lip seam",[(x,fy(x,center)-.026,center+.003*cos(x/width*pi)) for x in [-width+2*width*j/80 for j in range(81)]],dark,.004,group)
    for upper in (True,False):
        start=0 if upper else pi;vertices=[];faces=[]
        for i in range(n//2+1):
            a=start+pi*i/(n//2);P=edge(a);Q=edge(a,True)
            for j in range(m+1):
                t=j/m;vertices.append((P[0]*(1-t)+Q[0]*t,P[1]*(1-t)+Q[1]*t-.014*sin(pi*t),P[2]*(1-t)+Q[2]*t))
        for i in range(n//2):
            for j in range(m):a=i*(m+1)+j;faces.append((a,a+1,a+m+2,a+m+1))
        mesh(name+(" upper lip" if upper else " lower lip"),vertices,faces,lipmat if upper else liphi,group)
    return group
poses={"rest":mouth("Rest",.004,.213,False),"small":mouth("Small",.045,.212,False),
       "open":mouth("Open",.132,.213,False),"wide":mouth("Wide",.079,.244,False),
       "round":mouth("Round",.115,.137,True)}
eyes={"open":[],"blink":[]}
for cx in (-.28,.28):
    eye_patch(cx,False,eyes["open"]);eye_patch(cx,True,eyes["blink"])
# Subdued, physically lit recording studio.
box("Back wall",(0,2.6,2.0),(10,.15,6),wall)
box("Low walnut shelf",(1.5,2.13,1.32),(2.1,.50,.075),wood)
for i in range(9):
    mat=shirt if i%2 else wood
    box("Book",(1.1+i*.09,2.08,1.53+random.uniform(-.035,.04)),(.074,.22,.34+random.uniform(-.06,.04)),mat,.008)
box("Vertical wood accent",(-1.95,2.48,2.28),(.22,.13,4),wood)
def light(name,pos,power,color,size,target=(0,0,2.5)):
    bpy.ops.object.light_add(type="AREA",location=pos);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape="DISK";o.data.size=size;o.data.color=color
    o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
light("Large soft key",(-3.0,-4.5,5.15),410,(1,.85,.71),3.5)
light("Soft cool fill",(3.1,-3.1,3.15),210,(.72,.87,1),3)
light("Hair rim",(2.0,1.4,4.5),300,(.72,.89,1),2.0)
light("Studio background",(-2.2,.7,3),150,(.57,.83,.88),2,target=(0,2.6,2))
bpy.ops.object.camera_add(location=(.045,-7.5,2.42));cam=bpy.context.object
cam.rotation_euler=(Vector((0,0,2.06))-cam.location).to_track_quat("-Z","Y").to_euler();cam.data.type="ORTHO";cam.data.ortho_scale=4.0
scene=bpy.context.scene;scene.camera=cam;scene.render.engine="CYCLES";scene.cycles.samples=int(os.getenv("VM_HEAD_SAMPLES","12"));scene.cycles.use_denoising=False
scene.render.resolution_x=540;scene.render.resolution_y=960;scene.render.resolution_percentage=100
scene.render.image_settings.file_format="PNG";scene.world.color=(.14,.14,.14)
scene.view_settings.view_transform="AgX"
def set_pose(p,blink=False):
    for name,objs in poses.items():
        for o in objs:o.hide_render=(name!=p)
    for name,objs in eyes.items():
        for o in objs:o.hide_render=(name!=("blink" if blink else "open"))
bpy.context.view_layer.update()
meta={}
wanted=os.getenv("VM_HEAD_POSES","rest,small,open,wide,round,blink").split(",")
for p in wanted:
    if p=="blink":set_pose("rest",True)
    else:set_pose(p)
    # Crop only animated facial region for faster local CPU rendering.
    scene.render.use_border=p!="rest";scene.render.use_crop_to_border=True
    if p=="blink":
        v=world_to_camera_view(scene,cam,Vector((0,-.48,2.91)));cx,cy=v.x,v.y;rx,ry=.32,.105
    else:
        v=world_to_camera_view(scene,cam,Vector((0,-.52,2.365)));cx,cy=v.x,v.y;rx,ry=.23,.105
    x0=max(0,cx-rx);x1=min(1,cx+rx);y0=max(0,cy-ry);y1=min(1,cy+ry)
    scene.render.border_min_x=x0;scene.render.border_max_x=x1;scene.render.border_min_y=y0;scene.render.border_max_y=y1
    if p!="rest":meta[p]=[int(x0*540),960-int(y1*960)]
    scene.render.filepath=str(OUT/(p+".png"));bpy.ops.render.render(write_still=True)
    print("Rendered presenter pose",p,flush=True)
    if p!="rest":
        meta_path=OUT/"positions.json";old=json.loads(meta_path.read_text()) if meta_path.exists() else {};old.update(meta);meta_path.write_text(json.dumps(old))
