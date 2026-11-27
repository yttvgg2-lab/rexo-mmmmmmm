#!/usr/bin/env bash
# 一鍵開臨時 HTTPS（iPhone 用麥克風必須）
set -e
cd "$(dirname "$0")"
if ! command -v cloudflared >/dev/null 2>&1; then
  echo "未裝 cloudflared。先跑："
  echo "  brew install cloudflared"
  echo "裝完再跑一次 ./tunnel.sh"
  exit 1
fi
echo "開緊暫時網址…見到 https://xxxx.trycloudflare.com 就用手機開嗰條。"
echo "（唔好閂呢個終端機；Ctrl+C 就收工）"
exec cloudflared tunnel --url http://localhost:8000
