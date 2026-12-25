"""One-time CPU neural setup: pinned model files, resumable transfers, no generation APIs."""
from __future__ import annotations
import argparse,hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
from setup_v5 import atomic_json,ram_gib
ROOT=Path(__file__).resolve().parent
BASE=ROOT/"models"/"cpu"
ENV=BASE/"env"
PY=ENV/("Scripts/python.exe" if os.name=="nt" else "bin/python")
STATE=BASE/"installation.json"
MODELS={
 "kokoro":("hexgrad/Kokoro-82M","f3ff3571791e39611d31c381e3a41a3af07b4987",["config.json","kokoro-v1_0.pth","voices/am_michael.pt"]),
 "asr":("Systran/faster-whisper-small","536b0662742c02347bc0e980a01041f333bce120",["config.json","tokenizer.json","vocabulary.txt","model.bin"]),
 "gguf":("Qwen/Qwen2.5-1.5B-Instruct-GGUF","91cad51170dc346986eccefdc2dd33a9da36ead9",["qwen2.5-1.5b-instruct-q4_k_m.gguf"]),
 "sd15":("stable-diffusion-v1-5/stable-diffusion-v1-5","451f4fe16113bff5a5d2269ed5ad43b0592e9a14",["model_index.json","feature_extractor/preprocessor_config.json","safety_checker/config.json","safety_checker/model.fp16.safetensors","scheduler/scheduler_config.json","text_encoder/config.json","text_encoder/model.fp16.safetensors","tokenizer/merges.txt","tokenizer/special_tokens_map.json","tokenizer/tokenizer_config.json","tokenizer/vocab.json","unet/config.json","unet/diffusion_pytorch_model.fp16.safetensors","vae/config.json","vae/diffusion_pytorch_model.fp16.safetensors"]),
 "lcm":("latent-consistency/lcm-lora-sdv1-5","cf2fced511dbe7e26c8d1d397e728fbab875db4b",["pytorch_lora_weights.safetensors"])
}
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda:f.read(8<<20),b""):h.update(block)
    return h.hexdigest()
def run(*args,env=None):
    print("+",subprocess.list2cmdline(list(map(str,args))),flush=True)
    subprocess.run(list(map(str,args)),cwd=ROOT,env=env,check=True)
def config(profile):
    common={"device":"cpu","image_backend":"sd15","hf_home":"models/cpu/hf-cache",
       "kokoro":{"path":"models/cpu/kokoro","lang":"a","voice":"am_michael","speed":1,"phonemizer":"espeak"},
       "asr":{"path":"models/cpu/asr","device":"cpu","compute_type":"int8","language":"en"},
       "gguf":"models/cpu/gguf/qwen2.5-1.5b-instruct-q4_k_m.gguf",
       "sd15":{"path":"models/cpu/sd15" if profile=="cpu-visual" else "","lora":"models/cpu/lcm/pytorch_lora_weights.safetensors" if profile=="cpu-visual" else "","long_edge":512,"steps":6,"guidance":1,"threads":min(6,os.cpu_count() or 1)},
       "rights":{"commercial":False,"approved":[]}}
    return common
def preflight(profile):
    ram=ram_gib();disk=shutil.disk_usage(ROOT).free/2**30
    total=sum(p.stat().st_size for p in BASE.rglob("*") if p.is_file() and not p.is_symlink())/2**30 if BASE.exists() else 0
    required=8 if profile=="core" else 13
    missing=[c for c in ["curl","ffmpeg","ffprobe","gcc","g++"] if not shutil.which(c)]
    blockers=[f"Missing tool: {c}" for c in missing]
    if sys.version_info[:2] not in [(3,11),(3,12)]:blockers.append("Use Python 3.11 or 3.12")
    if os.name=="nt":blockers.append("Use Linux or Windows WSL2 for this tested setup path")
    if ram<7.5:blockers.append("Need approximately 8 GiB RAM; 16 GiB recommended for images")
    if disk<3 or disk+total<required:blockers.append(f"Need {required} GiB project capacity and 3 GiB free")
    return {"profile":profile,"ram_gib":round(ram,1),"free_gib":round(disk,1),"existing_gib":round(total,1),"blockers":blockers}
def install(profile,verify):
    BASE.mkdir(parents=True,exist_ok=True)
    state=json.loads(STATE.read_text()) if STATE.exists() else {"files":{},"stages":[]}
    state["profile"]=profile;state["verification"]="not_run";atomic_json(STATE,state)
    def stage(name,fn):
        if name not in state["stages"]:
            fn();state["stages"].append(name);atomic_json(STATE,state)
    if not PY.exists():run(sys.executable,"-m","venv",ENV)
    stage("torch",lambda:run(PY,"-m","pip","install","--no-cache-dir","--index-url","https://download.pytorch.org/whl/cpu","torch==2.5.1"))
    stage("neural-dependencies",lambda:run(PY,"-m","pip","install","--no-cache-dir","-r",ROOT/"requirements-v6-cpu.txt"))
    env=dict(os.environ,CC=shutil.which("gcc"),CXX=shutil.which("g++"),CMAKE_BUILD_PARALLEL_LEVEL="2",CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_BLAS=OFF")
    # The planner is optional for user-written scripts, but an unsuccessful
    # install is never recorded as a completed planner environment.
    stage("gguf-environment",lambda:run(PY,"-m","pip","install","--no-cache-dir","llama-cpp-python==0.3.9",env=env))
    selected=["kokoro","asr","gguf"]+ (["sd15","lcm"] if profile=="cpu-visual" else [])
    manifest=json.loads((ROOT/"models-cpu-manifest.json").read_text())["models"]
    for key in selected:
        repo,rev,names=MODELS[key]
        for name in names:
            path=BASE/key/name;path.parent.mkdir(parents=True,exist_ok=True)
            filekey=f"{key}/{name}"
            entry=manifest[key]
            if entry["repo"]!=repo or entry["revision"]!=rev:raise RuntimeError("Pinned manifest does not match setup catalog")
            expected=entry["files"][name]
            def verify_file(p):
                return p.is_file() and p.stat().st_size==expected["bytes"] and digest(p)==expected["sha256"]
            if path.is_file():
                if not verify_file(path):raise RuntimeError(f"Altered checkpoint {path}; move it aside to repair.")
                state["files"][filekey]={"repo":repo,"revision":rev,**expected};atomic_json(STATE,state)
                continue
            part=path.with_name(path.name+".part")
            if not verify_file(part):
                if part.exists() and part.stat().st_size>=expected["bytes"]:
                    raise RuntimeError(f"Bad completed partial checkpoint {part}; move it aside and rerun.")
                url=f"https://huggingface.co/{repo}/resolve/{rev}/{name}"
                run("curl","-fL","--retry","2","--max-time","1800","-C","-",url,"-o",part)
            if not verify_file(part):raise RuntimeError(f"Checkpoint hash/size mismatch: {part}; move it aside and rerun.")
            part.replace(path);state["files"][filekey]={"repo":repo,"revision":rev,**expected};atomic_json(STATE,state)
    c=ROOT/"config.v6.cpu.generated.json"
    if c.exists():shutil.copy2(c,c.with_name(c.name+".backup-"+str(int(time.time()))))
    atomic_json(c,config(profile))
    if verify:
        run(PY,ROOT/"verify_v5.py","--profile",profile,"--config",c,env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_DATASETS_OFFLINE="1"))
        state["verification"]="passed";atomic_json(STATE,state)
    else:print("Verification deferred; run verify-cpu.sh.")
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--profile",choices=["core","cpu-visual"],default="cpu-visual");p.add_argument("--install",action="store_true");p.add_argument("--accept-downloads",action="store_true");p.add_argument("--skip-verification",action="store_true");p.add_argument("--list-sources",action="store_true")
    a=p.parse_args()
    if a.list_sources:
        for repo,rev,_ in MODELS.values():print(f"https://huggingface.co/{repo}/tree/{rev}")
        return 0
    r=preflight(a.profile);print(json.dumps(r,indent=2))
    if r["blockers"]:return 2
    if not a.install:return 0
    if not a.accept_downloads:print("Review --list-sources before confirming --accept-downloads.");return 2
    try:install(a.profile,not a.skip_verification);return 0
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:print(f"Setup stopped: {e}. Rerun after fixing; completed file transfers are retained.",file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
