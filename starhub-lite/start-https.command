#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -s certs/cert.pem ] || [ ! -s certs/key.pem ]; then
  ./make-cert.sh
fi
exec python3 app.py --port 8000 --https
