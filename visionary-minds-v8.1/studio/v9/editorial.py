"""V9 local footage verification and deterministic pixel-level scoring.
No API key, no claim that pixel statistics are semantic or aesthetic proof.
"""
from pathlib import Path
import hashlib, json, re, subprocess
import numpy as np
from studio.core import probe
from studio.v5.spec import validate

LICENSES={"CC0-1.0","CC-BY-4.0","Public-Domain","Operator-Owned","Pexels"}
STOP=set("a an the this that of to in is are and or with it as by from on for at how into then more less first can you see".split())
def terms(s):
    return set(re.findall(r"[a-z0-9]+",s.lower()))-STOP

def digest(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for part in iter(lambda:f.read(1024*1024),b""):h.update(part)
    return h.hexdigest()

def analyze(path, limit=12):
    """Sample evenly across source; distinguish clipping, edge detail and temporal change."""
    p=probe(path);v=next(s for s in p["streams"] if s["codec_type"]=="video")
    duration=float(p["format"]["duration"])
    if not 0<duration<=3600:raise ValueError("Unsupported video duration")
    count=min(limit,max(2,int(duration)))
    raw=subprocess.check_output(["ffmpeg","-v","error","-threads","1","-i",str(path),"-vf",f"fps={count/duration:.8f},scale=160:90:flags=area,format=gray","-frames:v",str(count),"-f","rawvideo","-threads","1","-"],timeout=120)
    if len(raw)%14400 or len(raw)<28800:raise ValueError("Insufficient decoded samples")
    frames=np.frombuffer(raw,np.uint8).reshape(-1,90,160).astype(np.float32)/255
    black=(frames<.04).mean(axis=(1,2));white=(frames>.96).mean(axis=(1,2))
    edge=(np.abs(np.diff(frames,axis=1)).mean(axis=(1,2))+np.abs(np.diff(frames,axis=2)).mean(axis=(1,2)))/2
    changes=np.abs(np.diff(frames,axis=0)).mean(axis=(1,2))
    blank=float(np.mean((black>.95)|(white>.95)|(frames.std(axis=(1,2))<.012)))
    score=round(float(0.45*min(1,np.median(edge)/.03)+.35*(1-blank)+.20*min(1,np.median(changes)/.03)),3)
    return {"samples":len(frames),"resolution":[v["width"],v["height"]],"duration":duration,"median_edge":round(float(np.median(edge)),4),"median_motion":round(float(np.median(changes)),4),"blank_fraction":round(blank,3),"score":score,"accepted":bool(blank<=.25 and min(v["width"],v["height"])>=360 and np.median(edge)>=.006 and np.median(changes)>=.002)}

def load_catalog(path):
    path=Path(path).resolve();rows=json.loads(path.read_text());out=[]
    if not isinstance(rows,list) or len(rows)>200:raise ValueError("Expected <=200 catalog entries")
    for row in rows:
        required={"path","tags","license","creator","source_url","sha256"}
        if set(row)!=required or row["license"] not in LICENSES:raise ValueError("Unapproved or incomplete rights declaration")
        if not isinstance(row["creator"],str) or not row["creator"].strip() or not isinstance(row["tags"],list) or not row["tags"] or any(not isinstance(t,str) or not t.strip() for t in row["tags"]):raise ValueError("Missing creator or tags")
        if not isinstance(row["source_url"],str) or not row["source_url"].startswith("https://"):raise ValueError("HTTPS provenance URL required")
        f=(path.parent/row["path"]).resolve()
        if not f.is_relative_to(path.parent) or f.suffix.lower() not in (".mp4",".mov",".webm",".mkv"):raise ValueError("Catalog file must be local video beneath catalog directory")
        if not re.fullmatch("[0-9a-f]{64}",row["sha256"]) or digest(f)!=row["sha256"]:raise ValueError("Footage checksum mismatch")
        out.append((f,row))
    return out

def select(plan,catalog,clip_model=None):
    """Preserve explanatory graphics; rank real B-roll using tagged relevance + measured quality."""
    audit=[];used=set();cache={}
    entries=load_catalog(catalog) if catalog else []
    for s in plan["shots"]:
        if s["route"]!="photo":continue
        ranked=[]
        for f,r in entries:
            overlap=terms(s["narration"]) & terms(" ".join(r["tags"]))
            if len(overlap)<2 or r["sha256"] in used:continue
            if f not in cache:cache[f]=analyze(f)
            q=cache[f]
            eligible=q["accepted"] and q["duration"]>=max(4,len(s["narration"].split())/1.5+2)
            semantic=clip_model.score(f,s["narration"]) if clip_model and eligible else None
            relevance=min(1,len(overlap)/4)
            score=.6*relevance+.4*q["score"] if semantic is None else .4*relevance+.35*q["score"]+.25*max(0,semantic)
            info={"shot":s["id"],"source_url":r["source_url"],"creator":r["creator"],"license":r["license"],"sha256":r["sha256"],"matched_terms":sorted(overlap),"vision":q,"clip_cosine":semantic,"rank_score":round(score,3),"eligible":bool(eligible),"selected":False}
            audit.append(info)
            if eligible:ranked.append((score,str(f),f,r,info))
        if ranked:
            _,_,f,r,info=max(ranked,key=lambda x:x[:2]);info["selected"]=True;used.add(r["sha256"])
            s.update(route="asset_video",asset=str(f),rights=f'{r["license"]}; {r["creator"]}; {r["source_url"]}',prompt="",visual_intent="licensed real footage",rationale="V9 ranked licensed footage by scene tags and sampled pixel quality.")
    return validate(plan),audit

class LocalCLIP:
    """Optional genuine learned visual/text similarity using operator-installed weights."""
    def __init__(self,path):
        import torch
        from transformers import CLIPModel,CLIPProcessor
        self.torch=torch;self.model=CLIPModel.from_pretrained(str(path),local_files_only=True).eval()
        self.processor=CLIPProcessor.from_pretrained(str(path),local_files_only=True)
    def score(self,video,text):
        from PIL import Image
        import io
        duration=float(probe(video)["format"]["duration"])
        pictures=[]
        for t in (.15,.5,.85):
            data=subprocess.check_output(["ffmpeg","-v","error","-ss",str(duration*t),"-i",str(video),"-frames:v","1","-f","image2pipe","-vcodec","png","-threads","1","-"],timeout=30)
            pictures.append(Image.open(io.BytesIO(data)).convert("RGB"))
        inputs=self.processor(text=[text],images=pictures,return_tensors="pt",padding=True)
        with self.torch.inference_mode():
            result=self.model(**inputs)
            a=self.torch.nn.functional.normalize(result.image_embeds,dim=-1)
            b=self.torch.nn.functional.normalize(result.text_embeds,dim=-1)
            return float((a@b.T).mean())
