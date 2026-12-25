# One-time configuration checklist

## Recommended installation order

1. Core FFmpeg and Python requirements: see top-level README.
2. Local voice: Kokoro and PyTorch. If desired, download the model into the standard Hugging Face cache in advance, then verify local inference. Kokoro's model card: https://huggingface.co/hexgrad/Kokoro-82M (Apache-2.0).
3. Local ASR: faster-whisper and the CTranslate2 model folder at https://huggingface.co/Systran/faster-whisper-small (MIT model card). Verify model.bin, tokenizer.json and required config files exist. Configure device and compute_type according to hardware.
4. Local FLUX: use official https://huggingface.co/black-forest-labs/FLUX.1-schnell model card (Apache-2.0) and https://huggingface.co/docs/diffusers/api/pipelines/flux. Set model directory, not remote ID. FLUX.1-schnell uses guidance_scale=0; bridge enables CPU offload if configured.
5. SadTalker: https://github.com/OpenTalker/SadTalker and https://github.com/OpenTalker/SadTalker/blob/main/docs/install.md. Install repository in separate compatible Python environment, use the project's checkpoint instructions (including BFM assets). Pin repository commit. Set checkpoint directory and Python executable. Source code is Apache 2.0 with listed third-party exceptions; check weights/dependencies. The bridge uses inference.py, full preprocess, 512 face size and optional still mode; older revisions may have different switches.
6. MuseTalk: https://github.com/TMElyralab/MuseTalk. Separately install compatible runtime and all local dependency checkpoints. Pin version 1.5 and set UNet JSON/weights and local Whisper directory. The script uses JSON as a YAML input, task result_name, and the documented scripts.inference flags. If installed revision changes CLI, update local bridge/extra_args. Official MIT code is not blanket commercial-use clearance for all weights; verify exact checkpoint notices, third-party licenses, and HDTF-related commercial-use permissions before monetization. Use only consented or synthetic presenter assets.
7. Wan2.2 TI2V-5B: https://github.com/Wan-Video/Wan2.2 and https://huggingface.co/Wan-AI/Wan2.2-TI2V-5B. Install in separate environment with local checkpoint directory. It supports text-to-video or image-to-video. Official setup describes a 24 GB VRAM configuration with CPU offload; it may need substantial RAM, disk and time. Config uses 704*1280 portrait, 1280*704 landscape, 24fps, and a five-second per-shot limit. Bridge uses generate.py, no remote prompt expansion. Use actual compatible pinned version and verify all model rights.
8. Optional local GGUF instruction model: install llama-cpp-python and choose an authorized instruction-tuned GGUF compatible with hardware. The program asks for JSON only; generated plans receive strict schema and asset-path validation.

## Acceptance test on the target PC

- Run doctor; identify missing packages/files. Readiness does not prove model inference.
- Render a single synthetic portrait and visually inspect it before approval.
- Verify 4–8 seconds of local Kokoro narration including pronunciation.
- Verify local ASR transcript coverage and caption timings.
- Render a short head shot first. Watch it for unnatural eyes, teeth, mouth seams and expression.
- Render a single 3–4 second Wan motion clip. Verify movement, visual coherence, no freeze or flicker.
- Only after these succeed, run the 30-second mixed quantum benchmark.
- For monetization, inspect third-party checkpoint licenses and asset permissions, then enable commercial declarations.
- Disconnect/OS-block outgoing network and repeat smoke generation to establish local-only operation on your actual hardware.
- Record model/checkpoint revisions, hardware, wall time, output quality and observed errors. Refine adapter flags when necessary.

## Hardware profiles

CPU-only: retain manual storyboard, local asset editing, diagrams, Kokoro/ASR if compatible, and optional CPU SadTalker as a slow experiment. CPU is not a professional real-time neural video workflow.

GPU preview: test one model at a time. Use approved portrait first rather than full FLUX generation on low VRAM. Enable FLUX CPU offload as configured; offload trades RAM/time for VRAM. An 8–12GB GPU is not promised enough for unquantized FLUX or Wan.

24GB NVIDIA GPU / suitably large RAM: test the official Wan TI2V-5B single-GPU mode and other individual models. Actual speed depends on hardware and implementation. Model downloads may exceed tens of gigabytes.

Separate CLI paths keep runtimes independent. If a model bridge is incompatible with your installed revision, fail closed and adapt the documented parameter list — never call a hosted inference endpoint to hide the problem.
