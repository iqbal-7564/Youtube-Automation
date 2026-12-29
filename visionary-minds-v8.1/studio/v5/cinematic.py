"""Image-led editorial layouts, 30 fps native animation and subpixel stable still framing.
All assets are local, and diagrams are explicitly illustrations (not filmed evidence).
"""
from __future__ import annotations
import math,re,subprocess
from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image,ImageDraw,ImageOps
from studio.core import FPS,offline_env
from studio.graphics import font
from .visuals import label

def ease(t):
    t=max(0.,min(1.,float(t)));return t*t*(3-2*t)

def background_prompt(plan,s):
    # Instruct a visible concrete subject, not text, numbers or a purported factual document.
    topic=plan["title"];narr=s["narration"]
    k=kind_of(plan,s)
    specific={"optics":"Close-up photographic view of a glass camera lens and optical hardware in a real workshop.",
              "aperture":"Close-up of a physical camera lens with metal iris blades, warm studio light, natural optical materials.",
              "sensor":"Macro photograph of an electronic camera image sensor chip on a realistic green circuit board."}
    subject=specific.get(k,f"Documentary photograph illustrating the topic {topic}. Visible subject: {narr[:230]}")
    return subject+" Natural physical environment, authentic materials, no lettering, no numbers, no infographic."
def camera_motion(s):
    """Every automatic still moves. An explicitly authored style (even locked) is kept."""
    if s.get("motion_style","auto")!="auto":return s["motion_style"]
    cue=(s.get("camera","")+" "+s.get("visual_intent","")).lower()
    close=any(k in cue for k in ("macro","close-up","portrait","detail","interview","human"))
    choices=("push","pull") if close else ("push","pan_right","pull","pan_left")
    return choices[s.get("seed",0)%len(choices)]

SHOT_SECONDS=2.4

def still_frame(im,w,h,progress,motion,punch=1.0):
    """One affine resampling directly from source using fractional coordinates.
    No integer crop/zoompan oscillation, frame repetition or compounded transforms.
    """
    sw,sh=im.size;scale=max(w/sw,h/sh);cw=w/scale;ch=h/scale;t=ease(progress)
    z={"locked":1,"push":1.02+.12*t,"pull":1.14-.12*t,"pan_left":1.12,"pan_right":1.12}[motion]*punch
    cw/=z;ch/=z
    cx=sw/2;cy=sh/2
    if punch>1:cy-=(sh-ch)*.18
    if motion.startswith("pan_"):
        available=min((sw-cw)/2,sw*.05)
        cx+=available*(t*2-1)*(1 if motion=="pan_right" else -1)
    return im.transform((w,h),Image.Transform.AFFINE,(cw/w,0,cx-cw/2,0,ch/h,cy-ch/2),Image.Resampling.BICUBIC)

def encode_frames(path,w,h,n,generate):
    args=["ffmpeg","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r",str(FPS),"-i","pipe:0","-an","-frames:v",str(n),"-vf","setsar=1","-c:v","libx264","-preset","veryfast","-crf","18","-threads","3","-pix_fmt","yuv420p",str(path)]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stderr=subprocess.PIPE,env=offline_env()) as proc:
        try:
            for i in range(n):proc.stdin.write(generate(i/max(1,n-1)).convert("RGB").tobytes())
            proc.stdin.close();err=proc.stderr.read()
            if proc.wait()!=0:raise RuntimeError("Cinematic encoding failed: "+err.decode(errors="replace"))
        except BaseException:
            proc.kill();proc.wait();raise

def encode_still(source,dest,w,h,n,motion):
    """Long stills are split into jump cuts that alternate wide and punched-in framing."""
    with Image.open(source) as raw:im=ImageOps.exif_transpose(raw).convert("RGB")
    if motion=="locked":
        first=still_frame(im,w,h,0,motion)
        encode_frames(dest,w,h,n,lambda t:first);return
    parts=max(1,round(n/(SHOT_SECONDS*FPS)))
    def frame(t):
        x=min(t*parts,parts-1e-9);k=int(x)
        return still_frame(im,w,h,x-k,motion,1.18 if k%2 else 1.0)
    encode_frames(dest,w,h,n,frame)

@lru_cache(maxsize=12)
def material(w,h,palette,seed):
    """Original subtle procedural materials, never labelled as a photograph."""
    colors={"paper":((243,233,214),(190,166,129)),"copper":((82,48,27),(21,14,11)),"graphite":((55,57,51),(13,17,15)),"forest":((40,59,45),(13,24,19))}
    a,b=colors[palette];x,y=np.meshgrid(np.linspace(-1,1,w),np.linspace(-1,1,h))
    g=np.clip(1-.55*((x+.35)**2+(y+.28)**2),0,1)[...,None]
    arr=np.array(b)+g*(np.array(a)-np.array(b))
    grain=np.random.default_rng(seed).normal(0,1.25,(h,w,1))
    return Image.fromarray(np.uint8(np.clip(arr+grain,0,255)),"RGB")

def over(img,color,start,end,alpha_end=220):
    """Apply a localized gradient, retaining the contextual photo elsewhere."""
    w,h=img.size;yy=np.arange(h);alpha=(np.clip((yy-start)/max(1e-9,abs(end-start))*(1 if end>start else -1),0,1)*alpha_end).astype(np.uint8)
    lay=Image.new("RGBA",(w,h),color);lay.putalpha(Image.fromarray(np.repeat(alpha[:,None],w,axis=1),"L"))
    return Image.alpha_composite(img.convert("RGBA"),lay).convert("RGB")

def paste_photo(img,photo,box,centering=(.5,.5)):
    x,y,x1,y1=map(int,box)
    img.paste(ImageOps.fit(photo,(x1-x,y1-y),Image.Resampling.LANCZOS,centering=centering),(x,y))

def type_heading(d,t,w,h,color="#fff8e7"):
    u=min(w,h);m=int(u*.06)
    # Restrained documentary annotation instead of a recurring slide header.
    label(d,t,(m,int(h*.082),w-m,int(h*.165)),u*.054,color)

def circle_iris(d,cx,cy,r,opening,active):
    d.ellipse((cx-r-4,cy-r-4,cx+r+4,cy+r+4),fill="#191817",outline="#a39683",width=max(2,int(r*.056)))
    # Radial machined-metal rings and overlapping qualitative iris blades.
    for j in range(6):
        q=r-j*r*.032;shade=48+j*13
        d.ellipse((cx-q,cy-q,cx+q,cy+q),outline=(shade,shade,shade-3),width=max(1,int(r*.023)))
    rr=r*.79;hole=rr*opening
    d.ellipse((cx-rr,cy-rr,cx+rr,cy+rr),fill="#252522")
    for j in range(8):
        a=2*math.pi*j/8
        poly=[(cx+math.cos(a+k)*rad,cy+math.sin(a+k)*rad) for k,rad in ((0,rr),(.82,rr),(.60,hole),(-.24,hole))]
        c=(88+j%2*24,85+j%2*24,79+j%2*24)
        d.polygon(poly,fill=c,outline="#383835")
    d.ellipse((cx-hole,cy-hole,cx+hole,cy+hole),fill="#f8d998" if active else "#d0b989",outline="#ffefd3",width=1)

def summary_words(s):
    text=re.sub(r"^(?:remember|key takeaway|in short|to summarize|bottom line|in summary)\s*[:,.-]?\s*","",s["narration"],flags=re.I).strip(" .")
    # Extract only an authored enumeration, not unrelated or invented keywords.
    m=re.match(r"^([\w-]+),\s*([\w-]+)\s+and\s+([\w-]+)\b",text,re.I)
    if m:return [x.title() for x in m.groups()]
    return []

def kind_of(plan,s):
    low=[x.lower() for x in s["labels"]];route=s["route"];n=s["narration"].lower()
    if route=="diagram" and len(low)==2 and "lens" in low[0] and "sensor" in low[1] and "light" in n:return "optics"
    if route=="comparison" and len(low)==2 and all("aperture" in x for x in low) and "wide" in n and "narrow" in n:return "aperture"
    if route=="diagram" and len(low)==2 and "light" in low[0] and "signal" in low[1] and "sensor" in n and "camera" in (plan["title"]+" "+n).lower():return "sensor"
    return route

class Cinematic:
    def __init__(self,plan,s,w,h,background=None):
        self.plan=plan;self.s=s;self.w=w;self.h=h;self.u=min(w,h);self.kind=kind_of(plan,s)
        self.photo=None
        if background:
            with Image.open(background) as im:self.photo=ImageOps.exif_transpose(im).convert("RGB")
        self.make_base()
    def make_base(self):
        w,h=self.w,self.h;k=self.kind;u=self.u
        palette={"optics":"paper","aperture":"copper","sensor":"forest","diagram":"paper","timeline":"paper","comparison":"copper","chart":"paper","text":"graphite"}[k]
        base=material(w,h,palette,self.s["seed"]).copy()
        if k=="optics" and self.photo:
            paste_photo(base,self.photo,(0,0,w,int(h*.43)),centering=(.5,.42))
            # The lens photograph is readable at the top; dark only the title edge.
            temp=base.crop((0,0,w,int(h*.43)));temp=over(temp,"#211b15",int(h*.43),0,165);base.paste(temp,(0,0))
        elif k=="sensor" and self.photo:
            paste_photo(base,self.photo,(0,0,w,h),centering=(.5,.45));base=over(base,"#101c15",int(h*.38),int(h*.72),246)
            base=over(base,"#0f1810",int(h*.24),0,155)
        elif k in ("aperture","comparison","text") and self.photo:
            paste_photo(base,self.photo,(0,0,w,h),centering=(.5,.5))
            if k=="text":base=over(base,"#1b1510",int(h*.48),int(h*.87),220)
            else:
                base=Image.blend(base,material(w,h,"copper",self.s["seed"]),.56);base=over(base,"#110d09",int(h*.64),h,200)
        elif self.photo:
            # Image-led alternate layout for data and general processes: a photo strip above content.
            paste_photo(base,self.photo,(0,0,w,int(h*.30)))
        self.base=base
    def frame(self,progress):
        w,h,u=self.w,self.h,self.u;m=int(u*.065);s=self.s;k=self.kind;t=ease(min(1,progress/.76))
        im=self.base.copy();d=ImageDraw.Draw(im);ink="#352a20";cream="#fff2dd";gold="#eab77a";stroke=max(2,int(u*.004))
        if k=="optics":
            if self.photo:type_heading(d,"Light path",w,h,cream)
            else:type_heading(d,"Light path",w,h,ink)
            # Rich image top, clean technical strip below; moving rays lead into sensor.
            y=int(h*.60);x0=m;x1=int(w*.39);x2=int(w*.83);r=min(u*.115,h*.10)
            d.line((x0,y,w-m,y),fill="#a59179",width=1)
            d.ellipse((x1-u*.047,y-r,x1+u*.047,y+r),fill="#b6cacc",outline="#607f80",width=stroke*2)
            d.rounded_rectangle((x2,y-r,x2+u*.018,y+r),radius=3,fill="#765a3c",outline="#a27949",width=stroke)
            for j in [-.76,-.38,0,.38,.76]:
                yy=y+r*j;end=x1+(x2-x1)*t;ey=yy+(y-yy)*t
                d.line((x0,yy,x1,yy,end,ey),fill="#9b5d20",width=stroke)
                xx=x0+(x1-x0)*((progress*1.8+j)%1);d.ellipse((xx-2,yy-2,xx+2,yy+2),fill="#f5a93f")
            label(d,"Glass lens",(m,int(h*.71),int(w*.60),int(h*.80)),u*.044,ink,align="center")
            label(d,"Image sensor",(int(w*.60),int(h*.71),w-m,int(h*.80)),u*.042,ink,align="center")
        elif k=="aperture":
            type_heading(d,"Wide vs narrow aperture",w,h)
            # The original lens image remains behind the two meaningful moving iris illustrations.
            y=int(h*.42);r=min(u*.179,(w-2*m)*.20,h*.18)
            if h>w*1.27:y=int(h*.345);r=min(u*.18,h*.15)
            a=w*.265;b=w*.735
            label(d,"Wide",(int(a-r),int(y-r-u*.11),int(a+r),int(y-r-u*.018)),u*.05,cream,align="center")
            label(d,"Narrow",(int(b-r),int(y-r-u*.11),int(b+r),int(y-r-u*.018)),u*.05,cream,align="center")
            circle_iris(d,a,y,r,.66+.12*t,True);circle_iris(d,b,y,r,.32-.10*t,True)
            label(d,"More light",(m,int(y+r+u*.035),int(w*.48),int(y+r+u*.145)),u*.044,cream,align="center")
            label(d,"Less light",(int(w*.52),int(y+r+u*.035),w-m,int(y+r+u*.145)),u*.044,cream,align="center")
        elif k=="sensor":
            type_heading(d,"From light to signal",w,h)
            # Macro board stays visible; the bottom annotation visualizes the signal.
            y=int(h*.69);x0=m;x1=int(w*.29);x2=int(w*.49)
            for off in [-.03,0,.03]:
                yy=y+h*off;d.line((x0,yy,x1,yy),fill=gold,width=stroke);d.polygon([(x1,yy),(x1-u*.02,yy-u*.012),(x1-u*.02,yy+u*.012)],fill=gold)
            d.rounded_rectangle((x1+u*.016,y-u*.058,x2,y+u*.058),radius=int(u*.013),fill="#314a3d",outline="#ba8d56",width=stroke)
            for col in range(4):
                for row in range(3):
                    xx=x1+u*.038+col*(x2-x1-u*.056)/4;yy=y-u*.035+row*u*.035
                    q=u*.011;d.rectangle((xx-q,yy-q,xx+q,yy+q),fill=gold if col<math.ceil(t*4) else "#799385")
            pts=[];end=max(2,int((w-m-x2)*t))
            for j in range(0,end,2):pts.append((x2+j,y+u*.036*math.sin(j/u*math.pi*19)))
            if len(pts)>1:d.line(pts,fill=cream,width=stroke+1)
            label(d,"Light",(m,int(h*.75),x1,int(h*.82)),u*.036,cream,align="center")
            label(d,"Sensor",(x1,int(h*.75),x2,int(h*.82)),u*.036,cream,align="center")
            label(d,"Electrical signal",(x2,int(h*.75),w-m,int(h*.82)),u*.036,cream,align="center")
        elif k=="text":
            words=summary_words(s)
            # End on the subject image, no generic 'Takeaway' slide. Caption carries narration.
            if self.photo and not words:return im
            if words:
                for i,word in enumerate(words):
                    if progress>=i*.17:
                        x=m;y=int(h*.57)+i*int(u*.069)
                        d.text((x,y),word,font=font(max(12,int(u*.056))),fill=cream,stroke_width=1,stroke_fill="#18120e")
            elif not self.photo:
                concise=re.sub(r"^(?:remember|key takeaway|in short|to summarize|bottom line|in summary)\s*[:,.-]?\s*","",s["narration"],flags=re.I)
                label(d,concise,(m,int(h*.23),w-m,int(h*.76)),u*.062,cream)
        else:
            # General data layouts keep the matched image strip; no filler decorative text.
            photo=self.photo is not None; dark=k=="comparison";fg=cream if dark else ink
            top=int(h*.34 if photo and not dark else h*.22);bottom=int(h*.81)
            if not photo or dark:type_heading(d,s["title"],w,h,fg)
            labels=s["labels"];n=len(labels)
            if k=="comparison":
                centers=[w*.27,w*.73];height=bottom-top
                for i,(x,txt) in enumerate(zip(centers,labels)):
                    accent=gold if progress>=i*.18 else "#8b745e"
                    d.line((x-u*.09,top+u*.03,x+u*.09,top+u*.03),fill=accent,width=stroke*2)
                    label(d,txt,(int(x-w*.20),top+u*.09,int(x+w*.20),bottom-u*.02),u*.048,fg,align="center")
                d.line((w*.5,top,w*.5,bottom),fill="#aa8a68",width=stroke)
            elif k=="chart":
                rh=(bottom-top)/n;maxv=max(s["values"]) or 1
                for i,(txt,val) in enumerate(zip(labels,s["values"])):
                    y=top+i*rh;label(d,txt,(m,y,w-m-u*.21,y+rh*.40),min(u*.038,rh*.28),fg)
                    label(d,f"{val:g}",(w-m-u*.21,y,w-m,y+rh*.40),min(u*.038,rh*.28),fg,align="center")
                    d.rounded_rectangle((m,y+rh*.49,w-m,y+rh*.80),radius=4,fill="#ceb89d")
                    extent=(w-2*m)*val/maxv*t
                    if extent>0:d.rounded_rectangle((m,y+rh*.49,m+extent,y+rh*.80),radius=4,fill="#86532d")
            else:
                rh=(bottom-top)/n;dot=m+u*.035
                for i,txt in enumerate(labels):
                    y=top+i*rh;cy=y+rh*.5
                    if i<n-1:d.line((dot,cy,dot,cy+rh),fill="#af8b65",width=stroke)
                    r=u*.010;d.ellipse((dot-r,cy-r,dot+r,cy+r),fill="#8e5429" if t*n>=i else "#c8ad8a")
                    label(d,txt,(m+u*.09,y+2,w-m,y+rh-2),min(u*.049,rh*.36),fg)
        return im

def animate(plan,s,source,output,w,h,n,background=None):
    scene=Cinematic(plan,s,w,h,background)
    scene.frame(1).save(source)
    encode_frames(output,w,h,n,scene.frame)
