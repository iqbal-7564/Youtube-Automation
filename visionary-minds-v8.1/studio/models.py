"""Optional offline model backends. No account credentials or hosted inference."""
from __future__ import annotations
import json, os, string, sys, wave, tempfile
from pathlib import Path
from .core import *
def set_offline():
    os.environ.update({k:v for k,v in offline_env().items() if k in ("HF_HUB_OFFLINE","TRANSFORMERS_OFFLINE","HF_DATASETS_OFFLINE","HF_HUB_DISABLE_TELEMETRY","DO_NOT_TRACK")})
def plan_with_llm(topic,style,fmt,config,brief="",visual="ai_image",count=6):
    set_offline()
    path=local_file(Path.cwd(),config.get("gguf"),"Local GGUF text model")
    try:from llama_cpp import Llama
    except ImportError:raise RuntimeError("Install llama-cpp-python and configure a downloaded GGUF model")
    llm=Llama(model_path=str(path),n_ctx=int(config.get("context",4096)),n_gpu_layers=int(config.get("gpu_layers",0)),verbose=False)
    schema={"title":topic,"style":style,"format":fmt,"notes":"Draft; verify factual claims.","scenes":[{"title":"Short shot title","narration":"Spoken line", "visual":visual,"prompt":"Specific camera composition, subject and lighting; no text", "seconds":5}]}
    instruction=f"""Draft a storyboard with about {count} shots for a {style} video. Topic: {topic}. Brief or supplied evidence: {brief}.
Output only a JSON object like {json.dumps(schema)}. Set each scene visual to {visual}. Use concrete visual prompts and natural voice-over. For factual work don't invent sources, statistics, news or quotes; flag unverified claims in notes. Never include commands, paths, URLs, or extra fields. No music. """
    r=llm.create_chat_completion(messages=[{"role":"system","content":"You are a storyboard editor. Output valid JSON only."},{"role":"user","content":instruction}],response_format={"type":"json_object"},temperature=.4,max_tokens=2500)
    p=json.loads(r["choices"][0]["message"]["content"])
    p["style"]=style;p["format"]=fmt
    p=validate(p)
    for s in p["scenes"]:
        if s["visual"]!=visual or s["asset"] or s["audio"]:raise ValueError("Model deviated from the requested visual mode; revise the plan")
    return p

def adapter(config,name,output,**values):
    """Only operator-configured argv (never a generated command). Adapter must create output."""
    spec=config.get("adapters",{}).get(name)
    if not isinstance(spec,list) or not spec or not all(isinstance(x,str) for x in spec):raise RuntimeError(f"Configure an installed local {name} adapter in config.json")
    output=Path(output).resolve()
    if output.exists():raise FileExistsError(output)
    values={**{k:str(v) for k,v in values.items()},"output":str(output)}
    args=[]
    for token in spec:
        # Whole-argument substitution only; no format expressions and no shell.
        if token.startswith("{") and token.endswith("}"):
            key=token[1:-1]
            if key not in values:raise ValueError(f"Unknown adapter argument: {key}")
            args.append(values[key])
        else:
            if "{" in token or "}" in token:raise ValueError("Adapter substitutions must occupy an entire argument")
            args.append(token)
    run(args)
    if not output.is_file() or output.stat().st_size==0:raise RuntimeError(f"Local {name} adapter did not produce {output}")
    return output

class Models:
    def __init__(self,config):
        self.cfg=config;self.pipe=None;self.kokoro=None
    def image(self,prompt,out,w,h,seed):
        if self.cfg.get("adapters",{}).get("image"):
            return adapter(self.cfg,"image",out,prompt=prompt,width=w,height=h,seed=seed)
        set_offline()
        path=local_dir(self.cfg.get("image_model","__MISSING_IMAGE_MODEL__"),"Downloaded Diffusers model folder")
        try:import torch;from diffusers import DiffusionPipeline
        except ImportError:raise RuntimeError("Install torch and diffusers for local AI images")
        device=self.cfg.get("device","cpu")
        if self.pipe is None:
            self.pipe=DiffusionPipeline.from_pretrained(str(path),local_files_only=True,torch_dtype=torch.float16 if device=="cuda" else torch.float32,trust_remote_code=False).to(device)
        g=torch.Generator(device=device).manual_seed(seed)
        # Render at a configurable model-friendly size; editor fits the frame.
        base=int(self.cfg.get("image_size",768)); ratio=w/h
        iw=max(256,round(base*min(1,ratio)/64)*64);ih=max(256,round(base*min(1,1/ratio)/64)*64)
        result=self.pipe(prompt,width=iw,height=ih,generator=g,num_inference_steps=int(self.cfg.get("steps",25))).images[0]
        result.save(out);return Path(out)
    def speech(self,text,out):
        if not text.strip():raise ValueError("Narration is empty")
        if self.cfg.get("adapters",{}).get("speech"):
            return adapter(self.cfg,"speech",out,text=text,voice=self.cfg.get("voice","am_michael"))
        if self.cfg.get("speech_backend")=="flite":
            # Explicitly selected local synthetic speech baseline. No model download or service call.
            voice=self.cfg.get("voice","rms")
            if voice not in {"rms","awb","kal","kal16","slt"}:raise ValueError("Invalid FLite voice")
            destination=Path(out).resolve()
            with tempfile.TemporaryDirectory(prefix="local-voice-") as td:
                (Path(td)/"narration.txt").write_text(text,encoding="utf-8")
                media(["-y","-f","lavfi","-i",f"flite=textfile=narration.txt:voice={voice}","-ac","1","-ar","24000","-c:a","pcm_s16le",destination],cwd=td)
            return destination
        set_offline()
        try:from kokoro import KPipeline
        except ImportError:raise RuntimeError("Install Kokoro and cache the model and voice, or configure your local speech adapter")
        import numpy as np
        if self.kokoro is None:self.kokoro=KPipeline(lang_code=self.cfg.get("language","a"),repo_id="hexgrad/Kokoro-82M")
        chunks=[np.asarray(a,dtype=np.float32).reshape(-1) for _,_,a in self.kokoro(text,voice=self.cfg.get("voice","am_michael"),speed=float(self.cfg.get("speed",1)))]
        if not chunks:raise RuntimeError("Local TTS produced no audio")
        x=np.concatenate(chunks)
        if not np.isfinite(x).all() or np.max(np.abs(x))<.001:raise RuntimeError("Invalid TTS waveform")
        with wave.open(str(out),"wb") as f:f.setparams((1,2,24000,0,"NONE",""));f.writeframes((np.clip(x,-1,1)*32767).astype("<i2").tobytes())
        return Path(out)
