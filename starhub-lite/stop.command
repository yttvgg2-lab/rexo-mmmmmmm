#!/bin/bash
pkill -f "app.py" 2>/dev/null
sleep 0.5
echo "已停止所有 app.py（如果冇反應，即係本來冇開）。"
read -r -p "按 Enter 關閉…"
