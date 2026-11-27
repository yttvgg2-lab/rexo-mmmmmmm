#!/usr/bin/env bash
set -e
cd "$(dirname "$0")" || exit 1
exec python3 app.py --port 8000 "$@"
