#!/usr/bin/env bash
# Create a self-signed LAN certificate. Browsers will still show a trust warning
# until the certificate is explicitly trusted on each device.
set -euo pipefail
cd "$(dirname "$0")"
command -v openssl >/dev/null 2>&1 || { echo "需要 openssl"; exit 1; }

IP=""
if command -v ipconfig >/dev/null 2>&1; then
  IP="$(ipconfig getifaddr en0 2>/dev/null || true)"
  [ -n "$IP" ] || IP="$(ipconfig getifaddr en1 2>/dev/null || true)"
fi
if [ -z "$IP" ]; then
  IP="$(python3 - <<'PY'
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("8.8.8.8", 80))
    print(s.getsockname()[0])
except OSError:
    print("127.0.0.1")
finally:
    s.close()
PY
)"
fi

mkdir -p certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -sha256 \
  -keyout certs/key.pem -out certs/cert.pem \
  -subj "/CN=$IP" \
  -addext "subjectAltName=IP:$IP,DNS:localhost,IP:127.0.0.1" 2>/dev/null
chmod 600 certs/key.pem
chmod 644 certs/cert.pem
echo "已產生 certs/cert.pem（LAN IP: $IP）"
echo "啟動： ./start.command --https"
echo "注意：自簽憑證未被手機信任前，Safari 仍可能顯示安全警告。"
echo "如要最簡單的可信任 HTTPS，請先啟動 app，再另開終端機執行 ./tunnel.sh"
