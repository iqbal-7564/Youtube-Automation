"""Render a real 1080x1920 Shorts-format MP4 from a storyboard or supplied script.
No publishing, no topic discovery, no external model calls.
"""
from __future__ import annotations
import argparse,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.core import read_json,write_json,probe
from studio.v5.spec import from_script,validate
from studio.v5.catalog import select_assets
from studio.v5.config import load
from studio.v5.pipeline import render
from studio.v5.alignment import words

def script_lines(text):
    raw=[x.strip() for x in text.splitlines() if x.strip()]
    if len(raw)==1:raw=[x.strip() for x in re.split(r"(?<=[.!?])\s+",raw[0]) if x.strip()]
    if not raw:raise ValueError("Supply a script. Topic selection and script text must come from the user.")
    if len(words(" ".join(raw)))>300:raise ValueError("Shorts script exceeds 300 words; split into a shorter script.")
    if any(len(words(line))>26 for line in raw):raise ValueError("A spoken shot exceeds 26 words. Insert a line break between short shots.")
    return "\n".join(raw)

def check_short_result(report,video):
    if not report.get("qa",{}).get("passed") or report.get("preview"):raise RuntimeError("Render failed final production technical QA.")
    if report.get("resolution")!=[1080,1920] or report.get("fps")!=30:raise RuntimeError("Output is not full 1080x1920 at 30 fps.")
    if report.get("alignment",{}).get("method")!="local-ASR-transcript-match":raise RuntimeError("Production Shorts require actual ASR timing.")
    p=probe(video);v=next(s for s in p["streams"] if s["codec_type"]=="video");audio=next((s for s in p["streams"] if s["codec_type"]=="audio"),{})
    if (v["width"],v["height"])!=(1080,1920) or v["codec_name"]!="h264" or audio.get("codec_name")!="aac":raise RuntimeError("Video/audio stream format does not meet the Shorts workflow contract.")
    d=float(p["format"]["duration"])
    if not 0<d<=180:raise RuntimeError("Rendered Short must be at most 180 seconds. Shorten the script; do not silently trim narration.")
    return {"resolution":[1080,1920],"fps":30,"seconds":d,"video_codec":"h264","audio_codec":"aac","uploaded_to_youtube":False}

def main():
    p=argparse.ArgumentParser();src=p.add_mutually_exclusive_group(required=True);src.add_argument("--plan");src.add_argument("--script")
    p.add_argument("--topic");p.add_argument("--audio");p.add_argument("--config",required=True);p.add_argument("--catalog")
    p.add_argument("--background-policy",choices=("catalog","local_neural"),default="local_neural")
    p.add_argument("--output",required=True);p.add_argument("--edition",type=int,choices=(8,9),default=9);p.add_argument("--footage-catalog");p.add_argument("--clip-model");p.add_argument("--remotion-brand",action="store_true");a=p.parse_args()
    if a.plan:
        file=Path(a.plan).resolve();raw=read_json(file);raw["format"]="shorts";plan=validate(raw);root=file.parent
    else:
        if not a.topic or not a.topic.strip():raise ValueError("--topic is required with a user script")
        script=Path(a.script).read_text(encoding="utf-8")
        plan=from_script(a.topic,"documentary","shorts",script_lines(script),"adaptive")
        plan["background_policy"]=a.background_policy;root=ROOT
        plan=validate(plan)
        if a.catalog:plan=select_assets(plan,a.catalog)
    if a.plan and a.catalog:raise ValueError("Use an authored plan or a script and catalog, not both.")
    output=Path(a.output).resolve()
    if len(words(" ".join(s["narration"] for s in plan["shots"])))>300:raise ValueError("Plan exceeds 300 narrated words.")
    audit=[]
    if a.edition==9:
        from studio.v9.editorial import select,LocalCLIP
        from studio.v9.camera import direct_camera
        plan,audit=select(plan,a.footage_catalog,LocalCLIP(a.clip_model) if a.clip_model else None)
        plan=direct_camera(plan,ROOT)
    r=render(plan,root,output,load(a.config),provided_audio=a.audio,preview=False,edition=a.edition,footage_audit=audit,remotion_brand=a.remotion_brand)
    result=check_short_result(r,output)
    r["shorts_validation"]=result;write_json(output.with_suffix(".report.json"),r)
    print("Shorts-format MP4 verified:",output)
if __name__=="__main__":main()
