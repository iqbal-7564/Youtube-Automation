# Visionary Minds V4 — Offline Studio

A local-first multi-format video authoring and rendering application. No external API key, account login, stock-video endpoint, hosted LLM, hosted image/video generator or automatic publisher is necessary for the V4 rendering workflow. **It is an extensible video studio, not a promise that any prompt becomes a perfect photorealistic movie.**

## What works now

- A browser dashboard served only on your own computer, plus a CLI.
- Eight style presets: documentary, talking head, explainer, product, story, tutorial, news and presentation. The style changes graphic treatment and guides the optional planner; it is not eight separate AI models.
- Vertical 1080×1920, widescreen 1920×1080 and square 1080×1080 H.264 MP4, 30 FPS; half-resolution previews, optional burned-in captions, SRT and a technical QA report.
- Mix text, diagrams, charts, authorized local images and authorized local footage. Use procedural Blender scenes from the previous version or your own asset library. Image shots get camera movement; graphic shots remain stationary so their text stays readable.
- Scene durations come from actual per-scene supplied speech or local TTS when available. Without speech, silent scenes use planned duration; a silent export has no audio track. No added music. Clip audio is replaced by the selected narration track (original footage audio is omitted in V4).
- Optional local GGUF planner, local image diffusion, offline cached Kokoro synthetic voice, a local video renderer adapter, and a lip-sync adapter. These optional integrations need separate installation and model files. They are not bundled and were not tested with real models on the authoring computer.
- No automatic upload, no trend scraping or real-time fact lookup, no billing. Manual review is required before publishing or sharing. Automatically generated news or factual claims need independent verification.

## Windows setup

1. Extract the ZIP into a normal local folder.
2. Install Python 3.11 or 3.12, FFmpeg with ffprobe, libx264, AAC and libass, and make the programs available on PATH. Install the DejaVu Sans font (recommended for captions).
3. Open PowerShell in the project folder:

```powershell
python -m pip install -r requirements.txt
python -m studio doctor
python -m studio ui
```

4. Open **http://127.0.0.1:8765** in your browser. Keep the terminal open. You can also double-click `start-studio.bat` after installation. On Linux or macOS use `./start-studio.sh`; file paths and fonts may need adjustment. Windows/macOS were not executed in this authoring environment.

The dashboard can load the bundled demos, build a storyboard from your script, or draft with your configured local GGUF AI model. Review and edit the plan before rendering. Output goes to a unique folder under `output`, with MP4, SRT, JSON report and plan. Dashboard scene asset paths resolve against the extracted project folder; CLI plans resolve them relative to the plan file.

For a computer that must never go online, download the installers, compatible Python wheels and model files beforehand on another machine and transfer them. Install from a local wheelhouse with `python -m pip install --no-index --find-links /path/to/wheels -r requirements.txt`. No key is requested at runtime. License terms and access conditions depend on the chosen model; choose models whose weights you have documented permission to use. Never insert a cloud API key into config.json.

## Ready-to-run examples

```sh
# Product preview: original CGI, no audio.
python -m studio render examples/product.json --preview --output output/product.mp4
# Documentary preview: previously synthesized male narration is reused as local WAVs.
python -m studio render examples/quantum-mixed.json --voice provided --preview --output output/documentary.mp4
# Native full-HD vertical:
python -m studio render examples/quantum-mixed.json --voice provided --output output/documentary-full.mp4
```

The example phone and chip are original Blender renders produced by V3.1, not recorded photography. The supplied male narrator was originally made with a hosted sound service in V3.1; V4 reuses that file offline. It is synthetic, not a human recording, and actual pronunciation has not been auditioned in this environment. V4 did not synthesize fresh demo speech. See included test results. The legacy benchmark remains independently runnable in `legacy-v31/`.

## Make videos about new topics without AI

Write a script, one scene per line, in a plain text file:

```sh
python -m studio plan --title "How a demonstration works" --style explainer --format shorts --script my-script.txt --output output/storyboard.json
python -m studio render output/storyboard.json --preview --output output/preview.mp4
```

This uses your text, not invented facts. Edit each scene's visual and asset fields to add your own pictures, video, charts and diagrams. If you already have recorded narration split by scene, specify the `audio` paths and use `--voice provided`.

## Enable local AI (no API key)

Copy `config.example.json` to `config.json`. For the CLI pass `--config config.json`; the dashboard reads config.json automatically. See `docs/model-config.example.json` for a complete configuration. Replace placeholder absolute file paths with your actual installed assets.

| Component | Local method | Setup |
|---|---|---|
| Text planner | llama-cpp-python and an instruction-following GGUF | Install compatible llama-cpp-python build; set `gguf`, optionally `gpu_layers` and `context`. |
| Images | Diffusers model folder | Install compatible PyTorch, diffusers, transformers and accelerate; set `image_model` to an already-downloaded pipeline; select cpu or cuda. |
| Male narration | Kokoro | Install Kokoro and its required phonemizer, cache the supported Kokoro-82M model and chosen voice in advance. Set `voice: am_michael`, `language: a`. Or use a custom local speech adapter. |
| Actual AI motion | CogVideoX example bridge or custom local video model | Install a compatible PyTorch/Diffusers video stack, copy a permitted compatible model folder, configure video adapter. Needs substantial GPU/RAM and disk capacity. |
| Presenter | SadTalker example bridge or custom local lip-sync model | Install SadTalker, its compatible dependencies and checkpoints in a separate environment; set the authorized portrait and adapter. Use a synthetic or consented adult portrait. |

The optional modules deliberately fail if a model or dependency is missing; they do not call a hosted API or silently replace a missing model with a placeholder. Hugging Face/Transformers offline flags are set, image/video models are loaded from local directories, and the media pipeline restricts FFmpeg to local-only protocols. Third-party local adapters are trusted, operator-installed executables: their own behavior is not sandboxed by this package. To enforce total network isolation at the OS level, run all components with outbound networking blocked after installation. Do not run untrusted model code, downloads, adapter commands or edited config files. No arbitrary script generation from the LLM.

**Model-assisted draft:** 
```sh
python -m studio plan --config config.json --title "A day on Mars" --style documentary --format shorts --visual ai_image --brief "Fictional future story; no factual claims" --scenes 5 --output output/mars.json
python -m studio render output/mars.json --config config.json --voice local --output output/mars.mp4
```
Change visual mode to `ai_video` for generated motion, or `talking_head` for presenter-only shots with an installed adapter. For mixed head/cutaway shots edit the resulting JSON, setting per-scene visual types as needed. Model seeds and visual prompts can help consistency, but automatic identity, object continuity, accurate lip synchronization, narrative quality and photorealism are not guaranteed. Review generated plans and every scene.

### Local adapter contract

In config.json, `adapters` holds trusted arrays of command arguments, not shell commands. A whole token such as `"{prompt}"` is replaced by the value, not interpreted as shell code. Every adapter must save an actual media file at `{output}` and exit nonzero on failure. For speech use a WAV; for image use PNG; for video/head use MP4. Use absolute executable/script/model paths if your PATH is not configured.

| Adapter | Available variables |
|---|---|
| speech | text, voice, output |
| image | prompt, width, height, seed, output |
| video | prompt, width, height, seconds, seed, output |
| talking_head | portrait, audio, width, height, seconds, output |

Concrete optional bridge examples live in `studio/adapters.py`. CogVideoX uses standard native model dimensions, 49 frames at 8 fps, and the main editor fits the canvas. Generated video may be cut or freeze-padded to the scene duration. For sustained motion, plan shots within model duration or configure a suitable video adapter. SadTalker receives a source portrait and actual narration; the editor rejects duration mismatch above 0.25 seconds. Real model installation/inference and perceptual lip-sync have **not** been verified here. Version changes may require adjusting the bridge. The generic adapter contract was tested.

## Scene JSON reference

```json
{
  "title":"A process",
  "style":"explainer",
  "format":"shorts",
  "notes":"Verify factual claims and permissions before use.",
  "scenes":[
    {"title":"Start here","narration":"First, inspect the input.","visual":"diagram","labels":["Input","Process","Output"],"seconds":4},
    {"title":"How it looks","narration":"A closer view of the key object.","visual":"image","asset":"local-image.png","seconds":5}
  ]
}
```

Scene types: text, diagram (2–6 labels), chart (1–6 numeric nonnegative values paired with labels), image, footage, ai_image (prompt), ai_video (prompt), talking_head (local portrait via scene asset or config portrait). Audio in provided mode is a local scene audio file. Scene durations are between 1 and 120 seconds when planned; voiced scenes can be .2–120 seconds after normalization. Up to 100 scenes and 30 minutes total. Use verified numbers for charts. Input media must be authorized for your use. Caption timing is estimated within each scene, not word-level forced alignment. Long text should be split into shorter scenes. Video quality checks are technical, not editorial.

## Tests and limitations

```sh
python -m unittest discover -s tests -v
```

14 regression tests passed, including native square 1080×1080 export, adapter contract, invalid input rejection, missing adapter and silent talking-head fail-closed behavior. Dashboard local HTTP and storyboard job smoke test passed. Both example MP4s were generated and fully decoded, with six technical checks each and preview frames inspected. See `docs/test-results.txt` and example reports.

No GPU, model weights, or local AI runtime was present on the authoring computer. Local planning, fresh synthetic voice, AI-image generation, text-to-video model and real lip sync remain optional integrations requiring setup and validation on your hardware. This version does not guarantee that any requested type of video can be produced at professional quality: complex acting, long-term character continuity, accurate news footage, photorealistic environments and domain-specific scenes may need real authorized assets, better local models and multiple editorial passes.

## V4.1: code-only procedural CGI presenter

The new explicit scene type `procedural_head` uses original Blender geometry, procedural materials, locally rendered mouth/eye poses and an audio-energy-driven approximate mouth animation. No portrait image API, hosted avatar, GPU model, or account is used. This is an animated **stylized CGI character**, not an actual filmed person, photorealistic face model, or verified phoneme-level lip synchronization. It includes subtle blinking, interpolated mouth shapes, localized 2D nods and camera drift. All pose plates are included so reproducing the example does not require Blender; to change the model, regenerate locally with Blender:

```sh
blender -b -t 6 -P studio/blender_presenter.py -- assets/presenter
python -m studio render examples/talking-head.json --voice provided --preview --output output/code-presenter.mp4
```

The example reuses the earlier synthetic male narration as a local WAV, which was originally created with a hosted sound service. This demonstration generates no new narration and uses no hosted visual or avatar calls. You can use a permitted new local audio recording with any script, or configure the previously documented local Kokoro/voice adapter for new synthetic speech. The separate `talking_head` mode is still available for higher-fidelity local AI lip-sync if you install a compatible model. V4.1 does not yet produce a photorealistic filmed presenter solely from code.

For a fresh end-to-end demonstration without even reusing the supplied male narration, there is an explicitly opt-in local FFmpeg Flite synthetic male speech backend. It requires an FFmpeg build with the flite filter enabled and is noticeably more robotic than a modern neural or real human voice:
```sh
python -m studio render examples/talking-head-local.json --config config.flite.json --voice local --preview --output output/local-presenter.mp4
```
