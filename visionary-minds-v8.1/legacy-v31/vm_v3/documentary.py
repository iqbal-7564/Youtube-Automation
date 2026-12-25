"""Cinematic quantum preview: offline procedural Blender imagery + continuous narrated edit.
No visual API, no stock footage. The visualizations represent concepts, not actual microscopy.
"""
from __future__ import annotations
import argparse, json, math, os, subprocess, tempfile, time, wave
from pathlib import Path
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter
import numpy as np
from .engine import call, qa, checksum, write_json, srt_time
W,H,FPS=1080,1920,30
ROOT=Path(__file__).resolve().parent.parent
SOURCE_URLS=[
"https://openstax.org/books/university-physics-volume-3/pages/7-6-the-quantum-tunneling-of-particles-through-potential-barriers",
"https://volga.eng.yale.edu/teaching-resources/flash-drives/methods-and-materials",
"https://www-inst.eecs.berkeley.edu/~ee16a/sp20/mt2_ans.pdf#page=14"]
# Timing based on the requested performance and measured silence between natural phrases;
# this is not a word-level transcription/alignment.
CAPTIONS=[
(.48,2.25,"Inside the chip in your phone,"),
(2.5,4.24,"something extraordinary happens."),
(4.88,6.98,"An electron can cross a barrier"),
(7.43,9.10,"even when it doesn't have enough energy"),
(9.10,10.45,"to climb over it."),
(11.01,12.31,"Its quantum wave"),
(12.54,14.26,"fades inside that barrier,"),
(14.70,16.30,"but there's still a chance"),
(16.30,18.13,"of finding the electron on the other side."),
(18.78,19.89,"The thinner the barrier,"),
(20.34,21.93,"the easier the crossing."),
(22.44,23.35,"Flash memory"),
(23.62,26.82,"uses this effect to store electric charge,"),
(27.40,29.15,"and remember your data."),
]
SHOT_PLAN=[
(0,4.40,"phone","phone"),
(4.40,7.10,"chip","chip"),
(7.10,11.0,"barrier_thick","classical"),
(11.0,18.35,"barrier_thick","wave"),
(18.35,22.40,"barrier_thin","thin"),
(22.40,27.40,"memory","memory"),
(27.40,30.0,"phone_close","phone_close"),
]
NARRATION="Inside the chip in your phone, something extraordinary happens. An electron can cross a barrier even when it doesn't have enough energy to climb over it. Its quantum wave fades inside that barrier, but there's still a chance of finding the electron on the other side. The thinner the barrier, the easier the crossing. Flash memory uses this effect to store electric charge, and remember your data."
def smooth(x):
    x=max(0,min(1,x));return x*x*(3-2*x)
def interp(a,b,q):return a+(b-a)*q
@lru_cache(maxsize=12)
def font(size,bold=True):
    names=["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf","/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf","C:/Windows/Fonts/arialbd.ttf"] if bold else ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf","/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf","C:/Windows/Fonts/arial.ttf"]
    for s in names:
        if Path(s).is_file():return ImageFont.truetype(s,size)
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf",size)
def wrap(t,size,max_w,bold=True):
    rows=[]; current=""; f=font(size,bold)
    for w in t.split():
        n=(current+" "+w).strip()
        if current and f.getlength(n)>max_w:rows.append(current);current=w
        else:current=n
    return rows+[current] if current else rows
@lru_cache(maxsize=10)
def plate(path):
    im=Image.open(path).convert("RGB")
    return ImageEnhance.Contrast(ImageEnhance.Color(im.filter(ImageFilter.GaussianBlur(.40))).enhance(.93)).enhance(1.065)
@lru_cache(maxsize=1)
def grade():
    y,x=np.mgrid[0:H,0:W].astype(np.float32)
    r=((x-W/2)/(W/2))**2+((y-H/2)/(H/2))**2
    top=80*np.clip(1-y/400,0,1)**1.4
    bot=180*np.clip((y-H*.65)/(H*.34),0,1)**.9
    vign=35*np.clip(r-.4,0,1)
    alpha=np.clip(top+bot+vign,0,215).astype(np.uint8)
    arr=np.zeros((H,W,4),np.uint8);arr[:,:,:3]=[4,10,17];arr[:,:,3]=alpha
    return Image.fromarray(arr)
def view(src,p,mode):
    # Native output crop animated continuously; source is a physically-lit plate.
    cfg={"phone":(1.02,1.16,.50,.52,.48,.50),"chip":(1.12,1.31,.50,.52,.43,.50),
         "classical":(1.02,1.11,.49,.5,.48,.50),"wave":(1.11,1.19,.50,.52,.50,.48),
         "thin":(1.06,1.17,.49,.51,.49,.52),"memory":(1.02,1.12,.52,.49,.50,.51),
         "phone_close":(1.15,1.04,.51,.50,.50,.49)}
    a,b,ax,bx,ay,by=cfg[mode];q=smooth(p);zoom=interp(a,b,q);target=W/H
    if src.width/src.height>target:hh=src.height/zoom;ww=hh*target
    else:ww=src.width/zoom;hh=ww/target
    x=(src.width-ww)*interp(ax,bx,q);y=(src.height-hh)*interp(ay,by,q)
    return src.transform((W,H),Image.Transform.EXTENT,(x,y,x+ww,y+hh),resample=Image.Resampling.BICUBIC)
def text(d,x,y,t,size,fill=(247,250,249),bold=True,anchor="mm",stroke=0):
    d.text((x,y),t,font=font(size,bold),fill=fill,anchor=anchor,stroke_width=stroke,stroke_fill=(4,11,18))
def line(d,pts,fill,width=3):
    d.line(pts,fill=fill,width=width,joint="curve")
def glow_curve(draw,points,col=(91,239,240),width=5):
    dark=tuple(int(v*.31) for v in col)
    line(draw,points,dark,width+11);line(draw,points,tuple(int(v*.70) for v in col),width+4);line(draw,points,col,width)
def glow_dot(d,x,y,r,col):
    x=int(x);y=int(y);d.ellipse((x-r-9,y-r-9,x+r+9,y+r+9),fill=tuple(int(c*.30) for c in col));d.ellipse((x-r-3,y-r-3,x+r+3,y+r+3),fill=tuple(int(c*.65) for c in col));d.ellipse((x-r,y-r,x+r,y+r),fill=col);d.ellipse((x-r*.4,y-r*.5,x+r*.05,y-r*.05),fill=(241,255,255))
def annotation(im,label,small=None,y=245):
    d=ImageDraw.Draw(im);text(d,W/2,y,label,44,(238,248,250),True,stroke=2)
    if small:text(d,W/2,y+55,small,24,(193,219,229),False,stroke=1)
def wave_overlay(im,mode,p,t):
    # A deliberately diagrammatic wave trace superimposed on material CGI.
    d=ImageDraw.Draw(im,"RGBA")
    x0,x1=116,964;y=1030
    # Thin and thick film positions on screen are intentionally descriptive, not atomic-scale measurements.
    left,right=(464,607) if mode=="wave" else (508,575)
    overlay=Image.new("RGBA",(W,H));o=ImageDraw.Draw(overlay)
    o.rounded_rectangle((75,y-180,1005,y+195),radius=30,fill=(3,12,19,183),outline=(117,172,180,100),width=2)
    o.rectangle((left,y-116,right,y+115),fill=(235,158,64,74),outline=(255,194,108,215),width=3)
    o.line([(x0,y),(x1,y)],fill=(158,190,202,96),width=2)
    strength=1.9 if mode=="wave" else .8
    pts=[];env=[]
    for i in range(280):
        x=interp(x0,x1,i/279);amp=73
        if x<left:f=(x-left)/32
        elif x<=right:amp*=math.exp(-strength*(x-left)/(right-left));f=0
        else:amp*=math.exp(-strength);f=(x-right)/32
        pts.append((x,y-amp*math.cos(f)));env.append((x,y-amp))
    o.line(env,fill=(83,189,197,150),width=2);o.line([(x,2*y-v) for x,v in env],fill=(83,189,197,126),width=2)
    reveal=max(4,round(len(pts)*(.15+.85*smooth(p*1.65))))
    o.line(pts[:reveal],fill=(36,110,128,190),width=15);o.line(pts[:reveal],fill=(115,245,246,255),width=5)
    o.ellipse((pts[reveal-1][0]-7,pts[reveal-1][1]-7,pts[reveal-1][0]+7,pts[reveal-1][1]+7),fill=(224,255,246,255))
    text(o,left+(right-left)/2,y-148,"BARRIER",25,(255,196,115),True)
    text(o,x0,y+151,"INCIDENT",23,(205,231,237),True,"lm")
    text(o,x1,y+151,"TRANSMITTED",23,(205,231,237),True,"rm")
    im.alpha_composite(overlay) if im.mode=="RGBA" else im.paste(overlay,(0,0),overlay)
def classical_overlay(im,p):
    d=ImageDraw.Draw(im,"RGBA")
    # Short explanatory visual, separated from the physical render by its schematic label.
    y=1125;start=152;edge=480
    q=smooth(p*2) if p<.50 else 1-smooth((p-.50)*2)
    x=interp(start,edge-19,q); 
    overlay=Image.new("RGBA",(W,H));o=ImageDraw.Draw(overlay)
    o.rounded_rectangle((85,992,995,1245),radius=30,fill=(4,11,18,177))
    o.rectangle((edge,1015,edge+124,1203),fill=(210,143,63,110),outline=(255,188,92,255),width=3)
    o.line([(118,y),(951,y)],fill=(167,209,222,105),width=2)
    o.line([(start,y),(x,y)],fill=(80,214,223,190),width=5)
    o.ellipse((x-25,y-25,x+25,y+25),fill=(75,234,239,245),outline=(238,255,255,255),width=3)
    text(o,edge+62,975,"ENERGY BARRIER",27,(255,199,124),True,stroke=1)
    text(o,540,1215,"Classical particle reflects",29,(232,248,253),True)
    im.paste(overlay,(0,0),overlay)
def paint_shot(assets,shot,t):
    a,b,asset,mode=shot;p=max(0,min(1,(t-a)/(b-a)));im=view(plate(str(assets/(asset+".png"))),p,mode)
    im.paste(grade(),(0,0),grade())
    if mode=="phone":
        if t<3.6:annotation(im,"QUANTUM PHYSICS","Inside your phone",207)
    elif mode=="chip":
        pass
    elif mode=="classical":
        annotation(im,"The classical energy barrier","Conceptual model",195);classical_overlay(im,p)
    elif mode in ("wave","thin"):
        annotation(im,"Quantum tunneling" if mode=="wave" else "A thinner barrier","Conceptual wave visualization",195);wave_overlay(im,mode,p,t)
    elif mode=="memory":
        annotation(im,"Flash memory","Simplified floating-gate cutaway",195)
        # Point to charge markers on the represented floating gate. The plate itself includes the markers.
        d=ImageDraw.Draw(im,"RGBA")
        if p>.15:
            color=(151,248,244,235)
            line(d,[(585,863),(735,1190),(929,1190)],color,3)
            d.ellipse((579,857,591,869),fill=color)
            text(d,928,1226,"Stored charge",31,(222,250,249),True,"rm",2)
    elif mode=="phone_close":
        if t>28.9:annotation(im,"Quantum physics. Everyday life.",None,220)
    return im
def frame(assets,t,total=30):
    tt=t*30/total
    ix=next((i for i,s in enumerate(SHOT_PLAN) if s[0]<=tt<s[1]),len(SHOT_PLAN)-1)
    shot=SHOT_PLAN[ix];im=paint_shot(assets,shot,tt)
    # Subtle match dissolves, not template fades. Maintain underlying narrative timing.
    if ix and tt-shot[0]<.18:
        prev=paint_shot(assets,SHOT_PLAN[ix-1],SHOT_PLAN[ix-1][1]-.001);alpha=smooth((tt-shot[0])/.18);im=Image.blend(prev,im,alpha)
    d=ImageDraw.Draw(im)
    # Minimal watermark, subtitles over natural vignette. No blocks, decorative numbers or progress bar.
    text(d,76,88,"VISIONARY MINDS",27,(216,238,241),True,"lm",1)
    active=next((x for a,b,x in CAPTIONS if a<=tt<b),None)
    if active:
        size=57;lines=wrap(active,size,880)
        if len(lines)>2:size=48;lines=wrap(active,size,880)
        for i,l in enumerate(lines):
            text(d,510,1590+(i-(len(lines)-1)/2)*(size+12),l,size,(253,252,248),True,"mm",3)
    return im
def local_voice(path):
    # Optional installed, cached male Kokoro voice. No audio-network requests here.
    os.environ["HF_HUB_OFFLINE"]="1";os.environ["TRANSFORMERS_OFFLINE"]="1"
    from kokoro import KPipeline
    chunks=[np.asarray(a,dtype=np.float32) for _,_,a in KPipeline(lang_code='a',repo_id="hexgrad/Kokoro-82M")(NARRATION,voice=os.getenv("VM_KOKORO_VOICE","am_michael"),speed=1.0)]
    if not chunks:raise RuntimeError("No local narration; cache Kokoro model or provide --narration")
    raw=np.concatenate(chunks);assert np.isfinite(raw).all() and np.max(np.abs(raw))>.01
    with wave.open(str(path),"wb") as w:w.setparams((1,2,24000,0,"NONE",""));w.writeframes((np.clip(raw,-1,1)*32767).astype("<i2").tobytes())
def prepare_plates(assets):
    assets.mkdir(parents=True,exist_ok=True)
    wanted=[x for x in ["phone","barrier_thick","barrier_thin","memory","phone_close"] if not (assets/(x+".png")).exists()]
    if wanted:
        env={**os.environ,"VM_PLATES":",".join(wanted)}
        call("blender","-b","-t",str(min(7,os.cpu_count() or 4)),"-P",ROOT/"vm_v3"/"blender_documentary.py","--",assets,env=env)
    if not (assets/"chip.png").exists():call("blender","-b","-t","5","-P",ROOT/"vm_v3"/"blender_hero.py","--",assets/"chip.png")
def produce(assets,voice,output,make_plates=False):
    output=Path(output).absolute();assets=Path(assets).absolute();output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists():raise FileExistsError(output)
    if make_plates:prepare_plates(assets)
    for _,_,name,_ in SHOT_PLAN:
        if not (assets/(name+".png")).is_file():raise FileNotFoundError(assets/(name+".png"))
    start=time.monotonic()
    with tempfile.TemporaryDirectory(prefix="documentary-",dir=output.parent) as tmp:
        tmp=Path(tmp);provider="operator-supplied continuous narration"
        if voice is None:
            voice=tmp/"male-local.wav";local_voice(voice);provider="Kokoro locally cached male voice"
        input_voice=Path(voice).absolute()
        pr=json.loads(call("ffprobe","-v","error","-show_format","-of","json",input_voice,capture_output=True).stdout)
        total=float(pr["format"]["duration"])
        if not 15<total<60:raise ValueError("Narration must be 15–60 seconds")
        frames=math.ceil(total*FPS)
        silent=tmp/"portrait.mp4";cmd=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","veryfast","-crf","19","-threads","5","-pix_fmt","yuv420p",str(silent)]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            for i in range(frames):
                if i%150==0:print(f"Editing frame {i}/{frames}",flush=True)
                proc.stdin.write(frame(assets,i/FPS,total).tobytes())
            proc.stdin.close();err=proc.stderr.read()
            if proc.wait():raise RuntimeError(err.decode())
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
        pending=tmp/"final.mp4"
        call("ffmpeg","-v","error","-y","-i",silent,"-i",input_voice,"-af","loudnorm=I=-16:TP=-1.5:LRA=7","-c:v","copy","-c:a","aac","-b:a","192k","-ar","48000","-movflags","+faststart","-shortest",pending)
        q=qa(pending,total)
        report={"version":"3.1-documentary","topic":"Quantum tunneling in your phone","lesson":"quantum-tunneling","evidence_urls":SOURCE_URLS,"technical_pass":q["technical_pass"],"quality":q,"visual_api_calls":0,"external_visual_assets":0,"visuals":[{"source":"Original procedural Blender plates and continuous camera movement","asset":name,"visual":mode,"start":round(a*total/30,3),"end":round(b*total/30,3),"caption_phrases":[v for x,y,v in CAPTIONS if a<=x<b]} for a,b,name,mode in SHOT_PLAN],"voice":provider,"caption_timing":"Approximate phrase timing based on requested performance and measured silence; not verified word-level alignment.","music":"none","video_sha256":checksum(pending),"render_seconds":round(time.monotonic()-start,2),"editorial_review":"Human review required; CGI concept illustrations are not literal camera footage.","publish":False}
        write_json(output.with_suffix(".report.json"),report)
        if not q["technical_pass"]:raise RuntimeError("Technical QC failed")
        pending.replace(output)
        srt=[]
        for i,(a,b,v) in enumerate(CAPTIONS,1):srt.append(f"{i}\n{srt_time(a*total/30)} --> {srt_time(b*total/30)}\n{v}\n")
        output.with_suffix(".srt").write_text("\n".join(srt),encoding="utf-8")
        print(json.dumps(q,indent=2),flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--plates",type=Path,required=True);p.add_argument("--narration",type=Path);p.add_argument("--output",type=Path,required=True);p.add_argument("--render-plates",action="store_true");a=p.parse_args();produce(a.plates,a.narration,a.output,a.render_plates)
if __name__=="__main__":main()
