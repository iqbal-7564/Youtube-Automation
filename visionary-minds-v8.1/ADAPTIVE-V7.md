# V7 adaptive visual director — entirely local rendering

V7 extends the V6 CPU neural workflow. The operator selects the topic. Give the studio a script (one spoken shot per line), or use the existing installed Qwen GGUF planner to propose a draft for that topic. Adaptive uses the topic and words in each individual line, not its position, to choose a visual route. Review the storyboard, factual content, permissions and look before rendering. No generation API keys; weights are downloaded once during installation and runtime uses local files.

## Start on Linux or Windows WSL2

1. Install system prerequisites in SETUP-V6.md, including Python and FFmpeg.
2. Run `python3 setup_cpu.py --profile cpu-visual --install --accept-downloads`. The model weights are NOT bundled in this source archive.
3. Run `bash start-cpu.sh` and open the local dashboard at http://127.0.0.1:8765.
4. Choose **Adaptive script-based visuals**. Enter a topic and a script or brief, click Create storyboard, edit any visual route/labels/prompt in the JSON editor, and render. The storyboard displays the selected visual type and reason; the editable plan contains visual_intent and rationale for each automatically selected scene.
5. Preview is half resolution. Production requires exact ASR alignment and successful local model/media validation. Visual/factual and rights review is still required.

Command line with installed CPU environment:
```bash
models/cpu/env/bin/python -m studio.v5 plan --config config.v6.cpu.generated.json \
  --title "How a camera captures light" --mode adaptive --style documentary \
  --format square --script examples/adaptive-camera-script.txt --output output/camera-plan.json
models/cpu/env/bin/python -m studio.v5 render --config config.v6.cpu.generated.json \
  output/camera-plan.json --preview --output output/camera-preview.mp4
```

## Automatic choices
| Script cues | Visual route |
|---|---|
| Concrete subject / context | Local SD1.5/LCM neural photo; gentle camera push-in |
| Physical details, people, environments, products, actions | Different topic/scene-based photographic prompts and camera framing |
| First…then…finally… / converts X into Y | Animated process or conversion diagram, extracted clauses |
| Versus / whereas / compared with | Animated side-by-side comparison with script-derived labels |
| Two or more explicitly supplied ascending years and event phrases | Animated timeline |
| Explicit label=value pairs, e.g. Results: A=2, B=8; or labeled measurements with matching units | Animated bars with exact supplied values; no invented figures |
| Remember / in short / key takeaway | Large, readable animated typography |
| Optional matching authorized local photo/video | Actual imported media, matched to scene words/tags |
| Operator chooses presenter / moving footage | Existing model-specific routes; fail closed until verified weights and setup are present |

Graphic rendering is original procedural motion, not generated live action. V7 includes qualitative camera-optics and aperture diagrams when the script explicitly matches those concepts; other processes and comparisons use general diagrams. Do not treat generated stills as footage or factual evidence. Rule-based planning is not a universal semantic verifier; rephrase ambiguous science, edit the selected route manually, or supply accurate visual assets. A local Qwen model can draft scripts and visual prompts, but the director is deterministic and conservative about numerical content.

## Image quality control
Quick previews use the V6 LCM scheduler by default. After setup, run `bash start-quality.sh` for a verified DPM quality-profile starting point instead of `bash start-cpu.sh`. Technical QA checks file and media properties but cannot ensure that a generated subject actually matches the narration. For harder photographic subjects, edit the installed configuration's sd15 section while preserving the model paths:
```json
{"scheduler":"dpm","long_edge":384,"steps":10,"guidance":7.0}
```
This switches the same local SD1.5 checkpoint to its standard DPM multi-step scheduler without applying the LCM adapter. Increase resolution and steps on faster hardware. Review the results and amend the prompt or select your authorized local footage if necessary. DPM is slower and not a guarantee of photorealism or semantic correctness.

## Optional authorized media catalog
Create a JSON catalogue of local files with descriptive tags and explicit permission. Paths are resolved relative to the catalogue and converted to absolute local paths. Example:
```json
[
  {"path":"media/your-lens-video.mp4","type":"video","tags":["glass lens","camera","lens"],"rights":"Operator owns the recording"},
  {"path":"media/your-sensor-photo.jpg","type":"image","tags":["electronic sensor","camera sensor"],"rights":"Operator owns the image"}
]
```
These paths are examples only; substitute your actual files. Add the catalog path in the dashboard or `--asset-catalog path/to/catalog.json` in adaptive CLI planning. The director uses an exact multiword phrase or at least two scene-word matches; longer video clips are screened by estimated duration before selection and strictly checked against actual audio duration during rendering. Unmatched scenes use generated photos. The comparison/chart/process routes are preserved. Imported media needs a valid rights declaration. No web assets are automatically fetched.

## Verified development examples and remaining scope
- V6 verified actual CPU inference for SD1.5 + LCM, Kokoro, Whisper and Qwen.
- Adaptive route, catalog, no-invention data, graphic formats, exact 30-fps encode and legacy pipeline tests are available in tests/.
- The V7 demo uses a user-selected-in-code example topic, original example narration and original local graphics; the project does not scrape or copy outside reference videos.
- This CPU profile moves a camera over generated stills and animates diagrams; true neural live motion and lip-sync are separate, unverified GPU/full-profile integrations. No claim of universally photorealistic footage or professional human aesthetic approval.
- English rule cues currently; other languages should be translated to an English planning script or routed manually. TTS voice/language may also need local configuration.

## Reproduce the reviewed reference video
The final reference example includes the actual local Kokoro male narration and a locally produced two-cut camera clip (original Blender camera product render plus an SD1.5 DPM lens still). The two initial LCM photos were rejected for visual irrelevance. The sensor conversion is a schematic and the camera clip is synthetic, not filmed footage. The reviewed sample can be re-rendered with the same local voice and visual files:
```bash
models/cpu/env/bin/python -m studio.v5 render --config config.v6.cpu.generated.json \
  examples/adaptive-camera-reviewed/plan.json --audio examples/adaptive-camera-reviewed/neural-narration.wav \
  --preview --output output/adaptive-reference.mp4
```
For the original procedural camera render, run Blender locally with `blender -b -t 2 -P examples/render_camera_blender.py -- /absolute/path/camera.png`. Blender is optional; the saved sample clip is bundled. The source is an original generic camera visualization, not an exact manufacturer design.
