"""Configuration and local readiness. No automatic model downloads during generation."""
from __future__ import annotations
import importlib.util,shutil,subprocess,sys,platform,os,json
from pathlib import Path
from studio.core import read_json
DEFAULT={"device":"cpu","image_backend":"flux","sd15":{"path":"","lora":"","scheduler":"lcm","steps":6,"long_edge":512,"guidance":1.0},"flux":{"path":"","offload":True,"steps":4,"long_edge":1024},"kokoro":{"voice":"am_michael","lang":"a","speed":1},"asr":{"path":"","device":"cpu","compute_type":"int8","language":"en"},"sadtalker":{"repo":"","python":"","checkpoints":"","size":512,"still":True},"musetalk":{"repo":"","python":"","unet":"","unet_config":"","whisper":"","vae_type":"sd-vae","extra_args":[]},"wan":{"repo":"","python":"","weights":"","size_portrait":"704*1280","size_landscape":"1280*704","max_seconds":5,"fps":24},"presenter_backend":"sadtalker","quality":{"min_motion":.12,"max_freeze_fraction":.80,"min_asr_coverage":.88,"max_shot_seconds":12},"rights":{"commercial":False,"approved":[]}}
def merge(a,b):
    out=dict(a)
    for k,v in b.items():out[k]=merge(a[k],v) if isinstance(v,dict) and isinstance(a.get(k),dict) else v
    return out
def load(path=None):
    cfg=merge(DEFAULT,read_json(path) if path else {})
    base=Path(path).resolve().parent if path else Path.cwd()
    for name,keys in {"flux":["path"],"sd15":["path","lora"],"kokoro":["path"],"asr":["path"],"sadtalker":["repo","python","checkpoints"],"musetalk":["repo","python","unet","unet_config","whisper"],"wan":["repo","python","weights"]}.items():
        for k in keys:
            if cfg[name].get(k):cfg[name][k]=str((base/Path(cfg[name][k]).expanduser()).resolve())
    if cfg.get("hf_home"):
        cfg["hf_home"]=str((base/Path(cfg["hf_home"]).expanduser()).resolve())
        os.environ["HF_HOME"]=cfg["hf_home"]
    if cfg.get("gguf"):cfg["gguf"]=str((base/Path(cfg["gguf"]).expanduser()).resolve())
    if cfg["image_backend"] not in ("flux","sd15"):raise ValueError("image_backend must be flux or sd15")
    if cfg["sd15"].get("scheduler","lcm") not in ("lcm","dpm"):raise ValueError("SD scheduler must be lcm or dpm")
    if cfg["sd15"].get("scheduler")=="dpm":
        if not 8<=int(cfg["sd15"]["steps"])<=50 or not 2<=float(cfg["sd15"]["guidance"])<=15:raise ValueError("SD DPM quality requires 8–50 steps and guidance 2–15")
    if cfg["device"] not in ("cpu","cuda"):raise ValueError("device must be cpu or cuda")
    if cfg["presenter_backend"] not in ("sadtalker","musetalk","sadtalker+musetalk"):raise ValueError("Unknown presenter backend")
    return cfg
def file_ok(path):return bool(path and Path(path).is_file())
def nonempty(path,min_bytes=1):
    try:return bool(path and Path(path).is_file() and Path(path).stat().st_size>=min_bytes)
    except OSError:return False
def dir_ok(path):return bool(path and Path(path).is_dir())
def package(name):
    try:return importlib.util.find_spec(name) is not None
    except (ImportError,ModuleNotFoundError):return False
def gpu_info():
    if not shutil.which("nvidia-smi"):return []
    try:
        x=subprocess.run(["nvidia-smi","--query-gpu=name,memory.total","--format=csv,noheader,nounits"],check=True,capture_output=True,text=True,timeout=8)
        return [{"name":l.rsplit(",",1)[0].strip(),"vram_mib":int(l.rsplit(",",1)[1].strip())} for l in x.stdout.splitlines() if "," in l]
    except (OSError,ValueError,subprocess.SubprocessError):return []
def kokoro_model_dir(cfg):
    if cfg["kokoro"].get("path"):return Path(cfg["kokoro"]["path"])
    cache=Path(cfg.get("hf_home") or os.environ.get("HF_HOME") or Path.home()/".cache"/"huggingface")/"hub"/"models--hexgrad--Kokoro-82M"
    try:
        revision=(cache/"refs"/"main").read_text().strip()
        if len(revision)==40 and all(c in "0123456789abcdef" for c in revision.lower()):return cache/"snapshots"/revision
    except OSError:pass
    return None

def readiness(cfg):
    f=cfg["flux"];a=cfg["asr"];s=cfg["sadtalker"];m=cfg["musetalk"];w=cfg["wan"]
    gpus=gpu_info();has_gpu=bool(gpus)
    sd=Path(cfg["sd15"].get("path") or "_missing")
    kokoro_dir=kokoro_model_dir(cfg) or Path("_missing")
    kokoro_ok=(nonempty(kokoro_dir/"kokoro-v1_0.pth",100_000_000) and nonempty(kokoro_dir/"config.json") and nonempty(kokoro_dir/"voices"/(cfg["kokoro"]["voice"]+".pt"),1000))
    sd_files=["model_index.json","unet/config.json","unet/diffusion_pytorch_model.fp16.safetensors","vae/config.json","vae/diffusion_pytorch_model.fp16.safetensors","text_encoder/config.json","text_encoder/model.fp16.safetensors","scheduler/scheduler_config.json","tokenizer/vocab.json","tokenizer/merges.txt","tokenizer/tokenizer_config.json","tokenizer/special_tokens_map.json","safety_checker/config.json","safety_checker/model.fp16.safetensors","feature_extractor/preprocessor_config.json"]
    def row(ok,requirements):return {"ready":bool(ok),"requirements":requirements}
    # These are preflight checks, not a substitute for inference.
    return {"host":{"python":sys.version.split()[0],"platform":platform.platform(),"gpus":gpus,"ffmpeg":shutil.which("ffmpeg"),"ffprobe":shutil.which("ffprobe")},
      "sd15":row(package("torch") and package("diffusers") and package("peft") and all(nonempty(sd/x,1000000 if x.endswith(".safetensors") else 1) for x in sd_files) and (cfg["sd15"].get("scheduler")=="dpm" or nonempty(cfg["sd15"].get("lora"),1_000_000)) and (cfg["device"]!="cuda" or has_gpu),["torch, diffusers and PEFT","complete local SD 1.5 Diffusers fp16 checkpoints","local LCM LoRA if fast scheduler selected","configured device"]),
      "flux":row(package("torch") and package("diffusers") and file_ok(Path(f["path"] or "_missing")/"model_index.json") and (cfg["device"]!="cuda" or has_gpu),["torch","diffusers","local FLUX model_index.json","configured device"]),
      "kokoro":row(package("kokoro") and package("torch") and kokoro_ok,["kokoro and torch","locally cached model and voice; cache must be validated by actual offline synthesis"]),
      "asr":row(package("faster_whisper") and nonempty(Path(a["path"] or "_missing")/"model.bin",10_000_000) and nonempty(Path(a["path"] or "_missing")/"config.json") and nonempty(Path(a["path"] or "_missing")/"tokenizer.json"),["faster-whisper","local CTranslate2 model.bin"]),
      "sadtalker":row(file_ok(Path(s["repo"] or "_missing")/"inference.py") and file_ok(s["python"]) and nonempty(Path(s["checkpoints"] or "_missing")/f'SadTalker_V0.0.2_{s["size"]}.safetensors',1_000_000) and all(nonempty(Path(s["checkpoints"] or "_missing")/name,100_000) for name in ["mapping_00109-model.pth.tar","mapping_00229-model.pth.tar"]) and all(nonempty(Path(s["repo"] or "_missing")/"gfpgan"/"weights"/name,1_000_000) for name in ["alignment_WFLW_4HG.pth","detection_Resnet50_Final.pth"]),["local checkout","dedicated Python environment","selected SadTalker checkpoint and mapping weights","face alignment and detection weights"]),
      "musetalk":row(file_ok(Path(m["repo"] or "_missing")/"scripts"/"inference.py") and file_ok(m["python"]) and nonempty(m["unet"],1_000_000) and file_ok(m["unet_config"]) and nonempty(Path(m["whisper"] or "_missing")/"pytorch_model.bin",1_000_000) and nonempty(Path(m["whisper"] or "_missing")/"config.json") and all(nonempty(Path(m["repo"] or "_missing")/"models"/name,1_000_000) for name in ["sd-vae/diffusion_pytorch_model.bin","dwpose/dw-ll_ucoco_384.pth","face-parse-bisent/79999_iter.pth","face-parse-bisent/resnet18-5c106cde.pth"]),["local checkout","dedicated Python","v1.5 UNet weights/config","local Whisper directory and all dependency checkpoints"]),
      "wan":row(file_ok(Path(w["repo"] or "_missing")/"generate.py") and file_ok(w["python"]) and dir_ok(w["weights"]) and any(Path(w["weights"] or "_missing").glob("*.safetensors")) and has_gpu,["local Wan2.2 checkout","dedicated Python","TI2V-5B checkpoint folder","CUDA GPU"]),
      "gguf":row(package("llama_cpp") and nonempty(cfg.get("gguf"),1_000_000),["llama-cpp-python","local GGUF text model"])}
def require_rights(cfg,model):
    if cfg["rights"]["commercial"] and model not in cfg["rights"]["approved"]:raise RuntimeError(f"Commercial rights not confirmed for {model}; verify exact weights/code/dependencies and list it under rights.approved.")
def require_ready(cfg,model):
    report=readiness(cfg)[model]
    if not report["ready"]:raise RuntimeError(f"Local {model} not ready: "+", ".join(report["requirements"])+". No hosted or CGI fallback is used.")
    require_rights(cfg,model)
