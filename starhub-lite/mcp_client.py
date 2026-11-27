"""極簡 MCP（Model Context Protocol）client，只用 Python 標準庫。

支援兩種傳輸：
  - stdio：本機指令（npx、uvx、python …），用 JSON-RPC over stdin/stdout
  - http ：Streamable HTTP（POST JSON，回應可為 JSON 或 SSE），例如各家 remote MCP

每次呼叫都會開一個短連線、initialize、做完就關。對個人小工具夠用，
而且唔會喺背景養住一堆斷咗都唔知嘅子程序。
"""

import json
import os
import queue
import subprocess
import threading
import time
import urllib.error
import urllib.request

PROTOCOL_VERSION = "2024-11-05"
CLIENT_INFO = {"name": "starhub-lite", "version": "0.2"}


class MCPError(Exception):
    pass


def _parse_sse(raw):
    """把 text/event-stream 內每個 data: 之後嘅 JSON 抽出來。"""
    out = []
    for block in raw.replace("\r\n", "\n").split("\n\n"):
        data = []
        for line in block.split("\n"):
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
        if not data:
            continue
        payload = "\n".join(data).strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            out.append(json.loads(payload))
        except json.JSONDecodeError:
            continue
    return out


class _BaseSession:
    def __init__(self, timeout=25):
        self.timeout = timeout
        self.next_id = 0

    # 子類負責：_send(obj) 與 _recv(timeout) -> dict|None
    def request(self, method, params=None, timeout=None):
        timeout = timeout or self.timeout
        self.next_id += 1
        rid = self.next_id
        self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        deadline = time.time() + timeout
        while True:
            left = deadline - time.time()
            if left <= 0:
                raise MCPError(f"{method} 逾時（{timeout}s）")
            msg = self._recv(left)
            if msg is None:
                continue
            if msg.get("id") == rid:
                if "error" in msg:
                    err = msg["error"]
                    raise MCPError(err.get("message") or str(err))
                return msg.get("result") or {}
            # 伺服器主動發request（ping 之類）就禮貌回空
            if "method" in msg and "id" in msg:
                self._send({"jsonrpc": "2.0", "id": msg["id"], "result": {}})

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def initialize(self):
        res = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": CLIENT_INFO,
        })
        self.notify("notifications/initialized")
        return res

    def list_tools(self):
        res = self.request("tools/list", {})
        tools = res.get("tools") or []
        return [{
            "name": t.get("name"),
            "description": (t.get("description") or "")[:300],
            "input_schema": t.get("inputSchema") or {},
        } for t in tools if t.get("name")]

    def call_tool(self, name, arguments, timeout=90):
        res = self.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)
        text = _content_text(res)
        if res.get("isError"):
            raise MCPError(text or "工具回報錯誤")
        return text

    def close(self):
        pass


def _content_text(res):
    parts = []
    for item in res.get("content") or []:
        if item.get("type") == "text":
            parts.append(item.get("text") or "")
        elif item.get("type") == "image":
            parts.append("[圖片]")
        elif item.get("type") == "resource":
            r = item.get("resource") or {}
            parts.append(r.get("text") or f"[資源 {r.get('uri', '')}]")
        else:
            parts.append(json.dumps(item, ensure_ascii=False)[:200])
    if not parts and res.get("structuredContent") is not None:
        parts.append(json.dumps(res["structuredContent"], ensure_ascii=False))
    return "\n".join(parts).strip()


class StdioSession(_BaseSession):
    def __init__(self, command, args=None, env=None, cwd=None, timeout=25):
        super().__init__(timeout)
        if not command:
            raise MCPError("stdio 要填指令，例如 npx")
        argv = [command] + [str(a) for a in (args or [])]
        full_env = dict(os.environ)
        full_env.update(env or {})
        try:
            self.proc = subprocess.Popen(
                argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1, env=full_env, cwd=cwd,
            )
        except FileNotFoundError:
            raise MCPError(f"搵唔到指令：{command}（有冇裝？PATH 啱唔啱？）")
        except OSError as e:
            raise MCPError(f"開唔到子程序：{e}")
        self.lines = queue.Queue()
        self.stderr_tail = []
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self):
        for line in self.proc.stdout:
            self.lines.put(line)

    def _read_stderr(self):
        for line in self.proc.stderr:
            self.stderr_tail.append(line.rstrip())
            del self.stderr_tail[:-20]

    def _send(self, obj):
        if self.proc.poll() is not None:
            raise MCPError("MCP 子程序已退出：" + " / ".join(self.stderr_tail[-3:]))
        try:
            self.proc.stdin.write(json.dumps(obj) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, ValueError):
            raise MCPError("寫唔入 MCP 子程序（可能即時退出）：" + " / ".join(self.stderr_tail[-3:]))

    def _recv(self, timeout):
        try:
            line = self.lines.get(timeout=timeout)
        except queue.Empty:
            raise MCPError("等 MCP 回應逾時：" + (" / ".join(self.stderr_tail[-3:]) or "冇輸出"))
        line = line.strip()
        if not line:
            return None
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            return None  # 有啲 server 會喺 stdout 打 log，跳過

    def close(self):
        try:
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:
            try:
                self.proc.kill()
            except Exception:
                pass


class HttpSession(_BaseSession):
    def __init__(self, url, headers=None, timeout=30):
        super().__init__(timeout)
        if not (url or "").startswith(("http://", "https://")):
            raise MCPError("HTTP MCP 要填完整網址（http:// 或 https://）")
        self.url = url
        self.headers = {k: str(v) for k, v in (headers or {}).items()}
        self.session_id = None

    def _send(self, obj):
        payload = json.dumps(obj).encode()
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
        }
        if self.session_id:
            h["Mcp-Session-Id"] = self.session_id
        h.update(self.headers)
        req = urllib.request.Request(self.url, data=payload, headers=h, method="POST")
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            raise MCPError(f"HTTP {e.code}：{body}")
        except urllib.error.URLError as e:
            raise MCPError(f"連唔到：{e.reason}")
        sid = resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        raw = resp.read().decode("utf-8", "replace")
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if "text/event-stream" in ctype:
            self.pending = _parse_sse(raw)
        elif raw.strip():
            try:
                obj2 = json.loads(raw)
                self.pending = obj2 if isinstance(obj2, list) else [obj2]
            except json.JSONDecodeError:
                raise MCPError("伺服器回傳唔係 JSON：\n" + raw[:300])
        else:
            self.pending = []

    def _recv(self, timeout):
        # 短連線：發出請求後回應已經喺 self.pending 裡面
        if getattr(self, "pending", None):
            return self.pending.pop(0)
        time.sleep(min(timeout, 0.05))
        return None

    def close(self):
        pass


def open_session(cfg, timeout=25):
    """依 cfg 建一個 session（未 initialize）。cfg 來自資料庫那一行。"""
    transport = (cfg.get("transport") or "stdio").lower()
    if transport == "stdio":
        args = cfg.get("args") or []
        if isinstance(args, str):
            args = json.loads(args) if args.strip().startswith("[") else args.split()
        env = cfg.get("env") or {}
        if isinstance(env, str):
            env = json.loads(env) if env.strip().startswith("{") else {}
        return StdioSession(cfg.get("command"), args, env=env, cwd=cfg.get("cwd") or None, timeout=timeout)
    if transport in ("http", "streamable-http", "sse"):
        headers = cfg.get("headers") or {}
        if isinstance(headers, str):
            headers = json.loads(headers) if headers.strip().startswith("{") else {}
        return HttpSession(cfg.get("url"), headers=headers, timeout=timeout)
    raise MCPError(f"唔識嘅 transport：{transport}")


def list_tools(cfg, timeout=25):
    s = open_session(cfg, timeout=timeout)
    try:
        s.initialize()
        return s.list_tools()
    finally:
        s.close()


def call_tool(cfg, name, arguments, timeout=90):
    s = open_session(cfg, timeout=timeout)
    try:
        s.initialize()
        return s.call_tool(name, arguments, timeout=timeout)
    finally:
        s.close()


def probe(cfg):
    """測試用：回傳 {ok, tools|error, latency_ms}"""
    t0 = time.time()
    try:
        tools = list_tools(cfg, timeout=20)
        return {"ok": True, "tools": tools, "latency_ms": int((time.time() - t0) * 1000)}
    except MCPError as e:
        return {"ok": False, "error": str(e), "latency_ms": int((time.time() - t0) * 1000)}
    except Exception as e:  # 任何意外都要變成人話，唔好 500
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "latency_ms": int((time.time() - t0) * 1000)}
