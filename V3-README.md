# Visionary Minds V3 — foundation upgrade
This is a partial implementation of the approved architecture, not the complete 15-engine studio. Original pipeline modules are retained. No live APIs were called during development.

## Setup
Use Python 3.11, FFmpeg/FFprobe and `pip install -r requirements.txt`. Run `python -m unittest discover -s tests`. Configure existing GitHub secrets for Groq, Pexels, Pixabay and YouTube. Verify accounts are free-only and disable billing independently; the code cannot inspect provider billing or GitHub allowance. Set repository variable `VM_FREE_TIER_CONFIRMED=1` only after verification. Leave `VM_PUBLISH` unset for preview renders. The new workflow runs at 01:00 and 19:00 UTC, serialized, with a 20-minute job timeout. Review previews before setting `VM_PUBLISH=1` to enable automatic public uploads. Do not enable both legacy and new workflows. Legacy workflow is archived under docs, inactive.

Local preview: set the same environment variables, then run `python pipeline/main.py`. This uses network providers even in preview mode. No upload occurs unless explicitly enabled. Offline tests require no credentials. The historical log and SQLite upload reservations must be preserved. An unresolved upload reservation must be reconciled against YouTube Studio before manually clearing it; do not delete it blindly. Back up logs outside GitHub. Remove old OAuth credential files from repository history and rotate exposed credentials as appropriate.

## Implemented
- Fail-closed script generation, repeat and fact-check rejection; 35–75 word validation and actual 15–30 second duration checks.
- Topic fallback removal for normal selector, focused categories, no 45-day history cutoff, no 200-record truncation, lexical similarity checks.
- Mandatory technical checks, black fallback rejection, final FFprobe validation, no quality override.
- Disabled optional metered providers in main entry point, explicit free-tier confirmation, default no public upload, two daily upload reservations, no automatic promotional comments.
- Lifetime views correctly labeled; basic analytics request and adaptive feedback integration. Lifetime views are not comparable age-adjusted metrics.
- Serialized workflow, state persistence errors visible, preview artifact, removed bundled OAuth client secret.

## Not completed / limitations
No independent visual-semantic or claim-level verification, five-candidate script ranking, six fully distinct rendering engines, continuous voice redesign, competitor breakout model, dashboard, true semantic embeddings, fixed-age analytics, automated backups or provider billing enforcement. Existing AI fact check is not independent source verification. No live credentials or production render were tested. The local FFmpeg smoke test uses synthetic color and tone only, not a publishable video. Strict gates may reject all candidates until prompts, provider availability and actual rendering are validated. GitHub state persistence after a failed or cancelled runner is not guaranteed; reconcile uploads before retrying. The workflow timeout is not a guarantee of free GitHub usage. No claim of zero bugs or viral performance.

## Verified
Python compileall; main module import; eight offline unit tests; YAML parsing; synthetic 1080x1920 15-second H.264/AAC export and FFprobe validation. No live publishing, API requests or paid services used.
