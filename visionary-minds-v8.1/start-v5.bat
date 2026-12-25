@echo off
cd /d "%~dp0"
if not exist config.v5.json (
  echo Copy config.v5.example.json to config.v5.json and configure local models.
  python -m studio.v5 ui --config config.v5.cpu.json
) else (
  python -m studio.v5 ui --config config.v5.json
)
pause
