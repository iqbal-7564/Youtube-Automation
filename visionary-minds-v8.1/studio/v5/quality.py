"""Objective technical metrics plus explicit human editorial review.
These metrics do not prove photorealism, identity or lip synchronization."""
from __future__ import annotations
import json,subprocess,math
from pathlib import Path
import numpy as np
from PIL import Image
from studio.core import media,probe,sha
def photo_check(path):
    with Image.open(path) as im:
        im.load();rgb=im.convert("RGB");w,h=rgb.size;thumb=np.asarray(rgb.resize((160,160))).astype(np.float32)
    if min(w,h)<256:raise ValueError("Source image is smaller than 256px")
    std=float(thumb.std());edge=float(np.abs(np.diff(thumb,axis=0)).mean()+np.abs(np.diff(thumb,axis=1)).mean())
    if std<3 or edge<.35:raise ValueError("Blank or near-featureless source image")
    return {"width":w,"height":h,"pixel_std":round(std,3),"edge_detail_proxy":round(edge,3),"sha256":sha(path)}
def video_check(path,expected=None,start=0,need_motion=False,cfg=None):
    cfg=cfg or {};p=probe(path);v=next((x for x in p["streams"] if x["codec_type"]=="video"),None)
    if not v:raise ValueError("No video stream in source")
    duration=float(p["format"]["duration"])
    if expected is not None and duration+0.12<start+expected:raise RuntimeError(f"Source clip too short ({duration:.2f}s vs needed {start+expected:.2f}s); no freeze padding")
    span=min(expected or duration,15.0);args=["-ss",str(start),"-i",path,"-t",str(span),"-vf","fps=5,scale=160:90","-an","-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    raw=media(args,capture_output=True).stdout;step=160*90*3
    if len(raw)%step or len(raw)<step:raise RuntimeError("Cannot sample source video")
    frames=np.frombuffer(raw,dtype=np.uint8).reshape(-1,90,160,3).astype(np.float32)
    diffs=np.abs(np.diff(frames,axis=0)).mean(axis=(1,2,3)) if len(frames)>1 else np.array([0.])
    motion=float(diffs.mean());frozen=float(np.mean(diffs<.08))
    if need_motion and (motion<float(cfg.get("min_motion",.12)) or frozen>float(cfg.get("max_freeze_fraction",.80))):raise RuntimeError("Motion QA rejected a mostly frozen or static clip. Regenerate the shot; no static fallback.")
    return {"duration":duration,"dimensions":[v["width"],v["height"]],"sample_count":len(frames),"mean_frame_change":round(motion,4),"near_static_fraction":round(frozen,4),"motion_check":need_motion,"sha256":sha(path)}
def review_checklist():
    return [{"id":"photo","check":"Photorealism: no plastic-looking skin, malformed hands, faces or physical objects."},{"id":"identity","check":"Presenter remains the same identity across all shots."},{"id":"sync","check":"Actual speech matches lip movement and captions."},{"id":"motion","check":"No flicker, abrupt freezes, fake camera motion or unnatural body movement."},{"id":"facts","check":"Facts, generated visuals, pronunciation and scientific accuracy are reviewed."},{"id":"rights","check":"Consent, asset rights and exact checkpoint licenses are confirmed for intended use."}]
