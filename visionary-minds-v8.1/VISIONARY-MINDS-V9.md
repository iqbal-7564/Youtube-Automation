# Visionary Minds V9 — editorial intelligence

The existing GitHub-hosted CPU Shorts workflow uses V9 by default, without adding external paid generation APIs. Keep the compatibility directory name `visionary-minds-v8.1` to avoid breaking Actions paths.

## Architecture
* Automatic selection uses the existing original editorial topic bank; planned scenes retain explicit process, comparison and chart routes.
* Approved real footage outranks generated imagery only for concrete B-roll. Curated files are fetched before rendering, checked against the original byte size and SHA-256, trimmed to reviewed usable intervals, and separately hashed. No scraping CNN broadcasts or assuming reuse rights.
* V9 evaluates actual sampled image data (edge detail, exposure/blank frames, temporal differences) and scene-tag relevance, avoids repeated footage, checks duration, and records candidate scores and selection decisions. These are heuristic technical indicators, not proof of semantic correctness or artistic quality.
* Optional `--clip-model /absolute/path` uses an operator-installed Transformers CLIP checkpoint locally, with visual/text cosine scoring. No remote checkpoint pull; not enabled on hosted CPU by default.
* Camera lesson uses original bundled Blender camera, lens and sensor illustrations and scientifically correct wide/narrow aperture animation, rather than unrelated diffusion images. Real footage and synthetic assets are visibly identified. Existing Blender reproduction scripts: `examples/render_camera_blender.py` and `examples/render_cinematic_plates.py`.
* V9 brand captions/source provenance use native ASS and FFmpeg, actual Whisper word timing and Shorts-safe margins. Optional Remotion composition adds an animated original brand header/progress strip.
* Final output remains 1080x1920, 30 fps, H.264/AAC; existing full decode, duration, transcript and SHA-256 upload validation remain intact. The V9 report adds pixel metrics and selected footage credits. Attribution is included in the YouTube description; footage credits cannot be silently truncated.

## Running
Manual Actions: select Auto (default) or Custom with publication enabled to upload publicly as soon as rendering and QA finish. Manual runs claim their own GitHub run ID, not a daily scheduled slot; rerunning the same run cannot duplicate the upload. Demo and publication-disabled runs remain previews. Automatic schedule: one workflow, 12:00/18:00 PKT publication; it starts 4h15 earlier, retains existing duplicate slot claim/OAuth checks and no normal MP4 artifact. Schedules may be delayed by GitHub or YouTube. No publication is attempted by local render commands.

```bash
python scripts/prepare_footage.py --topic 'How lava forms new rock' --output-dir /tmp/vm-footage
python scripts/render_short.py --topic 'How lava forms new rock' --script narration.txt --config config.json --footage-catalog /tmp/vm-footage/catalog.json --output output/short.mp4
```

The bundled public-domain source is USGS H. Winslow and M. Patrick's April 22, 2025 Kīlauea lava fountaining footage, from [USGS](https://www.usgs.gov/media/videos/april-22-2025-kilauea-episode-18-lava-fountaining-video) and its [Wikimedia Commons file](https://commons.wikimedia.org/wiki/Special:Redirect/page/166057027). It is provisioned only for the matching volcano topic; other topics need independently rights-reviewed sources. The original clip's download and size/hash were verified. No external footage is represented as camera footage. Unavailable source downloads produce an empty catalog; an unverified asset cannot enter the selection path. Additional local assets require path, tags, license, creator, source URL, and SHA-256 (see prepare script and example manifest); do not declare rights you do not have.

## Remotion (optional)
Remotion has license conditions; confirm eligibility under its license before production use (https://www.remotion.dev/docs/license). V9 does not require it for scheduled CPU jobs. To test/install and use the optional overlay:
```bash
cd studio/v9/remotion
npm ci
npm run typecheck
cd ../../..
VM_REMOTION_FREE_LICENSE_CONFIRMED=1 python scripts/render_short.py --plan examples/cinematic-camera/shorts-plan.json --audio examples/cinematic-camera/neural-narration.wav --config config.json --remotion-brand --output output/short.mov-brand.mp4
```
Its external dependencies are version-pinned; headless Chromium must be runnable. If unavailable, do not pass the optional flag. Remotion isn't a substitute for Blender or footage sourcing.

## Scope and manual review
No model claims to certify photorealism or copyright, and this is not a universal footage library. For unsupported topics, V9 explicitly labels synthetic illustration or graphics. CPU is suitable for editing, Kokoro and Whisper, light local image generation, and pre-rendered 3D assets, not unrestricted photoreal video diffusion. Before extending the asset registry, review rights, actual visible content, source identity, portrait cropping, and scientific accuracy. The optional CLIP weights are not bundled. The original first-party Blender plates are still illustrations, not real photography.
