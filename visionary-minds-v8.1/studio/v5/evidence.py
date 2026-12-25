"""Model readiness distinguishes installed files from actual inference evidence."""
from __future__ import annotations
import json, hashlib, importlib.metadata
from pathlib import Path
from .config import readiness,kokoro_model_dir
KEYS=("gguf","kokoro","asr","flux","sd15","sadtalker","musetalk","wan")
def config_fingerprint(cfg):
    return hashlib.sha256(json.dumps(cfg,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def checkpoint_fingerprint(cfg,key):
    """Cheap change detector, not a cryptographic validation of current file data."""
    roots=[];packages=[]
    if key=="gguf":roots=[cfg.get("gguf")];packages=["llama-cpp-python"]
    elif key=="kokoro":roots=[kokoro_model_dir(cfg)];packages=["torch","kokoro","misaki","espeakng-loader"]
    elif key=="asr":roots=[cfg["asr"]["path"]];packages=["faster-whisper","ctranslate2"]
    elif key=="sd15":roots=[cfg["sd15"]["path"],cfg["sd15"]["lora"]];packages=["torch","diffusers","peft","transformers"]
    elif key=="flux":roots=[cfg["flux"]["path"]];packages=["torch","diffusers","transformers"]
    elif key=="sadtalker":
        c=cfg[key];roots=[c["checkpoints"],c["python"],Path(c["repo"] or "_missing")/"inference.py",Path(c["repo"] or "_missing")/"gfpgan"/"weights"]
    elif key=="musetalk":
        c=cfg[key];roots=[Path(c["repo"] or "_missing")/"models",c["python"],Path(c["repo"] or "_missing")/"scripts"/"inference.py"]
    elif key=="wan":
        c=cfg[key];roots=[c["weights"],c["python"],Path(c["repo"] or "_missing")/"generate.py"]
    records=[]
    for value in roots:
        if not value:continue
        path=Path(value)
        candidates=[path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file() and not any(x in (".cache",".git","__pycache__") for x in p.parts))
        for p in candidates:
            try:
                st=p.stat();records.append([str(p),st.st_size,st.st_mtime_ns])
            except OSError:records.append([str(p),"missing"])
    for package in packages:
        try:records.append([package,importlib.metadata.version(package)])
        except importlib.metadata.PackageNotFoundError:records.append([package,"missing"])
    return hashlib.sha256(json.dumps(records,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def report_status(cfg,root=None):
    root=Path(root or Path.cwd()).resolve()
    raw=readiness(cfg)
    receipt=None
    for path in sorted((root/"verification").glob("*/report.json"),reverse=True):
        try:
            r=json.loads(path.read_text())
            if r.get("config_sha256")==config_fingerprint(cfg) and r.get("actual_local_inference"):
                receipt=r;break
        except (OSError,ValueError):continue
    for name in KEYS:
        row=raw[name];ver=(receipt or {}).get("tests",{}).get(name,{})
        unchanged=bool(ver.get("checkpoint_fingerprint") and ver["checkpoint_fingerprint"]==checkpoint_fingerprint(cfg,name))
        if not row["ready"]:row["state"]="setup_needed"
        elif ver.get("status")=="passed" and unchanged:row["state"]="inference_verified"
        elif ver.get("status") in ("failed","blocked") and unchanged:row["state"]="inference_failed"
        else:row["state"]="preflight_only"
        row["verification"]=ver if unchanged else {}
    raw["verification_scope"]="Matching configuration, package versions, checkpoint file size/modification metadata and preflight. Not cryptographic proof of unchanged files or aesthetic review."
    return raw
