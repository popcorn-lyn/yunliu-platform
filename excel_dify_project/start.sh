#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

PORT="${PORT:-8010}"
HOST="${HOST:-127.0.0.1}"
PYTHON_BIN="${PYTHON_BIN:-.venv/bin/python}"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Project environment was not found: $PYTHON_BIN" >&2
  echo "Run these commands in excel_dify_project first:" >&2
  echo "python -m venv .venv" >&2
  echo ".venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

echo "Starting Zhifutong service on http://${HOST}:${PORT}"
exec "$PYTHON_BIN" -m uvicorn main:app --host "$HOST" --port "$PORT"
