"""Narration plus original synthesized transition whooshes and optional licensed music."""
import hashlib,wave
from pathlib import Path
import numpy as np
from studio.core import media

MUSIC_DIR=Path(__file__).resolve().parents[2]/"assets/music"
RATE=48000

def whoosh_track(path,times,total):
    out=np.zeros(int(total*RATE)+RATE,np.float32)
    n=int(.35*RATE);rng=np.random.default_rng(7)
    noise=np.convolve(rng.standard_normal(n+24),np.ones(24)/24,"valid")[:n]
    sound=(noise*np.sin(np.linspace(0,np.pi,n))**3).astype(np.float32)
    sound*=.16/max(1e-9,np.abs(sound).max())
    for t in times:
        a=max(0,int(t*RATE)-n//2);out[a:a+n]+=sound[:len(out[a:a+n])]
    with wave.open(str(path),"wb") as f:
        f.setparams((1,2,RATE,0,"NONE",""));f.writeframes((np.clip(out,-1,1)*32767).astype("<i2").tobytes())

def pick_music(title,folder=None):
    """A track is used only if <name>.license.txt records where it came from."""
    folder=Path(folder or MUSIC_DIR)
    tracks=sorted(p for p in folder.glob("*") if p.suffix.lower() in (".mp3",".wav",".m4a") and p.with_suffix(".license.txt").is_file())
    if not tracks:return None
    return tracks[int(hashlib.sha256(title.encode()).hexdigest(),16)%len(tracks)]

def mix(narration,dest,cuts,total,title,folder=None):
    sfx=Path(dest).with_name("sfx.wav");whoosh_track(sfx,cuts,total)
    track=pick_music(title,folder)
    master="loudnorm=I=-14:LRA=11:TP=-1.5,aresample=48000"
    args=["-y","-i",narration,"-i",sfx]
    if track:
        args+=["-stream_loop","-1","-i",track]
        graph=("[0:a]asplit=2[voice][key];[2:a]aresample=48000,volume=0.22[bed];"
               "[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=15:release=350[duck];"
               f"[voice][1:a][duck]amix=inputs=3:duration=first:normalize=0,{master}[a]")
    else:graph=f"[0:a][1:a]amix=inputs=2:duration=first:normalize=0,{master}[a]"
    media([*args,"-filter_complex",graph,"-map","[a]","-t",f"{total:.6f}",dest])
    if not track:return None
    return {"file":track.name,"credit":track.with_suffix(".license.txt").read_text(encoding="utf-8").strip()[:500]}
