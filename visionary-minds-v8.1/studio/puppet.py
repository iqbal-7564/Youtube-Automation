"""Code-only talking presenter: local Blender pose plates, energy-driven lip motion.

No trained avatar/lip-sync model. The speech animation uses audio energy plus a
simple spelling-to-mouth-shape heuristic; it is not phoneme-level forced alignment.
"""
from __future__ import annotations
import math,re,os,subprocess,wave,shutil,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter,ImageDraw
from .core import FPS,run,offline_env
PACKAGE=Path(__file__).resolve().parent.parent
POSES=("rest","small","open","wide","round","blink")
W,H=540,960
def ensure_plates(cache,progress=print):
    cache=Path(cache).resolve();cache.mkdir(parents=True,exist_ok=True)
    missing=[p for p in POSES if not (cache/(p+".png")).is_file()]
    if missing:
        if not shutil.which("blender"):raise RuntimeError("Install Blender or use the supplied presenter pose cache")
        progress("Creating original 3D presenter poses locally with Blender: "+", ".join(missing))
        env=offline_env();env.update(VM_HEAD_POSES=",".join(missing),VM_HEAD_SAMPLES="20")
        subprocess.run(["blender","-b","-t","6","-P",str(PACKAGE/"studio"/"blender_presenter.py"),"--",str(cache)],check=True,env=env,stdin=subprocess.DEVNULL)
        if not all((cache/(p+".png")).is_file() for p in POSES):raise RuntimeError("Blender failed to create pose plates")
    return cache
def blend_patch(base,patch,position):
    """Place a cropped render using a feathered border, preserving unchanged background."""
    a=Image.new("L",patch.size,0);d=ImageDraw.Draw(a);pad=8
    d.rectangle((pad,pad,patch.width-pad-1,patch.height-pad-1),fill=255)
    a=a.filter(ImageFilter.GaussianBlur(5))
    out=base.copy();out.paste(patch,position,a);return out
def plates(cache):
    cache=Path(cache);base=Image.open(cache/"rest.png").convert("RGB").filter(ImageFilter.GaussianBlur(.48))
    if base.size!=(W,H):raise ValueError("Presenter rest plate has wrong dimensions")
    out={"rest":base}
    positions=json.loads((cache/"positions.json").read_text()) if (cache/"positions.json").is_file() else {}
    for p in POSES[1:]:
        im=Image.open(cache/(p+".png")).convert("RGB").filter(ImageFilter.GaussianBlur(.48))
        if im.size==base.size:out[p]=im
        else:
            pos=tuple(positions.get(p, (int(W*.16),H-int(H*.75)) if p=="blink" else (int(W*.27),H-int(H*.60))))
            out[p]=blend_patch(base,im,pos)
    return out
def approximate_visemes(text):
    # Orthographic, language-dependent approximation, intentionally not a linguistic alignment engine.
    chunks=re.findall(r"th|sh|ch|ee|oo|ou|ow|ai|ay|ea|[a-z]|[.,!?;:]",text.lower())
    result=[]
    for c in chunks:
        if c in ".,!?;:":result.append(("rest",1.2));continue
        if c in ("m","b","p"):result.append(("rest",.65))
        elif c in ("o","u","oo","ou","ow","w","q"):result.append(("round",1.35))
        elif c in ("e","i","ee","ea","ai","ay","y"):result.append(("wide",1.3))
        elif c in ("a","h","r"):result.append(("open",1.25))
        else:result.append(("small",.75))
    return result or [("small",1)]
def mouth_track(wav,text,frames):
    with wave.open(str(wav),"rb") as f:
        if f.getsampwidth()!=2:raise ValueError("Presenter requires signed 16-bit PCM")
        rate=f.getframerate();ch=f.getnchannels();x=np.frombuffer(f.readframes(f.getnframes()),dtype="<i2").astype(np.float32)
        x=x.reshape(-1,ch).mean(axis=1)/32768
    rms=[];win=max(1,round(rate*.048))
    for i in range(frames):
        center=round((i+.5)*rate/FPS);y=x[max(0,center-win//2):min(len(x),center+win//2)]
        rms.append(float(np.sqrt(np.mean(y*y))) if len(y) else 0.)
    rms=np.asarray(rms)
    reference=max(.008,np.quantile(rms,.87))
    a=np.clip((rms-reference*.065)/(reference*.72),0,1)**.67
    # A mild temporal filter. Silence closes the lips.
    a=np.convolve(a,[.11,.22,.34,.22,.11],mode="same") if frames>=5 else a
    a[rms<reference*.025]=0
    # Allocate the synthetic viseme sequence to active speech energy, not silent gaps.
    seq=approximate_visemes(text);weights=np.cumsum([p[1] for p in seq])
    active=np.cumsum(np.maximum(0,rms-reference*.045))
    q=active/max(1e-7,active[-1])*weights[-1] if len(active) else np.zeros(frames)
    labels=[seq[min(len(seq)-1,int(np.searchsorted(weights,z)))][0] for z in q]
    # Closed consonants hold briefly; otherwise retain small motion.
    return a,labels
def render_presenter(wav,text,output,cache=None,seconds=None,progress=print):
    cache=ensure_plates(cache or PACKAGE/"assets"/"presenter",progress)
    images=plates(cache)
    with wave.open(str(wav),"rb") as f:duration=f.getnframes()/f.getframerate()
    frames=max(1,math.ceil((seconds or duration)*FPS))
    a,labels=mouth_track(wav,text,frames)
    base=images["rest"];positions=json.loads((cache/"positions.json").read_text()) if (cache/"positions.json").is_file() else {}
    bx,by=positions.get("blink",(86,240))
    with Image.open(cache/"blink.png") as blink_raw:bw,bh=blink_raw.size
    blink_box=(bx,by,bx+bw,by+bh);blink=images["blink"].crop(blink_box)
    # Broad feather mask for tiny localized head nods and lean (2D rather than an articulated rig).
    mask=Image.new("L",(W,H),0);d=ImageDraw.Draw(mask);d.rounded_rectangle((24,52,W-24,660),radius=70,fill=255);mask=mask.filter(ImageFilter.GaussianBlur(32))
    # Render a continuous 30fps synthetic image sequence with no network or external avatar API.
    args=["ffmpeg","-nostdin","-v","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","pipe:0","-an","-c:v","libx264","-preset","veryfast","-crf","18","-threads","3","-pix_fmt","yuv420p",str(output)]
    process=subprocess.Popen(args,stdin=subprocess.PIPE,stderr=subprocess.PIPE,env=offline_env())
    previous=base
    try:
        for i in range(frames):
            t=i/FPS;amplitude=float(a[i]);kind=labels[i]
            if kind=="rest":
                # Approximate bilabial closure; some energy can precede the vowel.
                mouth=Image.blend(base,images["small"],amplitude*.22)
            elif kind=="open":
                mouth=Image.blend(images["small"],images["open"],amplitude)
                mouth=Image.blend(base,mouth,min(1,amplitude*1.35))
            else:
                mouth=Image.blend(base,images[kind],min(1,amplitude*1.12))
            # Smooth pose changes over adjacent frames, then blend shut-eye render at blink beats.
            mouth=Image.blend(previous,mouth,.75);previous=mouth
            blink_amount=0.0
            for b in (2.7,6.35,10.2,14.9,19.15,23.3,27.6,31.9,36.3,41.0,47.2,52.4,57.9):
                if abs(t-b)<.115:blink_amount=max(blink_amount,1-abs(t-b)/.115)
            if blink_amount:
                patch=mouth.crop(blink_box);mouth.paste(Image.blend(patch,blink,blink_amount),(bx,by))
            # Subtle, continuous camera drift. The facial movement itself is rendered pose changes.
            moved=mouth.rotate(.24*math.sin(t*.84),resample=Image.Resampling.BICUBIC,center=(W/2,520),translate=(int(2.1*math.sin(t*.81)),int(1.6*math.sin(t*1.44))))
            mouth=Image.composite(moved,mouth,mask)
            zoom=1.014+.010*(1+math.sin(t*.41))/2;ww=W/zoom;hh=H/zoom
            dx=(W-ww)*(.5+.23*math.sin(t*.63));dy=(H-hh)*(.5+.2*math.sin(t*.83+.6))
            frame=mouth.transform((W,H),Image.Transform.EXTENT,(dx,dy,dx+ww,dy+hh),resample=Image.Resampling.BICUBIC)
            process.stdin.write(frame.tobytes())
            if i%300==0 and i:progress(f"Presenter: {i/FPS:.0f}/{frames/FPS:.0f} seconds")
        process.stdin.close();err=process.stderr.read();rc=process.wait()
        if rc:raise RuntimeError(err.decode(errors="replace"))
    except BaseException:
        if process.poll() is None:process.kill()
        process.wait();raise
    return Path(output)
