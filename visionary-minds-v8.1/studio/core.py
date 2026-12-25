from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess
from pathlib import Path
from dataclasses import dataclass

FORMATS = {"shorts": (1080,1920), "youtube": (1920,1080), "square": (1080,1080)}
STYLES = ("documentary", "talking-head", "explainer", "product", "story", "tutorial", "news", "presentation")
VISUALS = ("text", "diagram", "chart", "image", "footage", "ai_image", "ai_video", "talking_head", "procedural_head")
FPS=30
def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
def write_json(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def clean(s,name,limit,required=True):
    if not isinstance(s,str) or len(s)>limit or any(ord(c)<32 and c not in "\n\t" for c in s) or (required and not s.strip()):
        raise ValueError(f"Invalid {name}: expected text up to {limit} characters")
    return s.strip()
def local_file(root, raw, name, optional=False):
    if not raw and optional:return None
    if not isinstance(raw,str) or not raw.strip() or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://",raw):raise ValueError(f"{name}: local file required")
    p=(root/Path(raw)).resolve()
    if not p.is_file():raise FileNotFoundError(f"{name}: {p}")
    return p
def local_dir(raw,name):
    p=Path(raw).expanduser().resolve()
    if not p.is_dir():raise FileNotFoundError(f"{name}: {p}")
    return p
def validate(plan):
    if not isinstance(plan,dict):raise ValueError("Plan must be a JSON object")
    keys={"title","style","format","scenes","notes"}
    if set(plan)-keys:raise ValueError("Unknown plan fields "+str(set(plan)-keys))
    p={"title":clean(plan.get("title"),"title",150),"style":plan.get("style"),"format":plan.get("format"),"notes":clean(plan.get("notes",""),"notes",6000,False)}
    if p["style"] not in STYLES or p["format"] not in FORMATS:raise ValueError("Unknown style or format")
    scenes=plan.get("scenes")
    if not isinstance(scenes,list) or not 1<=len(scenes)<=100:raise ValueError("Use 1–100 scenes")
    rows=[]
    for i,s in enumerate(scenes):
        if not isinstance(s,dict) or set(s)-{"title","narration","visual","prompt","asset","audio","seconds","labels","values"}:raise ValueError(f"Scene {i+1}: invalid fields")
        v=s.get("visual")
        if v not in VISUALS:raise ValueError(f"Scene {i+1}: unknown visual")
        sec=s.get("seconds",5)
        if type(sec) not in (int,float) or not 1<=sec<=120:raise ValueError("Scene seconds must be between 1 and 120")
        labels=s.get("labels",[]); values=s.get("values",[])
        if not isinstance(labels,list) or len(labels)>6:raise ValueError("At most 6 labels")
        labels=[clean(x,"label",55) for x in labels]
        if not isinstance(values,list) or any(type(x) not in (int,float) or not 0<=x<=1e12 for x in values):raise ValueError("Chart values must be non-negative finite numbers")
        if v=="chart" and (not labels or len(labels)!=len(values)):raise ValueError("Chart needs equal-length labels and values")
        if v=="diagram" and not 2<=len(labels)<=6:raise ValueError("Diagram needs 2–6 labels")
        s2={"title":clean(s.get("title"),"scene title",120),"narration":clean(s.get("narration",""),"narration",1800,False),"visual":v,"prompt":clean(s.get("prompt",""),"prompt",2000,False),"asset":clean(s.get("asset",""),"asset",1000,False),"audio":clean(s.get("audio",""),"audio",1000,False),"seconds":float(sec),"labels":labels,"values":values}
        if v in ("ai_image","ai_video") and not s2["prompt"]:raise ValueError("AI visual prompt required")
        if v in ("image","footage") and not s2["asset"]:raise ValueError("Image/footage needs a local asset")
        rows.append(s2)
    p["scenes"]=rows
    return p

def offline_env():
    env={k:v for k,v in os.environ.items() if not (k.upper().endswith("_API_KEY") or k.upper() in ("HF_TOKEN","HUGGING_FACE_HUB_TOKEN","OPENAI_API_KEY","GROQ_API_KEY"))}
    env.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_DATASETS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",DO_NOT_TRACK="1",PYTHONUTF8="1")
    return env
def run(args,**kwargs):
    return subprocess.run([str(a) for a in args],check=True,env=offline_env(),stdin=subprocess.DEVNULL,**kwargs)
def media(args,**kwargs):
    # restrict ffmpeg protocols: no http, https, tcp, udp, rtsp or remote assets.
    return run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-protocol_whitelist","file,pipe,crypto,data,concat",*args],**kwargs)
def probe(path):
    # Local file input only, and no network protocols.
    return json.loads(run(["ffprobe","-v","error","-protocol_whitelist","file,pipe,crypto,data,concat","-show_streams","-show_format","-of","json",path],capture_output=True).stdout)
def duration(path):
    d=probe(path)
    return float(d["format"]["duration"])
def sha(path):
    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def make_manual(title,style,fmt,script,visual="text"):
    # An explicit manual script, not fabricated reporting. Each non-empty line is a scene.
    lines=[x.strip() for x in script.splitlines() if x.strip()]
    if not lines:raise ValueError("Provide your script, one line per scene, or use a downloaded local text model")
    return validate({"title":title,"style":style,"format":fmt,"notes":"User-supplied script; facts have not been independently checked.","scenes":[{"title":title if i==0 else " ".join(x.split()[:8])[:120],"narration":x,"visual":visual,"prompt":f"{title}. {x}", "seconds":min(120,max(3,len(x.split())/2.5))} for i,x in enumerate(lines)]})
