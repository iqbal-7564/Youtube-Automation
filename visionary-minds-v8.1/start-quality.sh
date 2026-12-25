#!/usr/bin/env bash
# V7 subject-focused local diffusion quality mode. No downloads at render time.
set -euo pipefail
cd "$(dirname "$0")"
py="$PWD/models/cpu/env/bin/python"
[[ -x "$py" && -f config.v6.cpu.generated.json ]] || { echo "Run python3 setup_cpu.py --profile cpu-visual --install --accept-downloads first."; exit 2; }
"$py" - <<'PY'
import json
from pathlib import Path
config=json.loads(Path("config.v6.cpu.generated.json").read_text())
config["sd15"].update(scheduler="dpm",steps=10,long_edge=384,guidance=7.0)
Path("config.v7.quality.generated.json").write_text(json.dumps(config,indent=2)+"\n")
PY
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 HF_HUB_DISABLE_IMPLICIT_TOKEN=1
exec "$py" -m studio.v5 ui --config config.v7.quality.generated.json
