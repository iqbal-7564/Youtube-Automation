#!/usr/bin/env python3
"""Visionary Minds local model bootstrap. Internet is used only by explicit setup."""
from __future__ import annotations
import argparse, ctypes, json, os, platform, re, shutil, subprocess, sys, time
import urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"
STATE = MODELS / "setup-state.json"
CONFIG = ROOT / "config.v5.generated.json"
CACHE = MODELS / "hf-cache"
REPOS = {
    "sadtalker": "https://github.com/OpenTalker/SadTalker.git",
    "musetalk": "https://github.com/TMElyralab/MuseTalk.git",
    "wan": "https://github.com/Wan-Video/Wan2.2.git",
}
CARDS = [
    "https://huggingface.co/black-forest-labs/FLUX.1-schnell",
    "https://huggingface.co/hexgrad/Kokoro-82M",
    "https://huggingface.co/Systran/faster-whisper-small",
    "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF",
    "https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B",
    "https://huggingface.co/TMElyralab/MuseTalk",
    "https://huggingface.co/stabilityai/sd-vae-ft-mse",
    "https://huggingface.co/openai/whisper-tiny",
    "https://huggingface.co/yzd-v/DWPose",
    "https://huggingface.co/ByteDance/LatentSync",
    *REPOS.values(),
]
PROFILE = {
    "core": {"disk_gib": 15, "ram_gib": 8, "vram_mib": 0},
    "portrait": {"disk_gib": 95, "ram_gib": 32, "vram_mib": 16000},
    "full": {"disk_gib": 150, "ram_gib": 32, "vram_mib": 23000},
}

def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)

def ram_gib():
    try:
        if os.name == "nt":
            class Memory(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (k, ctypes.c_ulonglong) for k in ("total", "available", "page", "page_available", "virtual", "virtual_available", "extended")]
            m = Memory(); m.length = ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return m.total / 2**30
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2**30
    except (AttributeError, OSError, ValueError):
        return 0

def gpus():
    try:
        result = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.total",
            "--format=csv,noheader,nounits"], text=True, timeout=10, stderr=subprocess.DEVNULL)
        return [{"name": line.rsplit(",", 1)[0].strip(), "vram_mib": int(line.rsplit(",", 1)[1])}
                for line in result.splitlines() if "," in line]
    except (OSError, subprocess.SubprocessError, ValueError):
        return []

def online_checks(profile):
    urls = ["https://pypi.org/simple/", "https://huggingface.co", "https://conda.anaconda.org/conda-forge/noarch/repodata.json",
            "https://download.pytorch.org/whl/"]
    if profile != "core":
        urls += ["https://github.com", "https://drive.google.com"]
    result = {}
    for url in urls:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=8) as r:
                result[url] = f"HTTP {r.status}"
        except Exception as e:
            result[url] = f"unavailable: {type(e).__name__}: {e}"
    return result

def preflight(profile, network=False):
    limit = PROFILE[profile]; ram = ram_gib(); disk = shutil.disk_usage(ROOT).free / 2**30
    gpu = gpus()
    # On resume the existing model files consume space. Include their bytes in the
    # original capacity check, but maintain a separate free-space reserve.
    installed = sum(p.stat().st_size for p in MODELS.rglob("*") if p.is_file() and not p.is_symlink()) / 2**30 if MODELS.exists() else 0
    commands = {k: shutil.which(k) for k in ["conda", "git", "ffmpeg", "ffprobe", "espeak-ng", "gcc", "g++", "cmake", "nvcc", "wget", "unzip"]}
    blockers = []
    if platform.system() != "Linux" or platform.machine() not in ("x86_64", "AMD64"):
        blockers.append("Use x86-64 Linux or Ubuntu in WSL2; this installer targets that platform.")
    if disk < 5 or disk + installed < limit["disk_gib"]:
        blockers.append(f"Need {limit['disk_gib']} GiB project capacity and at least 5 GiB free (conservative setup budget).")
    if ram < limit["ram_gib"]: blockers.append(f"Need at least {limit['ram_gib']} GiB system RAM for this setup profile.")
    if max([g["vram_mib"] for g in gpu] or [0]) < limit["vram_mib"]:
        blockers.append(f"Need NVIDIA GPU with at least {limit['vram_mib']} MiB reported VRAM.")
    required = ["conda", "git", "ffmpeg", "ffprobe", "espeak-ng", "gcc", "g++", "cmake"]
    if profile != "core": required += ["wget", "unzip"]
    if profile == "full": required += ["nvcc"]
    blockers += [f"Missing prerequisite: {name}" for name in required if not commands[name]]
    connectivity = online_checks(profile) if network else {}
    blockers += [f"Setup network unavailable: {u}" for u, status in connectivity.items() if status.startswith("unavailable")]
    return {"profile":profile, "platform":platform.platform(), "python":sys.version.split()[0],
            "ram_gib":round(ram, 1), "free_disk_gib":round(disk,1),"existing_models_gib":round(installed,1),
            "gpus":gpu, "commands":commands, "connectivity":connectivity,
            "requirements":limit, "blockers": blockers, "ready_to_install":not blockers}

def env_python(name): return MODELS / "envs" / name / "bin" / "python"
def env_bin(name, executable): return MODELS / "envs" / name / "bin" / executable

def generated_config(profile):
    cfg = json.loads((ROOT / "config.v5.example.json").read_text())
    cfg["hf_home"] = "models/hf-cache"
    cfg["kokoro"]["path"] = "models/kokoro"
    cfg["kokoro"]["phonemizer"] = "espeak"
    cfg["device"] = "cpu" if profile == "core" else "cuda"
    cfg["gguf"] = "models/qwen/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    for name in ("sadtalker","musetalk","wan"):
        cfg[name]["python"] = f"models/envs/{name}/bin/python"
    cfg["presenter_backend"] = "sadtalker+musetalk" if profile != "core" else "sadtalker"
    if profile == "core":
        cfg["flux"]["path"] = ""
        for name in ("sadtalker", "musetalk", "wan"):
            cfg[name]["repo"] = ""; cfg[name]["python"] = ""
    elif profile == "portrait":
        cfg["wan"]["repo"] = ""; cfg["wan"]["python"] = ""; cfg["wan"]["weights"] = ""
    return cfg

class Setup:
    def __init__(self, profile):
        self.profile = profile
        self.state = json.loads(STATE.read_text()) if STATE.exists() else {"completed":[], "git":{}, "downloads":{}}
        self.state["profile"] = profile
        self.state["configured"] = False
        self.state["verified_inference"] = False
        self.env = dict(os.environ)
        for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN", "HF_ENDPOINT"):
            self.env.pop(k, None)
        self.env.update(HF_HOME=str(CACHE), HF_HUB_DISABLE_IMPLICIT_TOKEN="1", HF_HUB_DISABLE_TELEMETRY="1",
                        HF_HUB_DISABLE_XET="1", PIP_DISABLE_PIP_VERSION_CHECK="1", CONDA_SUBDIR="linux-64")
    def save(self): atomic_json(STATE, self.state)
    def run(self, args, cwd=ROOT, extra_env=None, capture=False):
        args = list(map(str,args)); print("+", subprocess.list2cmdline(args), flush=True)
        return subprocess.run(args, cwd=cwd, env={**self.env, **(extra_env or {})},
            check=True, text=True, stdout=subprocess.PIPE if capture else None)
    def step(self, key, action):
        if key in self.state["completed"]:
            print(f"Already completed: {key}", flush=True); return
        print(f"\n=== {key} ===", flush=True)
        self.state["active"] = key; self.save()
        action()
        self.state["completed"].append(key); self.state["active"] = None; self.save()
    def create_env(self, name, version):
        python = env_python(name)
        if not python.exists():
            self.run(["conda","create","-y","--override-channels","-c","conda-forge","--prefix",python.parent.parent,f"python={version}","pip"])
        self.run([python,"-c",f"import sys; assert sys.version_info[:2] == {tuple(map(int,version.split('.')))}"])
    def pip(self, name, *args, cwd=ROOT):
        self.run([env_python(name),"-m","pip","install",*args],cwd=cwd)
    def clone(self, name, folder):
        repo = MODELS / folder
        expected = self.state["git"].get(name)
        if not (repo / ".git").is_dir():
            if repo.exists() and any(repo.iterdir()): raise RuntimeError(f"Non-Git contents in {repo}; move them aside without deleting them.")
            self.run(["git","clone","--depth","1",REPOS[name],repo])
        actual = self.run(["git","-C",repo,"rev-parse","HEAD"],capture=True).stdout.strip()
        origin = self.run(["git","-C",repo,"remote","get-url","origin"],capture=True).stdout.strip()
        if origin != REPOS[name]: raise RuntimeError(f"Unexpected origin at {repo}: {origin}")
        if expected and expected != actual: raise RuntimeError(f"Pinned {name} commit changed; restore {expected} before resuming.")
        self.state["git"][name] = actual; self.save()
        return repo
    def hf(self, key, repo, dest=None, patterns=None):
        # Separate download client using the main environment; never changes the
        # Hugging Face package version in the older presenter environments.
        receipt = self.state["downloads"].get(key, {})
        request = {"repo":repo,"dest":str(dest) if dest else None,"patterns":patterns,"revision":receipt.get("revision")}
        helper = ROOT / "setup_download.py"
        result = MODELS / (".download-" + key + ".json")
        self.run([env_python("main"), helper, json.dumps(request), result])
        self.state["downloads"][key] = json.loads(result.read_text()); self.save()
        result.unlink()
    def main_env(self):
        self.create_env("main","3.11")
        # Core can run with CPU, but an existing CUDA environment also works for CPU speech.
        self.pip("main","torch==2.5.1","torchvision==0.20.1","torchaudio==2.5.1","--index-url",
                 "https://download.pytorch.org/whl/" + ("cpu" if self.profile=="core" else "cu124"))
        self.pip("main","-r",ROOT/"requirements.txt","-r",ROOT/"requirements-v5-neural.txt","huggingface-hub<1","gdown>=5,<6","llama-cpp-python>=0.3,<0.4")
        self.run([env_python("main"),"-c","import torch, PIL, numpy, kokoro, faster_whisper, llama_cpp, diffusers; print(torch.__version__)"])
        if self.profile != "core":
            self.run([env_python("main"),"-c","import torch; assert torch.cuda.is_available(), 'CUDA unavailable in main env'"])
    def ensure_cuda(self):
        result=subprocess.run([str(env_python("main")),"-c","import torch; assert torch.cuda.is_available()"],env=self.env)
        if result.returncode:
            self.pip("main","--force-reinstall","torch==2.5.1","torchvision==0.20.1","torchaudio==2.5.1","--index-url","https://download.pytorch.org/whl/cu124")
        self.run([env_python("main"),"-c","import torch; assert torch.cuda.is_available()"])
    def main_models(self):
        self.step("model:kokoro-local",lambda:self.hf("kokoro-local","hexgrad/Kokoro-82M",MODELS/"kokoro",["config.json","kokoro-v1_0.pth","voices/*.pt","README.md","LICENSE*"]))
        self.step("model:whisper",lambda:self.hf("asr","Systran/faster-whisper-small",MODELS/"whisper-small-ct2"))
        self.step("model:qwen",lambda:self.hf("gguf","Qwen/Qwen2.5-1.5B-Instruct-GGUF",MODELS/"qwen",["*q4_k_m.gguf","README.md","LICENSE*"]))
        for path in (MODELS/"whisper-small-ct2/model.bin", MODELS/"qwen/qwen2.5-1.5b-instruct-q4_k_m.gguf"):
            if not path.is_file(): raise RuntimeError(f"Expected checkpoint not downloaded: {path}")
    def flux(self):
        self.hf("flux","black-forest-labs/FLUX.1-schnell",MODELS/"flux-schnell",
                ["model_index.json","scheduler/*","tokenizer/*","tokenizer_2/*","text_encoder/*","text_encoder_2/*","transformer/*","vae/*","README.md","LICENSE*"])
        if not (MODELS/"flux-schnell/model_index.json").is_file(): raise RuntimeError("Missing Diffusers FLUX model_index.json")
    def sad(self):
        repo = self.clone("sadtalker","SadTalker"); self.create_env("sadtalker","3.8")
        self.pip("sadtalker","torch==1.12.1+cu113","torchvision==0.13.1+cu113","torchaudio==0.12.1",
                 "--extra-index-url","https://download.pytorch.org/whl/cu113")
        self.pip("sadtalker","-r",repo/"requirements.txt",cwd=repo)
        self.run(["bash",repo/"scripts/download_models.sh"],cwd=repo)
        for name in ("SadTalker_V0.0.2_512.safetensors","mapping_00109-model.pth.tar","mapping_00229-model.pth.tar"):
            if not (repo/"checkpoints"/name).is_file(): raise RuntimeError(f"Missing SadTalker checkpoint {name}")
        self.run([env_python("sadtalker"),repo/"inference.py","--help"],cwd=repo)
    def muse(self):
        repo = self.clone("musetalk","MuseTalk"); self.create_env("musetalk","3.10")
        self.pip("musetalk","torch==2.0.1","torchvision==0.15.2","torchaudio==2.0.2",
            "--index-url","https://download.pytorch.org/whl/cu118")
        self.pip("musetalk","-r",repo/"requirements.txt","huggingface-hub<1","numpy<2",cwd=repo)
        self.pip("musetalk","openmim")
        self.run([env_bin("musetalk","mim"),"install","mmengine","mmcv==2.0.1","mmdet==3.1.0","mmpose==1.1.0"],cwd=repo)
        m = repo/"models"
        items = [
            ("muse","TMElyralab/MuseTalk",m,["musetalk/musetalk.json","musetalk/pytorch_model.bin","musetalkV15/musetalk.json","musetalkV15/unet.pth"]),
            ("muse-vae","stabilityai/sd-vae-ft-mse",m/"sd-vae",["config.json","diffusion_pytorch_model.bin"]),
            ("muse-whisper","openai/whisper-tiny",m/"whisper",["config.json","pytorch_model.bin","preprocessor_config.json"]),
            ("muse-pose","yzd-v/DWPose",m/"dwpose",["dw-ll_ucoco_384.pth"]),
            ("muse-sync","ByteDance/LatentSync",m/"syncnet",["latentsync_syncnet.pt"]),
        ]
        for key,r,d,p in items: self.step("model:"+key,lambda:self.hf(key,r,d,p))
        parse=m/"face-parse-bisent"; parse.mkdir(parents=True,exist_ok=True)
        if not (parse/"79999_iter.pth").is_file():
            target=parse/"79999_iter.pth.part"
            self.run([env_python("main"),"-m","gdown","154JgKpzCPW82qINcVieuPH3fZ2e0P812","-O",target])
            if target.stat().st_size < 100000: raise RuntimeError("Face parsing weight incomplete")
            target.replace(parse/"79999_iter.pth")
        if not (parse/"resnet18-5c106cde.pth").is_file():
            target=parse/"resnet18-5c106cde.pth.part"
            self.run(["wget","-O",target,"https://download.pytorch.org/models/resnet18-5c106cde.pth"])
            if target.stat().st_size < 100000: raise RuntimeError("ResNet weight incomplete")
            target.replace(parse/"resnet18-5c106cde.pth")
        for _,_,dest,patterns in items:
            for f in patterns:
                if not (dest/f).is_file(): raise RuntimeError(f"Missing MuseTalk dependency {dest/f}")
        self.run([env_python("musetalk"),"-m","scripts.inference","--help"],cwd=repo)
    def wan(self):
        repo=self.clone("wan","Wan2.2"); self.create_env("wan","3.11")
        self.pip("wan","torch==2.5.1","torchvision==0.20.1","torchaudio==2.5.1","--index-url","https://download.pytorch.org/whl/cu124")
        req=(repo/"requirements.txt").read_text().splitlines()
        filtered=MODELS/"wan-install-requirements.txt"
        filtered.write_text("\n".join(line for line in req if not re.match(r"\s*flash[-_]attn\b",line))+"\n",encoding="utf-8")
        self.pip("wan","-r",filtered,"packaging","ninja","wheel",cwd=repo)
        self.run([env_python("wan"),"-m","pip","install","--no-build-isolation","flash_attn==2.7.4.post1"],cwd=repo,extra_env={"MAX_JOBS":"2"})
        self.hf("wan","Wan-AI/Wan2.2-TI2V-5B",MODELS/"Wan2.2-TI2V-5B")
        self.run([env_python("wan"),repo/"generate.py","--help"],cwd=repo)
    def install(self, verify=True):
        MODELS.mkdir(parents=True,exist_ok=True)
        self.save()
        self.step("environment:main",self.main_env)
        # If upgrading from core, replace CPU torch with the CUDA variant.
        if self.profile!="core":
            self.step("environment:main-cuda",self.ensure_cuda)
        self.main_models()
        if self.profile != "core":
            self.step("model:flux",self.flux)
            self.step("engine:sadtalker",self.sad)
            self.step("engine:musetalk",self.muse)
        if self.profile == "full": self.step("engine:wan",self.wan)
        if CONFIG.exists():
            backup=CONFIG.with_name(CONFIG.name+".previous-"+str(int(time.time())))
            shutil.copy2(CONFIG,backup); print("Previous config saved:",backup)
        atomic_json(CONFIG, generated_config(self.profile))
        self.run([env_python("main"),"-m","studio.v5","doctor","--config",CONFIG],extra_env={"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1"})
        print("Setup stages completed. A doctor check is not an inference test.")
        self.state["configured"] = True; self.state["verified_inference"] = False; self.save()
        if verify:
            self.run([env_python("main"),ROOT/"verify_v5.py","--profile",self.profile,"--config",CONFIG],
                     extra_env={"HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1","HF_DATASETS_OFFLINE":"1"})
        else:
            print("Inference verification deferred. Run bash verify-v5.sh before production.")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile",choices=PROFILE,default="full")
    p.add_argument("--install",action="store_true",help="Perform actual downloads and installation; report-only by default")
    p.add_argument("--accept-downloads",action="store_true",help="Confirm reviewed model licenses and third party code, and authorize large downloads")
    p.add_argument("--network-check",action="store_true")
    p.add_argument("--skip-verification",action="store_true",help="Install now, run explicit local inference tests later")
    p.add_argument("--report",type=Path,help="Optional path for preflight JSON")
    p.add_argument("--list-sources",action="store_true")
    a=p.parse_args()
    if a.list_sources:
        print("\n".join(CARDS)); return 0
    report=preflight(a.profile,a.network_check)
    print(json.dumps(report,indent=2))
    if a.report: atomic_json(a.report,report)
    if not a.install: return 0 if report["ready_to_install"] else 2
    if not a.accept_downloads:
        print("Review --list-sources; rerun with --accept-downloads to authorize downloads.",file=sys.stderr); return 2
    if report["blockers"]: print("No installs/downloads started; resolve prerequisites above.",file=sys.stderr); return 2
    try:
        Setup(a.profile).install(verify=not a.skip_verification)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
        print(f"Stopped at first failure: {e}. Inspect preceding output; fix it and rerun the same setup command. Completed stages remain recorded.",file=sys.stderr)
        return 1
    return 0

if __name__=="__main__": raise SystemExit(main())
