#!/bin/bash
cd "$(dirname "$0")" || exit 1
echo "資料夾：$(pwd)"
PY=""
for c in /usr/local/bin/python3.11 python3.11 python3; do
  command -v "$c" >/dev/null 2>&1 && PY="$c" && break
done
if [ -z "$PY" ]; then
  echo "搵唔到 Python 3.11，去 python.org 裝。"
  read -r -p "按 Enter 關閉…"; exit 1
fi
echo "Python：$($PY --version 2>&1)"
echo "啟動中…瀏覽器會自動開 http://127.0.0.1:8000"
echo "收工：喺呢個視窗按 Control + C"
(sleep 2; open "http://127.0.0.1:8000" >/dev/null 2>&1) &
"$PY" app.py --port 8000
echo
echo "已停止。可以關窗。"
read -r -p "按 Enter 關閉…"
