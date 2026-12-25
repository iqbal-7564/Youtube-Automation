# V6 engineering audit and acceptance evidence

## Scope

The prior V5.1 plan was upgraded with a lower-memory, explicitly selected neural
still-image backend, a real CPU model runtime, pinned model manifests, stronger
readiness detection, and persistent local studio jobs. This is not an imitation of a
hosted service or an unsupported claim of complete neural video capability.

## Actual inference performed

The development workspace installed PyTorch CPU, Kokoro, Whisper (CTranslate2),
llama-cpp-python and Diffusers/PEFT. The models used 4.81 GB of weights from pinned
repositories. The configured local models themselves produced the artifacts below.

| Engine | Evidence |
|---|---|
| Kokoro 82M | 8.55-second synthesized male voice; WAV SHA-256 in report |
| Whisper Small CT2 | 17 recognized and 17 expected words matched; actual word timestamps |
| Qwen 2.5 1.5B Q4 | Actual local text output plus three-shot structured storyboard on the chosen topic |
| SD1.5 with LCM | Actual 512×512 generated fictional adult portrait; 6 diffusion steps, no cloud image request |
| FFmpeg editor | 540×540, 30 fps, 8.567 seconds, H.264/AAC, valid decode, verified output and subtitles |

The image is a synthetic still and the video is a narrated photo preview with camera
motion. It is **not** audio-driven mouth animation or neural moving footage.
The exact neural narration WAV was supplied to the editor, verified by matching its
SHA-256; therefore the MP4 render report identifies it as supplied audio, not a second
synthesis. The demo output passed technical QA but remains unapproved for publication.
The original generated prompt exceeded the SD1.5 CLIP token limit. The updated code
reduces redundant prompt suffixes and provides a warning when the limit is exceeded.

## Findings and repairs

1. Readiness previously relied on directories/import availability. The new checks
   require selected checkpoint files and substantial minimum sizes; passing a
   preflight is still not inference. The dashboard's verified status additionally
   matches configuration, package versions, checkpoint metadata and actual local
   inference evidence. The installer validates cryptographic file hashes separately.
2. PyAV's installed version was incompatible with the older faster-whisper decoding
   call. The studio now decodes local input with restricted-protocol FFmpeg and
   passes 16 kHz float PCM directly to Whisper. Actual rerun succeeded.
3. Kokoro's normal English language frontend could fetch a missing spaCy model.
   The explicit local CPU profile instead uses espeak only for phonemization; the
   waveform is generated entirely by the Kokoro neural model. No cloud voice is used.
4. llama-cpp-python's first build failed due to an unavailable compiler specified
   by the shell. The setup now selects detected GCC/G++ explicitly; actual build
   and model inference succeeded. User chooses title/topic; the local language
   model returns compact JSON narration/prompts, and code sets routes and IDs.
5. Old dashboard state was memory-only. Durable SQLite job history, exclusive
   project locking, explicit interruption status, artifact guard and job check
   endpoints are now implemented and tested through local HTTP.
6. Local source and model downloads use pinned CPU revisions and SHA-256/size
   validation; resume does not trust unverified partial files. The main CUDA installer
   remains separate and is not certified by these CPU tests.
7. Presenter identity is prepared and reviewed explicitly (fixed file hash); the
   studio never claims a generated static portrait is a talking-head animation.

## Not yet demonstrated

This workspace has no NVIDIA GPU and insufficient hardware for the full-profile
FLUX/Wan models. SadTalker official source and some checkpoint bytes were obtained,
but access to required auxiliary downloads was blocked and the model was not run.
MuseTalk's GPU integration is also unverified. The full-profile configuration and
installer are included so a suitable operator machine can attempt setup and real
inference tests; none are represented as installed or passing here.

Successful real CPU inference and FFmpeg checks are not an independent aesthetic,
lip-sync, factual, or rights certification. Source ZIP does not contain the
multi-gigabyte model files or the installed Python environment. User must run setup
on the destination computer once (or transfer verified weights). The model license
terms need review for the user's intended publication/commercial use.
