# GPU setup guide (carried forward from V5.1)

This edition adds a setup orchestrator and a real inference verification runner to V5.
The models are **not bundled**. A one-time internet connection downloads the public
weights and installs dependencies; video generation uses the local models. No hosted
generation APIs, API keys, cloud fallbacks, or automatic YouTube uploading are used.

## Target machine

Full setup targets **x86-64 Ubuntu/Linux, including WSL2 on Windows**, with an NVIDIA
CUDA GPU. Native Windows is not the supported target of this installer. The code
uses independently isolated environments because the upstream engines have incompatible
Python/PyTorch dependencies. It is an integration candidate, not a certified installation
on every GPU/driver. The older SadTalker and MuseTalk wheels may not support newer GPU
architectures; a future compatibility patch may be needed.

| Profile | Engines | Conservative disk setup budget | Host RAM | GPU VRAM |
|---|---|---:|---:|---:|
| core | Kokoro, Whisper, Qwen | 15 GiB | 8 GiB | CPU |
| portrait | core, FLUX, SadTalker, MuseTalk | 95 GiB | 32 GiB | ~16 GiB minimum setup threshold |
| full | portrait, Wan TI2V-5B | 150 GiB | 32 GiB minimum, 64 GiB preferred | 24 GB class |

These are setup estimates, not benchmarked memory requirements. FLUX unquantized
weights plus CPU offloading can need substantial additional RAM and VRAM. The official
Wan instructions use a 24 GB GPU and offloading. The full profile can still run out of
memory, particularly on a WSL instance configured with too little RAM or swap.

## Windows

1. Install a suitable NVIDIA Windows driver with WSL2 CUDA support, and WSL2 Ubuntu.
   From an elevated PowerShell, if not installed already: `wsl --install -d Ubuntu`.
   Finish Ubuntu's setup and restart if Windows asks.
2. Open Ubuntu. Install system requirements using the Ubuntu package manager:
   `sudo apt update && sudo apt install -y python3 git ffmpeg espeak-ng build-essential cmake wget unzip`
3. Install the x86-64 Linux edition of Miniforge from its official project
   https://github.com/conda-forge/miniforge/releases. Activate its base environment
   so `conda` is on PATH. Use the official NVIDIA CUDA toolkit instructions for
   WSL2/Linux to install **CUDA 12.4 developer toolkit** (not an additional Linux GPU
   driver inside WSL). This provides `nvcc` needed for the FlashAttention build.
   https://docs.nvidia.com/cuda/wsl-user-guide/
4. Extract this ZIP inside the Linux filesystem (for example, under your Ubuntu home
   directory), rather than a slow NTFS mount. Ensure the disk/VHD has enough space.
5. In the extracted directory, run:

```bash
bash setup-all.sh --profile full
bash setup-all.sh --list-sources
```

The first command only checks hardware and prerequisites. Review model cards,
licenses, upstream code, and the third-party checkpoint links. Installation runs
upstream code, including legacy PyTorch checkpoints; use trusted sources only.
Commercial use remains disallowed by default in the generated configuration until
you verify relevant model/asset rights.

## Download everything once

```bash
bash setup-all.sh --profile full --install --accept-downloads
```

Add `--network-check` if connectivity is uncertain. Setup creates Conda environments
in `models/envs/`, checks out the upstream repositories, downloads and records
Hugging Face model revisions, and creates `config.v5.generated.json`. Then it runs real local inference verification
automatically (use `--skip-verification` only to defer the expensive tests).
Git revisions and successful stages are recorded in `models/setup-state.json`.
On a failure, it stops and displays the exact failing command. After fixing the
problem, rerun the same command. Keep the ZIP, model folders and setup-state file.
Do not remove or modify individual completed checkpoint folders; the completed-stage
ledger assumes they remain intact. Interrupted downloads can resume via the HF cache.
A failure caused by missing dependencies, a gated model, a changed upstream release,
a driver mismatch, or a revoked checkpoint will need fixing; no alternate hosted
service is contacted.

If your machine is smaller, start with `--profile core` or `--profile portrait`
instead. Core cannot generate photorealistic imagery. Use your own visual files.
Portrait cannot synthesize moving B-roll. Upgrade with the full profile when ready.

## Verify actual inference and generate

```bash
bash verify-v5.sh  # rerun for troubleshooting or after --skip-verification
bash start-local-studio.sh
```

Verification actually synthesizes a male voice, transcribes word timestamps, runs
Qwen, creates a synthetic portrait, animates the portrait, applies MuseTalk lip-sync,
and (full only) generates a short Wan video. See `verification/<timestamp>/report.json`
and generated media. It reports failed and blocked engines individually. A successful
doctor preflight does **not** prove model inference. Even passing smoke tests doesn't
certify photorealism, factual accuracy or production quality; inspect the media.

The launcher starts the local dashboard; open the URL it prints. Keep the internet
off during generation if you require network isolation. Offline library settings are
enforced by the launcher, but third-party code is not an OS network sandbox.

## Implementation status

For the separate GPU profile, the setup orchestration, path wiring, fail-closed preflight, and regression tests
were tested in the development workspace. Real neural inference and third-party
installation were not possible there: there was no NVIDIA GPU, insufficient space
and RAM, and requests to GitHub and Hugging Face timed out (PyPI responded). Full installation is therefore
not yet verified end-to-end. See docs/v6/evidence/workspace-doctor.json and the V6 audit for current status.
