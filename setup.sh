#!/usr/bin/env bash
# One-time setup: venv + Playwright + Pillow + Chromium, then a test render.
# Safe to re-run. Prints "SETUP OK" on success; on failure, the last lines say what broke.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || { echo "SETUP FAILED: $PY not found (set PYTHON=/path/to/python3)"; exit 1; }

if [ ! -x .venv/bin/python ]; then
  echo "== creating .venv"
  "$PY" -m venv .venv || { echo "SETUP FAILED: could not create a venv (on Debian/Ubuntu: apt-get install python3-venv)"; exit 1; }
fi
VPY=.venv/bin/python

echo "== installing playwright + pillow"
"$VPY" -m pip install --quiet --upgrade pip
"$VPY" -m pip install --quiet playwright pillow

echo "== installing chromium"
# --with-deps needs root for system libraries; fall back to the browser alone.
"$VPY" -m playwright install --with-deps chromium 2>/dev/null || "$VPY" -m playwright install chromium

echo "== test render (examples/example.json)"
mkdir -p out avatars   # both git-ignored, so a fresh clone has neither
if "$VPY" make_diagram.py examples/example.json out/setup-check.png --no-dark --avatars examples/avatars >out/setup-check.log 2>&1; then
  echo "SETUP OK: rendered out/setup-check.png"
else
  tail -20 out/setup-check.log
  echo "SETUP FAILED: test render broke (full log: out/setup-check.log)."
  echo "If Chromium is missing a shared library such as libXdamage.so.1, see skill/scripts/render_png.py for a no-root fix."
  exit 1
fi
