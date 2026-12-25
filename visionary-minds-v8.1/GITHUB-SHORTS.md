# V8.1 — YouTube Shorts and GitHub Actions

Create a 9:16, 1080×1920, 30 fps H.264/AAC MP4 with actual local Whisper transcript timing. The workflow validates a final duration of at most 180 seconds. It can automatically select a bundled topic and original narration. The hosted workflow uploads directly to YouTube and requests a private scheduled release at noon or 6 PM Pakistan time. It does not claim that automatic technical checks prove factual, visual, licensing or YouTube policy compliance.

## 1. GitHub-hosted workflow (no generation API key)

1. In this repository, V8.1 lives in `visionary-minds-v8.1/`. The root `.github/workflows/render-shorts*.yml` files are already configured for this location. Run local commands from `visionary-minds-v8.1/`. The older standalone workflow copies inside that folder are for standalone deployment only.
2. Open GitHub repository → **Actions** → **Render YouTube Short (GitHub-hosted CPU)** → **Run workflow**.
3. Leave **auto** selected (the default); leave topic/narration blank and click **Run workflow**. Each run selects one of 30 original education/science/technology/nature scripts in `projects/auto-topics.json`. Selection cycles by GitHub workflow run number, including manual/demo/custom runs; retries keep the same selection. This is a finite editorial library, not live trend discovery. Extend the JSON with reviewed entries for more topics.
4. Select **demo** for the bundled camera Short (locally produced original visual assets and male Kokoro recording). It downloads only the public pinned Whisper weights and renders the vertical project with exact ASR timing.
5. Select **custom** for a topic and user-supplied narration. Keep the script within 300 words and use short sentences or one scene per line (26 words maximum per shot). The workflow provisions public Kokoro, Whisper, SD1.5 and LCM weights, generates local neural speech and still imagery, creates the video, and checks media quality. No LLM topic discovery and no hosted inference API.
6. Optionally commit your authorized tagged media catalog at `projects/shorts-catalog.json`, with referenced assets in the repository. Set **generated_backgrounds** to allow local neural topic-matched backgrounds for unmatched graphic scenes. The catalog-only setting uses the procedural cinematic layouts for unmatched scenes.
7. Leave **publish_to_youtube** enabled (default) for Auto or Custom. The workflow uploads the finished video directly to the connected YouTube channel, schedules it for an eligible publication slot, and retains a small receipt and QA artifact rather than the MP4. Demo and explicit publish-disabled manual runs remain previews only.

GitHub's standard hosted runner is CPU-only; hosted runner capacity, storage, usage allowances, access to pinned public model files and timeouts vary. The demo is light and uses a verified 0.45 GiB Whisper checkpoint. Auto and custom modes can download about 3.44 GiB of model files plus Python dependencies; installing models and CPU generation can take considerable time. The repository is not the model store, and no weights or credentials should be committed. Review asset rights and checkpoint licenses before any commercial or monetized upload. Hosted workflows restore a best-effort cache of public model weights keyed by the pinned manifest; cache misses download weights and every run verifies the file sizes and SHA-256 hashes. Cache eviction or repository limits may require redownloads. The renderer sets offline flags and uses only local checkpoints. A GitHub-hosted Actions environment may communicate with GitHub and download services during provisioning; it is not an air-gapped machine. No GitHub Actions execution has been performed in the development workspace; hosted behavior must be verified in your actual repository.

### Automatic daily publication

| Start render in Pakistan | Requested public YouTube release | UTC release |
| --- | --- | --- |
| 07:45 AM | 12:00 PM | 07:00 |
| 01:45 PM | 06:00 PM | 13:00 |

The GitHub cron schedules are `45 2 * * *` and `45 8 * * *` (UTC). The early start gives the CPU runner four hours and fifteen minutes for provisioning, rendering and uploading. YouTube receives a private upload with `status.publishAt` set to the target time. GitHub can delay/skip scheduled jobs, and YouTube processing or account restrictions can affect actual release. Late slots are rejected instead of requesting an immediate public post.

Manual publishing-enabled runs pick the next noon/6 PM slot with at least 3 hours 15 minutes of lead time at original run creation. Retrying a run does not move it to another slot. The same workflow is serialized, and a slot-specific GitHub artifact is claimed before uploading. If that slot already has a claim, the duplicate run skips. If an upload is ambiguous or fails after the claim was saved, inspect YouTube Studio and the receipt before manually removing the claim; never delete it blindly. The claim expires after seven days, beyond the allowed publication window.

**Existing repository configuration:** set these only as GitHub Actions secrets, never in code:
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`

The refresh token must permit YouTube video uploads on the intended channel. The existing `VM_FREE_TIER_CONFIRMED` Actions variable must equal `1` (confirm your quota first). The optional `YOUTUBE_MADE_FOR_KIDS` Actions variable may be `true` or `false`; the existing project's general-audience default is `false`. Verify this designation with your channel's actual audience and update the variable if needed. Generated realistic imagery is disclosed in the metadata and description; no human editorial approval is claimed. Automated publishing uses the original editorial topic library and verified technical checks, but human review and responsibility for facts, visual quality and licenses remain important.

The previous **Cinematic production** workflow is now manual-only for publishing; its smoke-test branch trigger stays intact. No new scheduled legacy uploads will be started by that workflow. Manual legacy uploads can still publish if explicitly run. To pause V8.1 automatic publishing, disable its workflow or remove the two schedule triggers. Existing scheduled YouTube videos must be managed in YouTube Studio.

## 2. Private self-hosted workflow (recommended for repeated full generation)

Use only a private, trusted repo. Configure an up-to-date dedicated Linux GitHub Actions runner with label `visionary-minds`; the machine needs FFmpeg, fonts, Python, local model setup and adequate storage/RAM. Install V6/V8 models once **outside the checkout** so Actions checkout cannot delete them. Set repository **Variables** (not credentials):
- `VM_PYTHON`: absolute path to the installed local virtual environment Python executable.
- `VM_CONFIG`: absolute path to the installed configuration JSON with verified local model paths, preferably actual absolute paths.

In Actions, choose **Render YouTube Short (private self-hosted)**; provide the topic and script. The workflow runs only for a private repository on the specially labelled runner, and uploads the result as the same downloadable artifact.

Follow GitHub's official instructions for registering the runner and keep untrusted repositories and code away from the machine. Do not commit API credentials or model weights; `.gitignore` covers model/output and generated config paths.

## 3. Run the exact Shorts workflow locally

After local model setup, from the project root:
```bash
models/cpu/env/bin/python scripts/render_short.py \
  --plan examples/cinematic-camera/shorts-plan.json \
  --audio examples/cinematic-camera/neural-narration.wav \
  --config config.v6.cpu.generated.json \
  --output output/youtube-short.mp4
```
To select the next bundled topic locally, run:

```bash
python scripts/select_short.py --run-number 1 --output-dir output/selection
python scripts/render_short.py --topic "$(cat output/selection/topic.txt)" \
  --script output/selection/narration.txt --config config.v6.cpu.generated.json \
  --output output/youtube-short.mp4
```

Use the installed model environment's Python and increment the run number each time. 

For your own topic and short script, omit `--plan` and `--audio`, use `--topic "Your topic" --script my-script.txt` and choose optional `--catalog` / `--background-policy` (default local_neural). The wrapper checks the final file and report: full portrait, actual ASR, H.264/AAC, technical QA and <=180 seconds. It rejects overlong narration instead of silently trimming it.

## Validation scope

The original V8 render pipeline supports portrait/full resolution. The V8.1 demo was rendered on the local CPU with actual Whisper alignment and verified resolution and audio. The workflow scripts validate YAML and shell syntax, and pinned model provisioning was tested against the real installed checkpoint files in offline mode. The scheduling, mocked resumable upload, duplicate prevention, and actual local MP4 publishing gate have been tested. Live YouTube OAuth, scheduled upload and hosted GitHub jobs have not been executed here; the custom path still depends on hardware, dependency installation, checkpoint access, topic/visual quality and actual script length.

Official docs:
- https://support.google.com/youtube/answer/15424877
- https://docs.github.com/en/actions/concepts/workflows-and-actions/workflow-artifacts
- https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/add-runners

- https://developers.google.com/youtube/data/reference/rest/v3/videos
- https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol
