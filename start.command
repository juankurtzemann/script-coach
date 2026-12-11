#!/bin/bash
# Double-click to start Script Coach (macOS). Also works as: ./start.command
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8765}"

if [ ! -x .venv/bin/python ]; then
  echo "First run: installing (2-3 minutes)…"
  if command -v uv >/dev/null 2>&1; then
    uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements.txt
  else
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
  fi
fi

# natural "hear it said right" voice (Kokoro-82M, ~340 MB, downloaded once; then fully offline).
# If it can't be fetched, the app falls back to the macOS voice.
[ -f "$HOME/.cache/script-coach/kokoro/kokoro-v1.0.onnx" ] \
  || .venv/bin/python -m coach.tts --download \
  || echo "natural voice not downloaded: using the macOS voice"

# open the browser once the model is loaded and the server answers
( for _ in $(seq 1 180); do
    curl -s -o /dev/null "http://localhost:${PORT}/api/health" && break
    sleep 1
  done
  open "http://localhost:${PORT}" ) &
echo "Script Coach → http://localhost:${PORT}  (Ctrl+C to stop)"
exec .venv/bin/python -m uvicorn app.server:app --host 127.0.0.1 --port "${PORT}"
