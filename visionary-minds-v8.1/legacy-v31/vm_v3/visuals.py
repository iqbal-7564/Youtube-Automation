"""Native 1080x1920 procedural renderer. No network imports, media downloads, or external assets."""
from __future__ import annotations
import math, os, random
from functools import lru_cache
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
W,H=1080,1920
S=1.5 # design coordinates 720x1280
NAVY=(8,17,31); ICE=(218,237,244); MUTED=(142,169,188); TEAL=(79,231,221); GOLD=(255,182,92); CORAL=(251,119,98)
FONT_ROOTS=[Path(os.environ.get("VM_FONT_DIR","/usr/share/fonts/truetype/dejavu")),Path("/usr/share/fonts/truetype/liberation"),Path("C:/Windows/Fonts")]
@lru_cache(maxsize=80)
def font(size,bold=False):
    names=("DejaVuSans-Bold.ttf","LiberationSans-Bold.ttf","arialbd.ttf") if bold else ("DejaVuSans.ttf","LiberationSans-Regular.ttf","arial.ttf")
    for root in FONT_ROOTS:
        for name in names:
            if (root/name).is_file(): return ImageFont.truetype(str(root/name),round(size*S))
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",round(size*S))
def xy(p):return tuple(round(x*S) for x in p)
def smooth(x): x=min(1,max(0,x)); return x*x*(3-2*x)
def lerp(a,b,t):return a+(b-a)*t
class C:
    def __init__(self,im):self.im=im;self.d=ImageDraw.Draw(im)
    def line(self,pts,fill,width=2):self.d.line([xy(p) for p in pts],fill=fill,width=max(1,round(width*S)),joint="curve")
    def poly(self,pts,fill,outline=None,width=1): self.d.polygon([xy(p) for p in pts],fill=fill); self.line(pts+[pts[0]],outline,width) if outline else None
    def rect(self,box,fill,outline=None,width=1,r=0):
        if r:self.d.rounded_rectangle(xy(box),radius=round(r*S),fill=fill,outline=outline,width=max(1,round(width*S)))
        else:self.d.rectangle(xy(box),fill=fill,outline=outline,width=max(1,round(width*S)))
    def circle(self,x,y,r,fill,outline=None,width=1):self.d.ellipse(xy((x-r,y-r,x+r,y+r)),fill=fill,outline=outline,width=max(1,round(width*S)))
    def text(self,x,y,t,size=22,fill=ICE,bold=False,anchor="lm",stroke=0):
        self.d.text(xy((x,y)),t,font=font(size,bold),fill=fill,anchor=anchor,stroke_width=round(stroke*S),stroke_fill=NAVY)
    def arrow(self,a,b,color=TEAL,width=3,head=13):
        self.line([a,b],color,width); ang=math.atan2(b[1]-a[1],b[0]-a[0]); self.poly([b,(b[0]-head*math.cos(ang-.46),b[1]-head*math.sin(ang-.46)),(b[0]-head*math.cos(ang+.46),b[1]-head*math.sin(ang+.46))],color)
    def glow(self,x,y,r,col):
        # Compact shaded sphere with a bright specular highlight, no external assets.
        self.circle(x,y,r+5,tuple(int(v*.25+6) for v in col))
        self.circle(x,y,r+2,tuple(int(v*.55+12) for v in col))
        self.circle(x,y,r,col)
        self.circle(x-r*.28,y-r*.30,max(1,r*.25),(239,253,255))
@lru_cache(maxsize=12)
def background(theme="quantum"):
    y,x=np.mgrid[0:H,0:W].astype(np.float32); x/=W;y/=H
    colors={"quantum":((18,48,65),(8,13,24)),"space":((27,31,57),(7,10,22)),"earth":((51,29,29),(12,13,22))}
    a,b=colors[theme]; g=np.exp(-((x-.44)**2*4+(y-.4)**2*5)); rng=np.random.default_rng(7)
    noise=rng.normal(0,1.1,(H,W))
    arr=np.stack([np.clip(b[k]+(a[k]-b[k])*g+noise,0,255) for k in range(3)],axis=-1).astype("uint8")
    return Image.fromarray(arr)
@lru_cache(maxsize=16)
def sphere(radius,col,seed,texture=True):
    """Software shaded sphere, lit from upper left; procedural multiscale texture."""
    n=round(radius*2*S)+4
    xx,yy=np.meshgrid(np.linspace(-1,1,n),np.linspace(-1,1,n)); r2=xx**2+yy**2
    zz=np.sqrt(np.maximum(0,1-r2)); light=np.maximum(0,-.58*xx-.39*yy+.71*zz)
    rng=np.random.default_rng(seed); noise=rng.normal(0,1,(n,n))
    waves=np.sin(xx*13+np.sin(yy*9)*2)*np.cos(yy*12+np.sin(xx*7))*0.12+noise*.045 if texture else 0
    rim=np.maximum(0,1-zz)**3
    refl=np.maximum(0,-.23*xx-.2*yy+.95*zz)**36
    arr=np.empty((n,n,4),np.uint8)
    for k in range(3):arr[:,:,k]=np.clip(col[k]*(.18+.83*light+waves)+refl*68+rim*(15 if k==2 else 5),0,255)
    arr[:,:,3]=np.where(r2<=1,255,0)
    return Image.fromarray(arr)
def paste_sphere(c,at,r,color,seed=1,texture=True):
    im=sphere(r,color,seed,texture); c.im.paste(im,(round(at[0]*S-im.width/2),round(at[1]*S-im.height/2)),im)
def wrap(t,size,maxwidth=620,bold=False):
    f=font(size,bold); out=[]; row=""
    for word in t.split():
        nxt=(row+" "+word).strip()
        if row and f.getlength(nxt)>maxwidth*S:out.append(row);row=word
        else:row=nxt
    if row:out.append(row)
    return out
def panel(c,x,y,w,h):
    c.rect((x,y,x+w,y+h),(13,28,44),(44,74,91),1,20)
def label(c,x,y,text,col=MUTED): c.text(x,y,text,17,col,True,"mm")
def heading(c,x,y,t,col=ICE): c.text(x,y,t,27,col,True,"mm")
def footer(c,scene,phrase,elapsed,total):
    # Fresh contrast layer protects captions over every renderer. All text is pixel-width measured.
    c.rect((0,986,720,1280),(7,15,27))
    c.line([(48,987),(672,987)],(36,70,85),1)
    c.text(48,1012,"VISIONARY MINDS",13,TEAL,True)
    lines=wrap(phrase,35,610,True)
    size=35
    if len(lines)>2:size=29;lines=wrap(phrase,size,610,True)
    for i,l in enumerate(lines):c.text(360,1082+(i-(len(lines)-1)/2)*45,l,size,ICE,True,"mm")
    c.rect((49,1192,671,1195),(36,64,82),r=1)
    c.rect((49,1192,49+622*min(1,elapsed/max(total,.1)),1195),TEAL,r=1)
def top(c,scene,category):
    c.text(42,62,category.upper(),15,TEAL,True)
    size=44;lines=wrap(scene.title,size,636,True)
    if len(lines)>2:size=37;lines=wrap(scene.title,size,636,True)
    for i,l in enumerate(lines): c.text(42,116+i*(size+7),l,size,ICE,True)
def note(c,scene): c.text(360,955,scene.note,14,MUTED,False,"mm")

@lru_cache(maxsize=4)
def hero_image(path):
    return Image.open(path).convert("RGB")
def chip(c,t,p,asset):
    if asset and Path(asset).exists():
        src=hero_image(asset)
        # Camera drift through physically rendered geometry. Full-width crop, never stretch.
        target=(W,round(750*S)); ratio=max(target[0]/src.width,target[1]/src.height)*(1.04+.09*smooth(p))
        scaled=src.resize((round(src.width*ratio),round(src.height*ratio)),Image.Resampling.BICUBIC)
        dx=round((scaled.width-target[0])*(.48+.10*math.sin(p*math.pi)));dy=round((scaled.height-target[1])*.48)
        c.im.paste(scaled.crop((dx,dy,dx+target[0],dy+target[1])),(0,round(207*S)))
        # Shaded edges maintain separation from headlines.
        c.rect((38,810,682,914),(9,23,35),(42,87,100),1,13)
        c.text(360,842,"ELECTRONS VS. BARRIERS",21,TEAL,True,"mm")
        c.text(360,881,"At the smallest scales, the rules change.",18,ICE,False,"mm")
        return
    # Fully procedural backup is a distinct chip cutaway, not a text/particle placeholder.
    panel(c,40,220,640,690)
    def iso(x,y,z=0):return (360+(x-y)*50,574+(x+y)*25-z*48)
    def block(x,y,z,w,d,h,topcol,front,side):
        a,b,e,f=iso(x,y,z+h),iso(x+w,y,z+h),iso(x+w,y+d,z+h),iso(x,y+d,z+h)
        c.poly([a,b,e,f],topcol,(103,151,164));c.poly([f,e,iso(x+w,y+d,z),iso(x,y+d,z)],front);c.poly([b,e,iso(x+w,y+d,z),iso(x+w,y,z)],side)
    block(-4,-4,0,8,8,.35,(35,83,91),(17,39,51),(23,53,63))
    for i in range(10):
        q=-3.6+i*.8
        c.line([iso(q,-4,.39),iso(q,-2,.39),iso(q*.48,-1.8,.39)],GOLD,3)
        c.line([iso(q,4,.39),iso(q,2,.39),iso(q*.48,1.8,.39)],GOLD,3)
        c.line([iso(-4,q,.39),iso(-2,q,.39)],GOLD,3);c.line([iso(4,q,.39),iso(2,q,.39)],GOLD,3)
    block(-2,-2,.35,4,4,.7,(51,72,86),(13,28,42),(24,50,66));block(-1.3,-1.3,1.05,2.6,2.6,.22,(73,141,153),(24,65,76),(38,92,101))
    for i in range(6):
        for j in range(6): c.circle(*iso(-1.1+i*.43,-1.1+j*.43,1.30),3,TEAL if (i+j)%3==0 else GOLD)
    for i in range(5):
        x=lerp(-4,-2,(t*.8+i*.2)%1);c.glow(*iso(x,-1.6+i*.8,.42),5,TEAL)
    heading(c,360,800,"A world below the visible scale",TEAL)

def classical(c,t,p,asset):
    panel(c,42,255,636,625)
    c.text(73,291,"POTENTIAL ENERGY",17,MUTED,True)
    # Potential barrier chart with particle energy below barrier.
    c.line([(93,773),(635,773)],(96,135,153),2);c.arrow((93,773),(93,347),(96,135,153),2,10)
    c.poly([(301,773),(301,408),(430,408),(430,773)],(84,57,40),(255,182,92),3)
    for i in range(12):
        y=426+i*29;c.line([(306,y),(425,y)],(117,76,43),1)
    c.text(366,381,"BARRIER",18,GOLD,True,"mm")
    c.line([(96,607),(629,607)],(96,150,166),2)
    c.text(622,586,"Particle energy",14,MUTED,False,"rm")
    z=(p*1.5)%1.5; path=smooth(z/.58) if z<.58 else 1-smooth((z-.58)/.65)
    x=116+170*max(0,path);c.glow(x,607,17,TEAL)
    if z>.58:c.arrow((x+13,655),(max(114,x-68),655),TEAL,3)
    else:c.arrow((x+13,655),(min(279,x+64),655),TEAL,3)
    heading(c,360,828,"REFLECTED",TEAL)

def wave_curve(c,box,start,end,phase,amp=65,k=3.0):
    x0,y0,x1,y1=box; mid=(y0+y1)/2; p0=x0+(x1-x0)*start;p1=x0+(x1-x0)*end
    c.rect((p0,y0,p1,y1),(78,57,40),(216,153,83),2)
    c.line([(x0,mid),(x1,mid)],(70,112,129),1)
    pts=[]; envelope=[]
    for x in np.linspace(x0,x1,310):
        if x<p0:a=amp; f=(x-p0)/22
        elif x<=p1:a=amp*math.exp(-k*(x-p0)/(p1-p0));f=0
        else:a=amp*math.exp(-k);f=(x-p1)/22
        y=mid-a*math.cos(f+phase);pts.append((x,y));envelope.append((x,mid-a))
    # Illustrative decaying envelope, not a numerical scattering solution.
    c.line(envelope,(78,132,149),1);c.line([(x,2*mid-y) for x,y in envelope],(78,132,149),1)
    c.line(pts,(22,92,102),10);c.line(pts,TEAL,3)
    return p0,p1
def wave(c,t,p,asset):
    panel(c,42,255,636,630)
    c.text(74,295,"WAVEFUNCTION",17,MUTED,True)
    a,b=wave_curve(c,(74,421,646,720),.36,.63,0,88,1.9)
    label(c,(a+b)/2,392,"Barrier",GOLD)
    c.text(77,753,"Incident",18,ICE,True);c.text(642,753,"Transmitted",18,ICE,True,"rm")
    # Cursor reveals direction and residual signal while avoiding a fake classical trajectory.
    xx=lerp(80,641,smooth(p));c.line([(xx,432),(xx,710)],(124,185,194),1);c.circle(xx,432,4,TEAL)
    heading(c,360,824,"NONZERO TRANSMISSION",TEAL)

def width(c,t,p,asset):
    for y,ww,k,title in [(254,.16,.85,"THIN BARRIER"),(567,.35,2.6,"THICK BARRIER")]:
        panel(c,42,y,636,285);c.text(66,y+29,title,20,ICE,True)
        wave_curve(c,(68,y+70,650,y+215),.38,.38+ww,0,40,k)
        c.text(66,y+248,"Transmission",15,MUTED,True)
        end=lerp(0,1,smooth(p*2))*math.exp(-2*k)*2.2
        frac=min(.91,end)
        c.rect((215,y+240,619,y+255),(33,56,70),r=7);c.rect((215,y+240,max(216,215+404*frac),y+255),TEAL,r=7)
    heading(c,360,905,"Thinner  →  more likely",TEAL)

def memory(c,t,p,asset):
    panel(c,42,255,636,630)
    # Cross-section of a simple floating-gate memory cell.
    c.rect((90,624,628,772),(52,89,113),(120,164,184),1,8)
    c.rect((115,595,230,670),(111,150,176),r=3);c.rect((488,595,603,670),(111,150,176),r=3)
    c.rect((230,611,488,633),(69,198,213),r=2)
    c.rect((230,578,488,608),(224,180,98),r=2)
    c.rect((230,494,488,575),(42,128,143),(110,227,225),2,8)
    c.rect((230,466,488,490),(105,131,150),r=2);c.rect((230,380,488,462),(137,154,166),(196,218,220),2,7)
    c.text(360,421,"CONTROL GATE",18,NAVY,True,"mm")
    c.text(359,519,"FLOATING GATE",18,ICE,True,"mm")
    c.text(172,688,"SOURCE",15,ICE,True,"mm");c.text(546,688,"DRAIN",15,ICE,True,"mm")
    c.line([(490,595),(545,560),(615,560)],GOLD,2);c.text(616,543,"Oxide",16,GOLD,True,"rm")
    for i in range(6):
        q=min(1,max(0,(p*1.55-i*.105)));x=249+i*43;y=lerp(647,553,smooth(q))
        c.glow(x,y,7,TEAL)
    c.text(360,738,"Silicon substrate",18,ICE,False,"mm")
    heading(c,360,828,"CHARGE STORES INFORMATION",TEAL)

def solar(c,t,p,asset):
    panel(c,42,253,636,650)
    cx,cy=360,572
    paste_sphere(c,(cx,cy),210,(255,181,58),21)
    # corona rays radiate out from the visible Sun.
    for i in range(72):
        a=i*2*math.pi/72;lo=211;hi=251+12*math.sin(i*7.3)
        c.line([(cx+lo*math.cos(a),cy+lo*math.sin(a)),(cx+hi*math.cos(a),cy+hi*math.sin(a))],(103,76,51),2)
    mx=lerp(574,362,smooth(min(1,p*1.7)));paste_sphere(c,(mx,cy),202,(43,46,61),99)
    heading(c,360,860,"MOON BLOCKS SUNLIGHT",TEAL)
def alignment(c,t,p,asset):
    panel(c,42,260,636,624)
    sy=555;mx=lerp(343,359,smooth(p));ey=555
    c.poly([(135,445),(mx,515),(600,552),(mx,595),(135,665)],(81,65,49))
    c.line([(135,445),(600,555)],GOLD,2);c.line([(135,665),(600,555)],GOLD,2)
    paste_sphere(c,(135,sy),108,(248,171,50),21);paste_sphere(c,(mx,555),37,(132,137,150),99);paste_sphere(c,(600,ey),68,(43,132,176),13)
    for x,l in [(135,"SUN"),(mx,"MOON"),(600,"EARTH")]:label(c,x,710,l,ICE)
    heading(c,360,820,"Sun  →  Moon  →  Earth",TEAL)
def shadow(c,t,p,asset):
    panel(c,42,260,636,624)
    c.poly([(130,400),(650,480),(650,680),(130,760)],(59,57,56))
    c.poly([(130,430),(326,540),(650,571),(326,590),(130,730)],(13,18,30))
    c.line([(130,400),(650,480)],GOLD,2);c.line([(130,760),(650,680)],GOLD,2)
    paste_sphere(c,(130,580),113,(243,166,61),21);paste_sphere(c,(326,565),36,(104,109,125),99);paste_sphere(c,(610,573),67,(38,130,185),13)
    c.text(400,541,"UMBRA",17,ICE,True);c.text(430,702,"PENUMBRA",17,GOLD,True)
    # Highlight the inner and outer shadow in sequence.
    q=smooth(min(1,p*2)); cy=lerp(565,620,q); c.circle(575,cy,12,None,TEAL,3);c.circle(575,cy,4,TEAL)
    heading(c,360,820,"Total vs. partial shadow",TEAL)

@lru_cache(maxsize=1)
def rock_texture():
    rng=np.random.default_rng(42); small=rng.integers(30,90,(43,43),dtype=np.uint8);tex=Image.fromarray(small).resize((W,H),Image.Resampling.BICUBIC)
    a=np.array(tex).astype(np.int16);r=np.clip(a+24,0,255);g=np.clip(a-1,0,255);b=np.clip(a-4,0,255);return Image.fromarray(np.stack([r,g,b],-1).astype(np.uint8))
def volcano(c,t,p,asset):
    panel(c,42,252,636,628)
    # Mask a textured mountain profile to the rock cross-section.
    polys=[(65,708),(162,640),(272,420),(338,357),(386,357),(446,437),(550,655),(655,708),(655,826),(65,826)]
    mask=Image.new("L",(W,H));ImageDraw.Draw(mask).polygon([xy(x) for x in polys],fill=255);c.im.paste(rock_texture(),(0,0),mask)
    c.poly([(335,407),(381,407),(390,738),(330,738)],(118,57,35),(236,139,59),3)
    c.d.ellipse(xy((231,699,485,822)),fill=(142,55,28),outline=GOLD,width=3)
    for i in range(5):
        q=(p*1.6+i*.2)%1;x=352+13*math.sin(i*4+q*5);y=lerp(776,429,q);c.glow(x,y,8,GOLD)
    c.text(162,796,"Magma chamber",16,ICE,True,"mm");c.arrow((197,773),(232,758),ICE,2)
    c.text(506,502,"Conduit",17,ICE,True);c.arrow((505,522),(398,550),ICE,2)
def chamber(c,t,p,asset):
    volcano(c,t,p,asset);heading(c,360,904,"Magma rises through rock",GOLD)
def eruption(c,t,p,asset):
    volcano(c,t,p,asset)
    for i in range(23):
        q=(p*1.7+i*.068)%1;a=-math.pi*.5+math.sin(i*8)*.85
        x=357+math.cos(a)*q*174;y=390+math.sin(a)*q*194+q*q*120
        c.glow(x,y,max(2,8*(1-q)),GOLD)
def lava(c,t,p,asset):
    volcano(c,t,p,asset)
    pts=[(372,381),(406,447),(451,505),(473,552),(536,619),(590,665)]
    c.line(pts,(111,43,27),32);c.line(pts,CORAL,17);c.line(pts,GOLD,6)
    for i in range(5):
        q=(p*1.5+i*.2)%1;f=q*(len(pts)-1);j=min(len(pts)-2,int(f));a=f-j
        c.glow(lerp(pts[j][0],pts[j+1][0],a),lerp(pts[j][1],pts[j+1][1],a),5,GOLD)
    heading(c,360,904,"Magma becomes lava",GOLD)
VISUALS={f.__name__:f for f in (chip,classical,wave,width,memory,solar,alignment,shadow,volcano,chamber,eruption,lava)}
def render(scene,category,phrase,t,duration,elapsed,total,asset=None):
    if scene.visual not in VISUALS and scene.visual!="construction":raise ValueError("Unsupported visual: "+scene.visual)
    theme="space" if category=="Space" else "earth" if category=="Earth science" else "quantum"
    c=C(background(theme).copy()); p=min(1,t/max(duration,.01))
    if scene.visual=="construction":
        from .construction import draw_construction,validate_spec
        draw_construction(c,validate_spec(scene.spec),t,p)
    else:VISUALS[scene.visual](c,t,p,asset)
    top(c,scene,category);note(c,scene);footer(c,scene,phrase,elapsed,total)
    return c.im
