"""Typed, fail-closed director. Model output is data, never executable commands."""
from __future__ import annotations
from pathlib import Path
import re, json, math
from studio.core import FORMATS,STYLES,clean,read_json
ROUTES=("presenter","photo","motion","asset_image","asset_video","diagram","chart","text","comparison","timeline")
VISUAL_REALISM=("presenter","photo","motion","asset_image","asset_video")
def enforce_keys(obj,allowed,where):
    if not isinstance(obj,dict):raise ValueError(f"{where} must be an object")
    diff=set(obj)-set(allowed)
    if diff:raise ValueError(f"{where}: unknown fields {sorted(diff)}")
def path_field(value,name,optional=True):
    value=clean(value or "",name,1000,not optional)
    # Reject remote paths, URL-like inputs, and network/UNC paths; operators may use absolute local files.
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://",value) or value.startswith(("//","\\\\")):raise ValueError(f"{name}: local files only")
    return value
def validate(raw):
    enforce_keys(raw,("version","title","style","format","presenter","shots","notes","visual_profile","background_policy"),"project")
    if raw.get("version",5)!=5:raise ValueError("Expected V5 project")
    title=clean(raw.get("title"),"title",150)
    style=raw.get("style","documentary");fmt=raw.get("format","shorts")
    visual_profile=raw.get("visual_profile","cinematic")
    if visual_profile not in ("cinematic","classic"):raise ValueError("Invalid visual profile")
    background_policy=raw.get("background_policy","catalog")
    if background_policy not in ("catalog","local_neural"):raise ValueError("Invalid background policy")
    if visual_profile=="classic" and background_policy=="local_neural":raise ValueError("Local neural context requires cinematic profile")
    if style not in STYLES or fmt not in FORMATS:raise ValueError("Unknown project style or format")
    p=raw.get("presenter") or {};enforce_keys(p,("name","portrait","portrait_prompt","driving_video","approved_sha256","rights"),"presenter")
    presenter={"name":clean(p.get("name","Studio host"),"presenter name",100),"portrait":path_field(p.get("portrait"),"portrait"),"portrait_prompt":clean(p.get("portrait_prompt",""),"portrait prompt",1600,False),"driving_video":path_field(p.get("driving_video"),"driving video"),"approved_sha256":clean(p.get("approved_sha256",""),"approved portrait hash",64,False),"rights":clean(p.get("rights",""),"portrait rights",600,False)}
    if presenter["approved_sha256"] and not re.fullmatch("[0-9a-f]{64}",presenter["approved_sha256"]):raise ValueError("Invalid portrait hash")
    shots=raw.get("shots")
    if not isinstance(shots,list) or not 1<=len(shots)<=100:raise ValueError("Use 1–100 shots")
    result=[];ids=set()
    for i,s in enumerate(shots,1):
        enforce_keys(s,("id","title","narration","route","prompt","asset","reference","rights","camera","seed","labels","values","visual_intent","rationale","background","background_rights","motion_style"),f"shot {i}")
        uid=clean(s.get("id",f"s{i:03d}"),"id",40)
        if not re.fullmatch(r"[A-Za-z0-9_-]+",uid) or uid in ids:raise ValueError("Unique safe shot IDs required")
        ids.add(uid);route=s.get("route")
        if route not in ROUTES:raise ValueError(f"{uid}: unsupported visual route")
        narr=clean(s.get("narration"),"narration",1000)
        prompt=clean(s.get("prompt",""),"prompt",2000,False);asset=path_field(s.get("asset"),"asset");ref=path_field(s.get("reference"),"reference")
        rights=clean(s.get("rights",""),"asset rights",600,False)
        if route in ("photo","motion") and not prompt:raise ValueError(f"{uid}: photorealistic generation requires a descriptive prompt")
        if route in ("asset_image","asset_video") and (not asset or not rights):raise ValueError(f"{uid}: local asset and its permission/provenance are required")
        if ref and not rights:raise ValueError(f"{uid}: reference asset rights required")
        background=path_field(s.get("background"),"graphic background");background_rights=clean(s.get("background_rights",""),"background rights",600,False)
        if background and (not background_rights or route not in ("diagram","chart","comparison","timeline","text")):raise ValueError("Local graphic background requires a graphic route and declared rights")
        if background and Path(background).suffix.lower() not in (".png",".jpg",".jpeg",".webp",".bmp"):raise ValueError("Background must be a raster image")
        motion_style=s.get("motion_style","auto")
        if motion_style not in ("auto","locked","push","pull","pan_left","pan_right"):raise ValueError("Invalid still motion style")
        labels=s.get("labels",[]);values=s.get("values",[])
        if not isinstance(labels,list) or len(labels)>6:raise ValueError("Maximum 6 labels")
        labels=[clean(x,"label",55) for x in labels]
        if not isinstance(values,list) or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1e12 for v in values):raise ValueError("Chart values must be finite and non-negative")
        if route=="diagram" and not 2<=len(labels)<=6:raise ValueError("Diagram needs 2–6 labels")
        if route=="chart" and (not labels or len(values)!=len(labels)):raise ValueError("Chart requires equal labels and values")
        if route=="comparison" and len(labels)!=2:raise ValueError("Comparison needs exactly two labels")
        if route=="timeline" and not 2<=len(labels)<=6:raise ValueError("Timeline needs 2–6 labels")
        if route not in ("diagram","chart","comparison","timeline") and labels:raise ValueError("Labels are reserved for supported graphic routes")
        if route!="chart" and values:raise ValueError("Values are reserved for charts")
        camera=clean(s.get("camera","natural documentary framing"),"camera",240)
        seed=s.get("seed",202600+i)
        if type(seed) is not int or not 0<=seed<=2**31-1:raise ValueError("Seed must be integer 0..2^31-1")
        result.append({"id":uid,"title":clean(s.get("title"),"shot title",120),"narration":narr,"route":route,"prompt":prompt,"asset":asset,"reference":ref,"rights":rights,"camera":camera,"seed":seed,"labels":labels,"values":values,"visual_intent":clean(s.get("visual_intent",""),"visual intent",140,False),"rationale":clean(s.get("rationale",""),"director rationale",600,False),"background":background,"background_rights":background_rights,"motion_style":motion_style})
    if any(s["route"]=="presenter" for s in result) and not (presenter["portrait"] or presenter["portrait_prompt"] or presenter["driving_video"]):
        raise ValueError("Presenter requires a local portrait, permitted motion video, or a prompt for a synthetic portrait")
    if (presenter["portrait"] or presenter["driving_video"]) and not presenter["rights"]:raise ValueError("Presenter asset permission is mandatory")
    return {"version":5,"title":title,"style":style,"format":fmt,"visual_profile":visual_profile,"background_policy":background_policy,"presenter":presenter,"shots":result,"notes":clean(raw.get("notes",""),"notes",6000,False)}

def from_script(title,style,fmt,text,mode="hybrid",portrait="",rights=""):
    if mode not in ("hybrid","presenter","cinematic","illustrated","adaptive"):raise ValueError("Unknown director mode")
    lines=[x.strip() for x in text.splitlines() if x.strip()]
    if not lines:raise ValueError("Provide a script with one spoken shot per line")
    shots=[];portrait_prompt="Photorealistic fictional adult male science documentary presenter, 35–45 years, warm approachable expression, mid-chest portrait, natural skin texture, soft window key light, muted studio background, realistic eyes, professional camera, no lettering."
    for i,line in enumerate(lines):
        if mode=="adaptive":
            from .director import direct
            shot=direct(title,line,style)
            shots.append({"id":f"s{i+1:03d}","narration":line,**shot})
            continue
        if mode=="presenter":route="presenter"
        elif mode=="cinematic":route="motion"
        elif mode=="illustrated":route="photo"
        else:route="presenter" if i==0 or i==len(lines)-1 or i%4==0 else ("motion" if i%3==1 else "photo")
        shots.append({"id":f"s{i+1:03d}","title":(" ".join(line.split()[:7])[:120]),"narration":line,"route":route,"prompt":f"Film a specific visual illustration of the following line: {line}. Natural real-world materials, photography, no labels or captions.","camera":"eye-level interview framing" if route=="presenter" else "natural observational documentary camera; clear subject"})
    return validate({"version":5,"title":title,"style":style,"format":fmt,"presenter":{"portrait":portrait,"portrait_prompt":portrait_prompt,"rights":rights},"shots":shots,"notes":"User-supplied script; verify real-world facts, generated shot content and rights."})
def from_llm(title,style,fmt,brief,cfg,mode="hybrid"):
    """User chooses subject; local LLM suggests compact narration and visuals.
    Deterministic code retains control of routes, asset permissions and IDs.
    """
    from studio.core import local_file
    from studio.models import set_offline
    from .config import require_ready
    require_ready(cfg,"gguf");set_offline()
    model=local_file(Path.cwd(),cfg.get("gguf",""),"local GGUF file")
    from llama_cpp import Llama
    import os
    max_shots=int(cfg.get("planner_shots",4))
    if not 2<=max_shots<=12:raise ValueError("planner_shots must be between 2 and 12")
    title=clean(title,"video title",150);brief=clean(brief,"user brief",6000,False)
    schema={"type":"object","properties":{"shots":{"type":"array","minItems":max_shots,"maxItems":max_shots,"items":{"type":"object","properties":{"narration":{"type":"string"},"visual_prompt":{"type":"string"}},"required":["narration","visual_prompt"],"additionalProperties":False}}},"required":["shots"],"additionalProperties":False}
    prompt=f"User selected topic: {title}. Creative brief: {brief or 'none'}. Write exactly {max_shots} documentary shots in sequence. Each narration is one concise sentence of 6-12 words. Each visual_prompt describes a concrete photographic subject, lighting and camera view in at most 25 words. Avoid invented statistics and citations. Return only a JSON object with shots, each containing narration and visual_prompt."
    if mode=="adaptive":prompt+=" When relevant to the subject, vary the narration among concrete real-world descriptions, an explicitly ordered process using 'first' and 'then', a contrast using 'whereas' or 'versus', and a useful final takeaway. Do not force a visual type that does not suit the topic. Never invent numerical data or dated events."
    llm=Llama(model_path=str(model),n_ctx=int(cfg.get("context",4096)),n_threads=int(cfg.get("planner_threads",min(4,os.cpu_count() or 1))),n_gpu_layers=int(cfg.get("gpu_layers",0)),verbose=False)
    try:
        r=llm.create_chat_completion(messages=[{"role":"system","content":"You write original storyboards for a user-selected subject. Return valid JSON only."},{"role":"user","content":prompt}],response_format={"type":"json_object","schema":schema},temperature=.2,max_tokens=min(1800,max_shots*120))
        raw=json.loads(r["choices"][0]["message"]["content"])
    finally:llm.close()
    enforce_keys(raw,("shots",),"planner")
    shots=raw.get("shots")
    if not isinstance(shots,list) or len(shots)!=max_shots:raise ValueError("Local planner did not provide the requested number of scenes; edit the script or try again")
    narrations=[];visuals=[]
    for i,row in enumerate(shots):
        enforce_keys(row,("narration","visual_prompt"),f"planner shot {i+1}")
        narration=clean(row.get("narration"),"narration",350)
        visual=clean(row.get("visual_prompt"),"visual prompt",600)
        if "\n" in narration:raise ValueError("Planner narration must be one line per scene")
        narrations.append(narration);visuals.append(visual)
    plan=from_script(title,style,fmt,"\n".join(narrations),mode)
    for row,prompt_text in zip(plan["shots"],visuals):
        if mode!="adaptive" or row["route"] in ("photo","motion"):row["prompt"]=prompt_text
    plan["notes"]="Draft generated by local Qwen-compatible GGUF planner using the user-selected topic; review factual accuracy, visuals and rights before render."
    return validate(plan)
