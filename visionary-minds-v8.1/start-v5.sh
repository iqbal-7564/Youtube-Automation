#!/usr/bin/env sh
cd "$(dirname "$0")"
if [ -f config.v5.json ]; then exec python3 -m studio.v5 ui --config config.v5.json; fi
exec python3 -m studio.v5 ui --config config.v5.cpu.json
