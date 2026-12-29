"""Provision pinned public local checkpoints for a GitHub-hosted CPU runner.
No inference endpoints or credentials. Download is a separate explicit setup step.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]
KEYS={"asr":("asr",),"cpu-visual":("asr","kokoro","sd15","lcm")}
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for data in iter(lambda:f.read(4*1024*1024),b""):h.update(data)
    return h.hexdigest()
def valid(p,meta):return p.is_file() and p.stat().st_size==meta["bytes"] and digest(p)==meta["sha256"]
def provision(profile,weights_root,config,offline=False):
    root=Path(weights_root).resolve();root.mkdir(parents=True,exist_ok=True)
    if not offline and profile=="cpu-visual" and hasattr(os,"sysconf"):
        try:ram=os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")/2**30
        except (OSError,ValueError):ram=None
        if ram is not None and ram<7.5:raise RuntimeError("CPU visual profile needs about 8 GiB RAM (16 GiB recommended). Use larger runner or private self-hosted machine.")
    manifest=json.loads((ROOT/"models-cpu-manifest.json").read_text())["models"]
    missing=0
    for key in KEYS[profile]:
        for name,meta in manifest[key]["files"].items():
            p=root/key/name
            if not p.is_file() or p.stat().st_size!=meta["bytes"]:missing+=meta["bytes"]
    if not offline and shutil.disk_usage(root).free<missing+1024**3:raise RuntimeError("Insufficient free disk for missing checkpoints and 1 GiB render reserve; use a larger or self-hosted runner.")
    for key in KEYS[profile]:
        model=manifest[key]
        for name,meta in model["files"].items():
            p=root/key/name;p.parent.mkdir(parents=True,exist_ok=True)
            if valid(p,meta):print("VERIFIED",key,name,flush=True);continue
            if offline:raise RuntimeError(f"Missing or invalid local checkpoint: {p}")
            url="https://huggingface.co/"+model["repo"]+"/resolve/"+model["revision"]+"/"+quote(name,safe="/")
            tmp=p.with_name(p.name+".partial")
            # URLs originate only from the pinned repository manifest, not script input.
            subprocess.run(["curl","--fail","--location","--retry","3","--retry-all-errors","--connect-timeout","30","--max-time","1800","--output",str(tmp),url],check=True)
            if not valid(tmp,meta):tmp.unlink(missing_ok=True);raise RuntimeError(f"SHA-256 or size mismatch: {key}/{name}")
            os.replace(tmp,p);print("VERIFIED",key,name,flush=True)
    cfg={"device":"cpu","image_backend":"sd15","asr":{"path":str(root/"asr"),"device":"cpu","compute_type":"int8","language":"en","threads":min(4,os.cpu_count() or 1)}}
    if profile=="cpu-visual":
        cfg["kokoro"]={"path":str(root/"kokoro"),"lang":"a","voice":"am_michael","speed":1.0,"phonemizer":"espeak"}
        cfg["sd15"]={"path":str(root/"sd15"),"lora":str(root/"lcm/pytorch_lora_weights.safetensors"),"scheduler":"dpm","steps":16,"guidance":7.0,"long_edge":768,"min_edge":512,"threads":min(4,os.cpu_count() or 1)}
    path=Path(config).resolve();path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(cfg,indent=2)+"\n");print("CONFIG",path)
    return cfg
def main():
    p=argparse.ArgumentParser();p.add_argument("--profile",choices=KEYS,required=True);p.add_argument("--weights-root",required=True);p.add_argument("--config",required=True);p.add_argument("--offline",action="store_true",help="Verify already installed files without downloads")
    a=p.parse_args();provision(a.profile,a.weights_root,a.config,a.offline)
if __name__=="__main__":main()
