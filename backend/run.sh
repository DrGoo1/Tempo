#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$(pwd)"
uvicorn app.main:app --host 127.0.0.1 --port 5757
