#!/usr/bin/env python3
"""假 MCP server（stdio），測試用。

    python3 dev/fake_mcp.py
"""
import json
import sys

TOOLS = [
    {"name": "echo", "description": "把文字原樣傳回", "inputSchema": {
        "type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}},
    {"name": "add", "description": "兩數相加", "inputSchema": {
        "type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
        "required": ["a", "b"]}},
    {"name": "clock", "description": "回傳現在時間", "inputSchema": {"type": "object", "properties": {}}},
]


def handle(msg):
    method = msg.get("method")
    if method == "initialize":
        return {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake-mcp", "version": "0.1"}}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = msg["params"]["name"]
        args = msg["params"].get("arguments") or {}
        if name == "echo":
            return {"content": [{"type": "text", "text": str(args.get("text", ""))}]}
        if name == "add":
            return {"content": [{"type": "text", "text": str(float(args["a"]) + float(args["b"]))}]}
        if name == "clock":
            import datetime
            return {"content": [{"type": "text", "text": datetime.datetime.now().isoformat(timespec="seconds")}]}
        return {"isError": True, "content": [{"type": "text", "text": f"冇呢個工具：{name}"}]}
    return None


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        result = handle(msg)
        if "id" in msg and result is not None:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}) + "\n")
            sys.stdout.flush()
        elif "id" in msg:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                                         "error": {"code": -32601, "message": "method not found"}}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
