#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
py="$PWD/models/cpu/env/bin/python"
[[ -x "$py" && -f config.v6.cpu.generated.json ]] || { echo "Finish CPU setup first."; exit 2; }
profile=$("$py" -c 'import json;print(json.load(open("models/cpu/installation.json"))["profile"])')
exec "$py" verify_v5.py --profile "$profile" --config config.v6.cpu.generated.json
