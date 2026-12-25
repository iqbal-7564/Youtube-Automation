#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
py="$PWD/models/envs/main/bin/python"
if [[ ! -x "$py" ]]; then echo "Run setup-all.sh --profile full --install --accept-downloads first."; exit 2; fi
export HF_HOME="$PWD/models/hf-cache"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
exec "$py" verify_v5.py "$@"
