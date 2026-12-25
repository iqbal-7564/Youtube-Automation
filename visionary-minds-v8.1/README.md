# Visionary Minds V8.1 — Shorts + GitHub workflow

V8.1 adds full vertical Shorts export verification, pinned local model provisioning, and a single GitHub-hosted Actions workflow. **Automatic Shorts:** the hosted workflow selects an original topic and narration from a 30-topic local library by default; click Run workflow without filling either field, or let its twice-daily publishing schedule run. It renders early, uploads directly to YouTube using the existing OAuth secrets, and schedules public release for 12:00 and 18:00 Pakistan time. Publication receipts and technical QA are retained; no normal video artifact download is needed. Read [GITHUB-SHORTS.md](GITHUB-SHORTS.md) to use GitHub.

V8 adds topic-matched visual context, varied material-based compositions, native 30-fps graphic animation, stable still-image framing, and shot-bounded captions. Read [CINEMATIC-V8.md](CINEMATIC-V8.md).

V7 adds adaptive script-based visual direction, animated comparisons, timelines, process graphics, bar charts, takeaway typography and optional matching of authorized local B-roll. See [ADAPTIVE-V7.md](ADAPTIVE-V7.md) for the new workflow.

V6 extends the earlier V3–V5.1 project with a verified CPU neural workflow and a durable local dashboard, without hosted generation APIs or API keys. Actual local checkpoints generated the example male narration and synthetic portrait; the editor produced a narrated MP4 with ASR captions. FLUX, SadTalker, MuseTalk and Wan bridges remain GPU/full-profile integration candidates, not verified talking-head or motion engines here. Do not confuse legacy CGI examples or a neural still video with genuine lip-synced neural motion.

## New: V6 CPU neural setup and verification

Read [SETUP-V6.md](SETUP-V6.md) first. Actual Kokoro, Whisper, Qwen and Stable Diffusion 1.5 + LCM inference succeeded in the development workspace, including a 540×540 MP4 with a generated portrait and neural narration. The workspace has no GPU; no true lip-synced presenter or Wan motion clip was verified. Actual model files are not bundled; see the verified pinned hashes in models-cpu-manifest.json and the audit/evidence under docs/v6.

```bash
python3 setup_cpu.py --profile cpu-visual
python3 setup_cpu.py --list-sources
python3 setup_cpu.py --profile cpu-visual --install --accept-downloads
bash start-cpu.sh
```

## GPU: automated setup (Linux / Windows WSL2)

Read [SETUP.md](SETUP.md) first. For a supported GPU machine with the system prerequisites installed, run:

```bash
bash setup-all.sh --profile full
bash setup-all.sh --list-sources
bash setup-all.sh --profile full --install --accept-downloads
bash start-local-studio.sh
```

The installer downloads weights once, configures separate engines, and runs actual offline-mode inference tests. No models are bundled. Other manual configuration instructions below remain available.

## Original manual start

1. Install Python 3.11 or 3.12 and FFmpeg with ffprobe, libx264, AAC and libass on PATH.
2. Extract this entire project and open a terminal in its folder:

```sh
python -m pip install -r requirements.txt
python -m studio.v5 doctor --config config.v5.example.json
python -m studio.v5 ui --config config.v5.cpu.json
```

Open `http://127.0.0.1:8765` in your browser. The readiness indicators report setup prerequisites, not verified inference. The dashboard has a storyboard editor, a mixed-shot example, local model status, a render job and video preview/download. No external browser resources. The server is loopback-only; do not expose this trusted local application to other computers. Configure your own `config.v5.json` and use `start-v5.bat` on Windows or `./start-v5.sh` on Unix. The UI's local paths resolve relative to the project root; CLI plan assets resolve relative to the plan file. Absolute local paths are recommended.

The existing V4.1 CLI is unchanged and remains available via `python -m studio`. See `docs/README-V4.1.md` for legacy rendering. V5 is separate so the strict pipeline never silently falls back to procedural actors.

## V5 features and actual status

| Feature | Implementation state |
|---|---|
| Mixed-shot storyboard and strict route validation | Implemented, tested |
| One master-narration timeline and frame-accurate scene cuts | Implemented, tested with supplied audio |
| Local FLUX.1 Schnell text-to-image | Concrete Diffusers bridge; needs actual weights and hardware validation |
| Local Kokoro natural synthetic speech | Concrete local cached-model bridge; real inference untested here |
| Local Whisper spoken word timestamps and transcript matching | Concrete faster-whisper bridge; alignment algorithm tested with explicit timestamp fixtures; neural inference untested here |
| Reusable presenter identity and SHA approval | Implemented, tested; neural presenter fixture routing tested |
| SadTalker portrait animation | Concrete local executable bridge; actual inference untested |
| MuseTalk 1.5 video/portrait-driver lip refinement | Concrete local executable bridge; actual inference untested |
| Wan2.2 TI2V-5B moving footage | Concrete local executable bridge; actual inference untested |
| FFmpeg native Full HD output or half-resolution preview | Encoder tested; source model resolution varies |
| Automatic retries for blank image/short/frozen motion | Implemented and tested with test patterns |
| No freeze padding, no cartoon substitution | Implemented and tested |
| Human editorial review and exact output SHA | Implemented; production approval rejects preview/test output |
| Photorealism, perceptual lip-sync, face identity assessment | Requires human review; not certified by technical QA |

## Model setup (one-time internet access or offline transfer)

Model inference is local. Download weights and dependencies once, or transfer them from another authorized computer. Your GPU and RAM decide which models are feasible. Do not try to load the full set on a low-memory computer. The original GPU profile was not verified in the authoring host. The V6 CPU profile has actual inference evidence; no large model files are bundled, and dependency versions may require adjustment on your hardware.

1. Copy `config.v5.example.json` to `config.v5.json`. Edit paths and executable names. On Linux/macOS change Windows venv paths to e.g. `models/sadtalker-env/bin/python`. Use a separate environment for each external model repository; requirements are often incompatible.
2. Install a PyTorch build appropriate to your machine/CUDA from the official PyTorch installation instructions. For the V5 main environment optional neural requirements:

```sh
python -m pip install -r requirements-v5-neural.txt
# Optional script planner:
python -m pip install llama-cpp-python
```

3. Review the exact model cards, checkpoint licenses and source-repo revisions in `docs/v5/SETUP.md`. Use official setup instructions for SadTalker, MuseTalk and Wan2.2. Set their local Python executable, checkout and checkpoint paths in config.
4. An opt-in download helper is included. It is never called during render:

```sh
python -m studio.v5.modelctl list
# Replace COMMIT_SHA with a 40-character revision from the official model repository.
python -m studio.v5.modelctl fetch flux --revision COMMIT_SHA --accept-license-and-download
python -m studio.v5.modelctl fetch asr --revision COMMIT_SHA --accept-license-and-download
python -m studio.v5.modelctl fetch kokoro --revision COMMIT_SHA --accept-license-and-download
python -m studio.v5.modelctl fetch wan --revision COMMIT_SHA --accept-license-and-download
```

The helper makes a setup-only repository download, passes no token, writes a local receipt, and refuses mixing nonempty model destinations. If the repository requires an account or terms acceptance, obtain permitted weights manually and configure their local path. Do not enter a generation API key. Kokoro uses the default Hugging Face cache. Setup can require many GB of disk, time, and bandwidth. An air-gapped installation must also pre-cache all third-party auxiliary weights.

5. Run preflight:

```sh
python -m studio.v5 doctor --config config.v5.json --project examples/v5/quantum-hybrid.json
```

All relevant engines must be available. A ready check verifies path/file/library prerequisites only, not compatibility or complete checkpoint integrity. Verify real inference using short tests after installation. Do not enable commercial mode until every included model and dependency license has been reviewed. In `rights`, set `commercial: true` and list only specific verified engine names in `approved` (flux, asr, kokoro, sadtalker, musetalk, wan). This is a user declaration, not automated legal certification.

## Produce a V5 cinematic video

### A. Plan

Write a UTF-8 file with one short spoken shot per line, preferably 6–13 words and factual content already reviewed. Then:

```sh
python -m studio.v5 plan --title "A science documentary" --script script.txt --mode hybrid --output project.json
```

For a local LLM draft, configure `gguf` then omit `--script` and use `--brief`. The draft is unverified and must be edited. The deterministic script mode routes shots to different explicitly selected visual types; it is not a full semantic video-understanding system.

### B. Prepare the approved presenter

The sample uses a fictional adult synthetic portrait. You can also use your own portrait or a consented person's asset. Record permissions. For a MuseTalk-only configuration, provide a consented local driving video long enough to cover the master narration.

```sh
python -m studio.v5 prepare-presenter examples/v5/quantum-hybrid.json --config config.v5.json --output presenters/science
```

Inspect the generated `presenter.png` (or supplied original). Set `presenter.portrait` in your plan to its absolute local path, `presenter.rights` to its provenance/permission, and `presenter.approved_sha256` to its exact `identity_sha256` from `presenter-identity.json`. Use the **original** identity source shown in the receipt, not a converted copy with a different hash. This makes the presenter stable across shots and subsequent videos. Production mode requires approval; preview mode may generate the identity automatically.

### C. Render

```sh
python -m studio.v5 render examples/v5/quantum-hybrid.json --config config.v5.json --preview --output output/quantum-preview.mp4
# Alternatively, supply an authorized continuous local male recording:
python -m studio.v5 render project.json --config config.v5.json --audio narration.wav --preview --output output/preview.mp4
```

Without `--audio`, V5 synthesizes the entire script locally with Kokoro. Whisper returns actual spoken word timestamps; transcript matching rejects low coverage. It is **ASR-based alignment, not phoneme-level forced alignment**. If ASR missing and you only want an engineering preview, pass both `--preview --allow-estimated-timing` with a supplied WAV. This path is clearly labeled and cannot receive production approval.

For native 1080×1920, 1920×1080, or 1080×1080 output, remove `--preview`. The underlying generated media may have lower native resolution; scaling does not make native imagery more detailed. Render refuses short motion sources rather than freezing frames. Wan short-shot timing must fit `wan.max_seconds` (default 5) measured from the narration; shorten/split lines if it fails. Presenter uses a single continuous animation of the entire master speech, trimmed into individual shots. This prioritizes consistent identity and timing; it does not prove visual identity or lip-sync quality automatically.

Result: MP4, SRT, JSON technical QA report, word timestamp JSON, plan JSON, and an `.assets` folder containing reusable generated source images/animations by default. Outputs never overwrite originals. There is no automatic public publishing.

### D. Human visual review

Review every shot, compare the media with facts and audio, check identity, lips, eyes and artifacts, and confirm permissions. Copy `examples/v5/review.example.json`, insert the exact video SHA from the report, name the reviewer, and mark each item true only after actually reviewing it.

```sh
python -m studio.v5 approve output/full.mp4 --review review.json
```

The CLI records human approval of the exact video, and refuses preview, test-backend, estimated-timing or failed-QA exports. It never uploads anything.

## Code structure

```
studio/v5/
  spec.py        Strict mixed-shot storyboard and director
  config.py      Hardware/model readiness, license declarations
  engines.py     Local FLUX, Kokoro, Whisper, SadTalker, MuseTalk, Wan
  alignment.py   Master narration and speech-word matching
  quality.py     Blank-image / short-clip / frozen-motion checks
  pipeline.py    Production timeline, retry, edit, review gating
  modelctl.py    Explicit offline-setup model downloads
  ui.py/html     Offline local browser dashboard
```

`studio/` still contains the V4.1 fallback/legacy code, including its cartoon demonstration. That route is explicitly rejected by V5's validation. Keep Blender for scientific diagrams and procedural technical imagery; human subjects require neural models or authorized real footage. No stock media fetcher or hosted inference is included.

## Safety and realism

Generation calls use local paths and Hugging Face/Transformers offline settings. FFmpeg local protocol restrictions are preserved. Third-party repositories are trusted operator-installed code; this application cannot guarantee that every dependency is network-isolated. Enforce outbound network blocking at the OS level for strict no-network operation. Dependency/model setup, electricity, disk, and hardware have costs; there are no per-video hosted inference API charges in the intended local workflow.

The new logic measures source resolution, rough detail, motion/freeze behavior and decode/compliance; it cannot guarantee a face looks like a person photographed by a camera, verify true phoneme lip-sync, or detect all bad hands/eyes/flicker. Do not use it to misrepresent an actual person. Use synthetic adults or consented people and clear disclosures as applicable. Generated documentary imagery is illustrative, not evidence of real events. No music is added.


## Visionary Minds V9

The Shorts workflow defaults to V9 editorial selection, source provenance and branded editing. See [the V9 architecture and operating guide](VISIONARY-MINDS-V9.md).
