#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
# Accept explicit arguments; no downloads on ordinary double-click or invocation.
exec python3 setup_v5.py "$@"
