#!/usr/bin/env python3
"""假 MCP server（Streamable HTTP + SSE 回應），測試用。

    python3 dev/fake_mcp_http.py 8898
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fake_mcp import handle

SESSIONS = set()


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            msg = json.loads(self.rfile.read(n) or "{}")
        except json.JSONDecodeError:
            msg = {}
        sid = self.headers.get("Mcp-Session-Id") or "sess-1"
        if msg.get("method") == "initialize":
            SESSIONS.add(sid)
        if "id" not in msg:
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        result = handle(msg)
        body = json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}, ensure_ascii=False)
        # 故意用 SSE 回應，測試 client 的 SSE 解析
        payload = f"event: message\ndata: {body}\n\n".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Mcp-Session-Id", sid)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8898
    print(f"fake mcp http on {port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
