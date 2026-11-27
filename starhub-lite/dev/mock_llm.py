#!/usr/bin/env python3
"""假的 OpenAI 相容接口，只用來本機測試（不需要真的 API Key）。

    python3 dev/mock_llm.py 8899
    LLM_API_BASE=http://127.0.0.1:8899/v1 LLM_API_KEY=x python3 app.py
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        req = json.loads(self.rfile.read(n) or "{}")
        def _text(c):
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
            return ""

        msgs_in = req.get("messages", [])
        is_vision = any(isinstance(m.get("content"), list) for m in msgs_in)
        system = "".join(_text(m.get("content", "")) for m in msgs_in if m.get("role") == "system")
        user_msgs = [_text(m.get("content", "")) for m in msgs_in if m.get("role") == "user"]
        user = user_msgs[-1] if user_msgs else ""
        streaming = bool(req.get("stream"))

        if is_vision:
            text = json.dumps({
                "scene": "用戶對住電腦打字，枱面有杯水",
                "subject_state": "專心",
                "changed_from_last": True,
                "salience": 0.55,
                "uncertain": False,
                "comment": "見你寫咗好耐，飲啖水先？",
            }, ensure_ascii=False)
        elif "記憶整理器" in system:
            import re as _re
            body = user.split("：", 1)[-1]
            chunks = [c for c in _re.split(r"[，。！？、,.!?\s]+", body) if len(c) >= 2]
            words = []
            for c in chunks:
                words += [c[i:i + 2] for i in range(len(c) - 1)]
            words = words[:12]
            text = json.dumps({
                "summary": f"使用者提到{chunks[0][:12] if chunks else '一些事'}",
                "keyword": words or ["日常"],
                "emotion": ["平靜"],
                "topic": ["閒聊"],
            }, ensure_ascii=False)
        elif req.get("max_tokens") == 16:
            text = "連線"
        elif "【工具結果】" in user:
            text = "我幫你查到喇。\n" + user.split("【工具結果】", 1)[1].strip().splitlines()[0][:120]
        elif "讀我心底話" in user:
            import re as _re
            m = _re.search(r"#(\d+)", user)
            if m:
                text = ('[[OPS_READ:{"name":"read_user_thought","args":{"message_id":%s}}]]' % m.group(1))
            else:
                text = "MISSING_MARKER"
        elif "幾點" in user or "工具" in user:
            text = "等我睇下時間。\n[[MCP:fake.clock {}]]"
        else:
            text = "嗯。\n我在聽，你慢慢說。\n[[THOUGHT:想再靠近一點。]]"

        if not streaming:
            body = json.dumps({
                "id": "mock", "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            }, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        pieces = [text[i:i + 3] for i in range(0, len(text), 3)]
        for p in pieces:
            evt = {"choices": [{"index": 0, "delta": {"content": p}}]}
            self.wfile.write(b"data: " + json.dumps(evt, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.flush()
            time.sleep(float(os.environ.get('MOCK_DELAY', '0.02')))
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8899
    print(f"mock llm on {port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
