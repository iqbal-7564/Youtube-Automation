#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
py="$PWD/models/cpu/env/bin/python"
[[ -x "$py" && -f config.v6.cpu.generated.json ]] || { echo "Run Python setup_cpu.py --profile cpu-visual --install --accept-downloads first."; exit 2; }
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
exec "$py" -m studio.v5 ui --config config.v6.cpu.generated.json
