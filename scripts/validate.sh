#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python -m compileall -q app tests scripts migrations
python -m pytest -q
if command -v node >/dev/null 2>&1; then
  python scripts/check_js.py
fi
