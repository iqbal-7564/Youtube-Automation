# Visionary Minds V6 — local neural studio

## Choose your profile

**No hosted inference provider, no generation API key.** The setup phase downloads
public model weights from their original distribution repositories. The generation
phase uses local checkpoints and offline-mode library settings.

| Profile | Local capabilities | Setup budget |
|---|---|---|
| CPU core | Qwen script/shot planning, Kokoro neural voice, Whisper timing, authorized imported media | 8 GiB RAM, around 8 GiB project capacity |
| CPU visual | Core plus SD1.5 + LCM neural stills and final narrated MP4 | 8 GiB RAM minimum (16 GiB preferred), around 13 GiB project capacity |
| GPU portrait | Core plus FLUX and SadTalker/MuseTalk adapters | NVIDIA GPU; GPU setup guide below |
| GPU full | Adds Wan TI2V-5B moving shots | 24 GB-class CUDA GPU, ~150 GiB project capacity, 32–64 GiB RAM recommended |

These are conservative installation estimates and not guarantees of performance.
In the development workspace (9.7 GiB RAM, no GPU) the CPU neural models ran
successfully. CPU diffusion is slow, and CPU image output is a still, not an animated
talking head. FLUX, SadTalker, MuseTalk and Wan inference are not certified by that test.

## CPU setup (Linux or Windows WSL2)

Install Python 3.11 or 3.12, pip/venv, a C/C++ compiler, curl and FFmpeg/ffprobe.
For Ubuntu/WSL2, install these using your OS package manager, for example:

    sudo apt update
    sudo apt install -y python3 python3-venv python3-dev build-essential curl ffmpeg

Open a terminal inside the extracted ZIP. Review the pinned model sources and model
terms first:

    python3 setup_cpu.py --list-sources
    python3 setup_cpu.py --profile cpu-visual

Then install and test all selected CPU engines in one sequence:

    python3 setup_cpu.py --profile cpu-visual --install --accept-downloads

It builds a dedicated virtual environment, installs PyTorch CPU, compiles the local
GGUF binding with GCC, fetches exact pinned checkpoints, validates sizes and SHA-256 against the observed pinned manifest, records file hashes,
writes config.v6.cpu.generated.json, and executes inference verification including a
sample narrated MP4. It retains completed stages on failure; fix the reported issue
and rerun. The source ZIP does not bundle multi-gigabyte model weights.

Launch:

    bash start-cpu.sh

The dashboard runs on localhost. Select Photorealistic stills for CPU image generation.
Provide the topic/title yourself; Qwen assists script and visual planning only.
Alternatively supply a script (one shot per line). Review the storyboard, then
render. Job history survives app restart. Assets, captions, and report are saved
with the output. For exact configuration smoke tests again:

    bash verify-cpu.sh

The profile does not silently substitute a still for a motion or talking-head shot.
Selecting a missing model stops that job with setup guidance.

## GPU model setup

See SETUP.md for the existing full-profile installer (Linux/WSL2, CUDA).
It is an operator-run integration path, not a claim that all upstream engines have
passed inference in this development workspace.

    bash setup-all.sh --list-sources
    bash setup-all.sh --profile full
    bash setup-all.sh --profile full --install --accept-downloads
    bash start-local-studio.sh

The source includes experimental SadTalker CPU configuration support, but its
auxiliary models could not be fully obtained in this workspace. Do not present the
CPU visual profile as a working lip-sync model. If you have a consented real presenter
recording, the studio can explicitly import authorized footage as an asset.

## Privacy, rights and quality

No cloud generation fallback is used; no music is automatically added. The local
core supplies no API keys to models. Third-party code is trusted operator-installed
code, so enforce independent network isolation at the OS level for a strict air-gap.
The installer requires initial internet access or authorized offline model transfer.
Check every model and checkpoint license for intended commercial use. The generated
configuration defaults to no commercial-rights approval. Synthetic people must be
reviewed for identity, natural motion, permissions and accuracy. Technical QA cannot
certify photorealism or lip sync. Do not disclose synthetic media as actual filmed reality.
