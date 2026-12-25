# V8 — image-led cinematic director

V8 improves the visual weaknesses in V7: repeated solid navy cards, a text-only closing slide, similar camera movement on every still, and graphic animation updated at only 10 Hz.

## What changed
- Adaptive mode now uses an image-led cinematic visual profile. Optical processes combine a relevant detail photo with an ivory technical illustration; mechanical comparisons show distinct moving iris illustrations; sensor conversion has a macro board backdrop and an animated signal; the closing beat retains a subject image instead of a generic "Takeaway" heading.
- General processes, charts, comparisons and timelines use contrasted warm paper, copper, graphite and green material layouts. These are illustrations, not real photographed surfaces or evidence. When an authorized contextual image is available it takes priority.
- The opt-in tagged local catalog matches both B-roll and graphic backdrops by explicit scene words/phrases, prefers not to reuse relevant images, retains the semantic graphic route, and records the exact background hash and rights. It never retrieves stock media online.
- Still images use a single fractional-coordinate affine sample from the source on every frame; close-ups, people and tight crops stay locked; suitable wide images pan gently and product shots pull back without reverse oscillation. Override `motion_style` in a shot: auto, locked, push, pull, pan_left, pan_right. Imported video retains its own movement; this is not a general video stabilization filter.
- Cinematic graphics are computed at native 30 fps, not repeated 10 fps graphic keyframes. Captions group within their authored shot boundaries. Technical QA checks duration, H.264/AAC, resolution, frame rate and decode. Review visual quality separately.

## Run the reviewed example

After installing local CPU models (SETUP-V6.md and ADAPTIVE-V7.md), run:
```bash
models/cpu/env/bin/python -m studio.v5 render \
  --config config.v6.cpu.generated.json \
  examples/cinematic-camera/plan.json \
  --audio examples/cinematic-camera/neural-narration.wav \
  --preview --output output/cinematic-preview.mp4
```
The bundled plan and catalog contain five original distinct context images. The desk camera, aperture macro, circuit sensor and closing camera are synthetic Blender product illustrations; the lens close-up is a local SD1.5 DPM synthetic image originally generated in V7. The original local Kokoro narration is reused for fair comparison. All frames, graphs, cuts and captions are assembled locally. The 540x540 preview is not live action, a neural talking head or a guarantee of photorealism.

Regenerate the three new local 3D plates if Blender is installed:
```bash
blender -b -t 5 -P examples/render_cinematic_plates.py -- examples/cinematic-camera
```
The script skips existing plates, so move a plate away first to regenerate it. Models are stylized, non-brand-specific and illustrative.

## Build a new video from your own topic and script
Use the dashboard via `bash start-cpu.sh` (fast) or `bash start-quality.sh` (DPM). Select Adaptive mode. Supply a topic and narration (one spoken shot per line). Choose the local visual catalog if you have photos or clips with permission.

```bash
models/cpu/env/bin/python -m studio.v5 plan \
  --config config.v6.cpu.generated.json --title "How a camera captures light" \
  --style documentary --format square --mode adaptive --script examples/adaptive-camera-script.txt \
  --asset-catalog examples/cinematic-camera/catalog.json --output output/camera-plan.json
```
The new plan's `visual_profile` defaults to `cinematic`, with `classic` available as a legacy option. The `background_policy` defaults to `catalog`: matched authorized image backgrounds or a designed procedural material background. To generate missing graphic backgrounds with installed local neural image weights, select the slower option in the dashboard or add `--background-policy local_neural` to the planning command. The optional neural-background route is wired into preflight and render; generation quality is not guaranteed, especially on CPU and abstract subjects. It requires technical and editorial review.
 
The V8 reviewed example uses catalog-matched background images, not brand-new neural generation. The optional missing-background branch is covered by automated test fixtures, not a new real neural render. No hosted generation keys, external image search or third-party generation service is required at runtime. Actual model weights are installed separately.

### Manual overrides
Editable JSON fields per graphic shot:
- `background`: local permitted image path; blank means a material layout or generated synthetic context (depending on background policy).
- `background_rights`: required provenance/permission for a provided image.
- `motion_style`: for a photo, select locked or a gentle one-direction movement.

The project still supports the existing V7 routes and model setup. Full neural lip-synced and true neural video routes remain dependent on their own verified models and hardware.
