#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
py="$PWD/models/envs/main/bin/python"
if [[ ! -x "$py" || ! -f config.v5.generated.json ]]; then echo "Model setup has not completed. Run setup-all.sh first."; exit 2; fi
export HF_HOME="$PWD/models/hf-cache"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
exec "$py" -m studio.v5 ui --config config.v5.generated.json
