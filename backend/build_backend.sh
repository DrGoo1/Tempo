#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -d .venv ]]; then
  echo "[build_backend] Missing .venv. Run 'python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt' first." >&2
  exit 1
fi
source .venv/bin/activate
pyinstaller --clean --noconfirm pyinstaller.spec
