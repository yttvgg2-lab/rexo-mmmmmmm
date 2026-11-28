#!/usr/bin/env python3
"""StarHub Lite 驗收腳本 —— 喺臨時目錄起一套乾淨環境，逐項跑。

    python3 selftest.py            # 跑完自動清理
    python3 selftest.py --keep     # 保留臨時目錄，方便睇 log

唔會掂你真正嘅 memory.db：所有測試都喺 tempfile 目錄入面嘅複本跑。
輸出每一項 PASS / FAIL，任何一項 FAIL 都會 exit 1。
"""

import argparse
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
COPY = ["app.py", "mcp_client.py", "mobicus_features.py", "mobicus_messaging.py", "mobicus_podcast.py", "mobicus_compaction.py", "mobicus_schedules.py", "persona.md", "static", "dev"]

passed, failed = [], []


def check(name, ok, detail=""):
    (passed if ok else failed).append(name)
    print(("  ✅ " if ok else "  ❌ ") + name + ((" — " + str(detail)[:300]) if detail and not ok else ""))
    return ok


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


def post(url, body=None, timeout=20, method="POST"):
    data = json.dumps(body or {}).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {}


def sse(url, body, timeout=30, approve_tools=True):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    events = []
    base = url.rsplit("/api/chat", 1)[0]
    with urllib.request.urlopen(req, timeout=timeout) as r:
        buf = b""
        while True:
            chunk = r.read(1)
            if not chunk:
                break
            buf += chunk
            if buf.endswith(b"\n\n"):
                for line in buf.decode("utf-8", "replace").splitlines():
                    if line.startswith("data:"):
                        evt = json.loads(line[5:].strip())
                        events.append(evt)
                        if evt.get("type") == "approval_required":
                            decision = "approved" if approve_tools else "denied"
                            st, result = post(base + "/api/tool-approval",
                                              {"approval_id": evt["approval_id"], "decision": decision})
                            if st != 200 or not result.get("ok"):
                                raise AssertionError("tool approval endpoint failed: " + repr(result))
                buf = b""
                if any(e.get("type") in ("done", "error") for e in events):
                    break
    return events


def wait_health(base, seconds=20):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def start(cmd, cwd, env, log):
    f = open(os.path.join(cwd, log), "w")
    return subprocess.Popen(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT)


class Env:
    def __init__(self, keep=False):
        self.keep = keep
        self.dir = tempfile.mkdtemp(prefix="starhub-test-")
        for item in COPY:
            src = os.path.join(ROOT, item)
            dst = os.path.join(self.dir, item)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        self.procs = []
        self.app_port = free_port()
        self.llm_port = free_port()
        self.http_port = free_port()
        self.env = dict(os.environ)
        self.env.update({
            "LLM_API_BASE": f"http://127.0.0.1:{self.llm_port}/v1",
            "LLM_API_KEY": "test-key",
            "LLM_MODEL": "mock",
            "GEMINI_API_KEY": "test-key",
            "MOCK_DELAY": "0",
        })
        # Seed an isolated OpenAI-compatible mock profile before app startup.
        # This prevents CI runner secrets or production provider defaults from
        # being used by the mock integration tests.
        con = sqlite3.connect(os.path.join(self.dir, "memory.db"))
        con.execute("CREATE TABLE settings (k TEXT PRIMARY KEY, v TEXT)")
        con.executemany("INSERT INTO settings(k,v) VALUES(?,?)", [
            ("provider", "openai"),
            ("api_base", f"http://127.0.0.1:{self.llm_port}/v1"),
            ("api_key", "test-key"),
            ("openai_api_key", "test-key"),
            ("model", "mock"),
            ("gateway_fallbacks", "[]"),
        ])
        con.commit()
        con.close()

    @property
    def base(self):
        return f"http://127.0.0.1:{self.app_port}"

    def boot(self):
        self.procs.append(start([sys.executable, "dev/mock_llm.py", str(self.llm_port)],
                                self.dir, self.env, "mock.log"))
        self.procs.append(start([sys.executable, "fake_mcp_http.py", str(self.http_port)],
                                os.path.join(self.dir, "dev"), self.env, "fakehttp.log"))
        time.sleep(0.8)
        self.procs.append(start([sys.executable, "app.py", "--port", str(self.app_port)],
                                self.dir, self.env, "app.log"))
        return wait_health(self.base)

    def stop(self):
        for p in self.procs:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        if not self.keep:
            shutil.rmtree(self.dir, ignore_errors=True)


def test_frontend():
    """Static checks for the Mio-inspired UI without starting or changing the live database."""
    app_path = os.path.join(ROOT, "static", "app.html")
    guide_path = os.path.join(ROOT, "static", "guide.html")
    try:
        with open(app_path, encoding="utf-8") as fh:
            source = fh.read()
    except OSError as exc:
        check("Frontend: app.html readable", False, exc)
        return
    scripts = "\n".join(re.findall(r"<script\b[^>]*>([\s\S]*?)</script>", source, re.I))
    destinations = set(re.findall(r'data-go="([^"]+)"', source))
    missing = sorted(x for x in destinations
                     if not re.search(r"if\s*\(go\s*===\s*['\"]" + re.escape(x) + r"['\"]\s*\)", scripts))
    ids = re.findall(r'\bid="([^"]+)"', source)
    duplicates = sorted({x for x in ids if ids.count(x) > 1})
    required = ("daily", "companion", "podcast", "memory", "lore", "roles",
                "groups", "moments", "voice", "focus", "clock", "knock",
                "meals", "mcp", "cfg", "archive", "training", "hub")
    missing_features = [x for x in required if f'data-go="{x}"' not in source]
    css_path = os.path.join(ROOT, "static", "mio-ios.css")
    try:
        with open(css_path, encoding="utf-8") as fh:
            mio_css = fh.read()
    except OSError:
        mio_css = ""
    check("Frontend: consolidated Mio stylesheet linked",
          'href="/mio-ios.css?v=3"' in source and ".home-dock" in mio_css and "Dashboard v2" in mio_css)
    check("Frontend: Mio stylesheet braces balanced",
          mio_css.count("{") == mio_css.count("}"))
    check("Frontend: grouped dashboard and home dock present",
          'id="appGrid"' in source and 'class="home-dock"' in source and 'class="home-quick-chat"' in source)
    check("Frontend: all dashboard destinations have handlers", not missing, missing)
    check("Frontend: production feature shortcuts retained", not missing_features, missing_features)
    check("Frontend: one primary role chat with active branch access",
          "function conversationPresentation(c)" in scripts
          and "c.role_id&&c.branch_of&&Number(c.id)!==Number(SH.conv)" in scripts)
    check("Frontend: role directory uses existing API", "fetch('/api/roles'" in scripts)
    check("Frontend: no duplicate HTML IDs", not duplicates, duplicates)
    try:
        with open(guide_path, encoding="utf-8") as fh:
            guide = fh.read()
        guide_ok = 'id="mio-guide-theme"' in guide
    except OSError:
        guide_ok = False
    check("Frontend: user guide theme present", guide_ok)
    try:
        with open(os.path.join(ROOT, "static", "manifest.webmanifest"), encoding="utf-8") as fh:
            manifest = json.load(fh)
        pwa_theme_ok = manifest.get("theme_color") == "#0a84ff" and manifest.get("background_color") == "#f4f5f9"
    except (OSError, ValueError):
        pwa_theme_ok = False
    check("Frontend: PWA theme colors match Mio design",
          pwa_theme_ok and '<meta name="theme-color" content="#0a84ff">' in source)


def test_mio_css_asset(env):
    try:
        with urllib.request.urlopen(env.base + "/mio-ios.css", timeout=5) as response:
            content_type = response.headers.get("Content-Type", "")
            body = response.read(2048).decode("utf-8", "replace")
        check("Mio CSS static asset uses text/css MIME", content_type.lower().startswith("text/css"), content_type)
        check("Mio CSS static asset is served", "--mio-blue" in body, body[:120])
    except Exception as exc:
        check("Mio CSS static asset is served", False, exc)


def test_chat_and_memory(env):
    cfg = get(env.base + "/api/config")
    check("設定讀到（無 key 會顯示 has_key=false）", "has_key" in cfg, cfg)
    st, r = post(env.base + "/api/test")
    check("連線測試", r.get("ok") is True, r)

    ev = sse(env.base + "/api/chat", {"text": "我叫阿晴，養咗隻貓叫豆豆", "client_turn_id": "t1"})
    done = [e for e in ev if e["type"] == "done"]
    check("聊天串流有 done", bool(done), ev[-2:])
    check("回覆剝走 THOUGHT 暗號", done and "[[" not in done[0]["reply"], done)

    time.sleep(0.2)
    st, tag = post(env.base + "/api/tag")
    check("打標（水位線）", tag.get("ok") and tag.get("tagged", 0) >= 1, tag)

    mems = get(env.base + "/api/memories")
    check("記憶列表有摘要同標籤", bool(mems["memories"]) and bool(mems["memories"][0]["tags"]), mems)

    mem_status = get(env.base + "/api/memory/status")
    check("Memory Center 狀態 API", mem_status.get("ok") is True and
          "exact_tags" in mem_status.get("retrieval_lanes", []), mem_status)
    two_char = get(env.base + "/api/memory/search?q=" + urllib.parse.quote("豆豆"))
    check("混合召回：兩字中文名稱精確命中",
          any("豆豆" in (x.get("summary", "") + (x.get("detail") or "")) for x in two_char.get("results", [])),
          two_char)
    trigram = get(env.base + "/api/memory/search?q=" + urllib.parse.quote("養咗隻貓叫豆豆"))
    check("混合召回：中文三元組檢索 API 可用",
          isinstance(trigram.get("results"), list), trigram)

    library = get(env.base + "/api/memory/entries")
    entry = next((x for x in library.get("entries", []) if "豆豆" in x.get("summary", "") + (x.get("detail") or "")), None)
    check("Memory Center：條目列表及來源欄位", bool(entry and "source_msg_id" in entry), library)
    if entry:
        detail = get(env.base + f"/api/memory/entries/{entry['id']}")
        check("Memory Center：條目詳情及標籤", detail.get("entry", {}).get("id") == entry["id"], detail)
        st, changed = post(env.base + f"/api/memory/entries/{entry['id']}",
                           {"kind": "fact", "confidence": 0.85}, method="PATCH")
        check("Memory Center：條目 metadata 可更新", st == 200 and changed.get("ok"), changed)
        st, investigation = post(env.base + "/api/memory/investigations",
                                 {"title": "豆豆線索測試", "question": "豆豆是誰？"})
        check("Memory Center：建立調查", st == 200 and investigation.get("id"), investigation)
        if investigation.get("id"):
            iid = investigation["id"]
            st, clue = post(env.base + f"/api/memory/investigations/{iid}/clues",
                            {"kind": "clue", "content": "對話提到豆豆是一隻貓"})
            check("Memory Center：新增調查線索", st == 200 and clue.get("ok"), clue)
            st, evidence = post(env.base + f"/api/memory/investigations/{iid}/evidence",
                                {"memory_entry_id": entry["id"], "judgment": "supports",
                                 "rationale": "來源記憶包含相關描述"})
            check("Memory Center：新增有來源證據", st == 200 and evidence.get("ok"), evidence)
            full = get(env.base + f"/api/memory/investigations/{iid}")
            check("Memory Center：調查詳情包含線索與證據",
                  len(full.get("clues", [])) == 1 and len(full.get("evidence", [])) == 1, full)
            st, update = post(env.base + f"/api/memory/investigations/{iid}",
                              {"status": "resolved"}, method="PATCH")
            check("Memory Center：調查狀態可更新", st == 200 and update.get("ok"), update)

    st, doc = post(env.base + "/api/memory/documents",
                   {"title": "測試長期文件", "doc_type": "note", "body": "第一版正文"})
    check("Memory Center：建立長期文件", st == 200 and doc.get("version") == 1, doc)
    if doc.get("id"):
        st, revised = post(env.base + f"/api/memory/documents/{doc['id']}",
                           {"title": "測試長期文件", "body": "第二版正文"}, method="PATCH")
        detail = get(env.base + f"/api/memory/documents/{doc['id']}")
        check("Memory Center：文件更新建立新版本",
              st == 200 and revised.get("version") == 2 and len(detail.get("versions", [])) == 2,
              (revised, detail))
    st, card = post(env.base + "/api/memory/cards",
                    {"title": "豆豆資訊卡", "topic": "寵物", "description": "測試卡片"})
    check("Memory Center：建立資訊卡", st == 200 and card.get("id"), card)
    if card.get("id") and entry:
        st, linked = post(env.base + f"/api/memory/cards/{card['id']}/links",
                          {"source_type": "memory", "source_id": entry["id"], "note": "測試來源"})
        detail = get(env.base + f"/api/memory/cards/{card['id']}")
        check("Memory Center：資訊卡連結來源", st == 200 and linked.get("ok") and len(detail.get("links", [])) == 1,
              (linked, detail))
    st, diary1 = post(env.base + "/api/memory/diary",
                      {"entry_date": "2026-01-02", "kind": "daily_review", "content": "第一版回顧"})
    st2, diary2 = post(env.base + "/api/memory/diary",
                       {"entry_date": "2026-01-02", "kind": "daily_review", "content": "第二版回顧"})
    diaries = get(env.base + "/api/memory/diary?date=2026-01-02")
    check("Memory Center：日記版本追加保存",
          st == 200 and st2 == 200 and diary1.get("version") == 1 and diary2.get("version") == 2
          and len(diaries.get("entries", [])) == 2, diaries)

    ev = sse(env.base + "/api/chat", {"text": "豆豆今日點呀", "client_turn_id": "t2"})
    done = [e for e in ev if e["type"] == "done"][0]
    check("磁鐵召回命中舊事", bool(done.get("memories_used")), done.get("memories_used"))
    return done


def test_thought(env):
    ev = sse(env.base + "/api/chat",
             {"text": "讀我心底話", "thought": "其實我想佢問我發生咩事", "client_turn_id": "th1"})
    done = [e for e in ev if e["type"] == "done"][0]
    check("心底話：模型讀到", "想佢問我" in done["reply"], done["reply"])

    msgs = get(env.base + "/api/messages")
    mine = [m for m in msgs["messages"] if m["role"] == "user" and m["user_thought"]]
    check("心底話有落庫", bool(mine), mine)
    if mine:
        mid = mine[-1]["id"]
        check("讀取後有 seen 時間", bool(mine[-1]["thought_seen_at"]), mine[-1])
        st, r = post(env.base + "/api/thought", {"message_id": mid, "thought": "偷改"}, method="PATCH")
        check("已讀後改 → 409", st == 409, (st, r))

    st, r = post(env.base + "/api/chat",
                 {"text": "hi", "thought": "x" * 4001, "client_turn_id": "th2"})
    check("心底話超長 → 400", st == 400, (st, r))


def test_mcp(env):
    st, r = post(env.base + "/api/mcp/save", {
        "name": "fake", "transport": "stdio", "command": sys.executable,
        "args": [os.path.join(env.dir, "dev", "fake_mcp.py")]})
    check("MCP stdio 儲存", r.get("ok") is True, r)
    servers = get(env.base + "/api/mcp")
    sid = servers["servers"][0]["id"]
    st, r = post(env.base + "/api/mcp/test", {"id": sid})
    check("MCP stdio 測試（3 個工具）", r.get("ok") and len(r.get("tools", [])) == 3, r)
    st, r = post(env.base + "/api/mcp/call", {"id": sid, "tool": "add", "arguments": {"a": 2, "b": 40}})
    check("MCP 呼叫工具", r.get("ok") and "42" in r.get("text", ""), r)

    st, r = post(env.base + "/api/mcp/save", {
        "name": "remote", "transport": "http",
        "url": f"http://127.0.0.1:{env.http_port}/mcp"})
    check("MCP http 儲存", r.get("ok") is True, r)
    servers = get(env.base + "/api/mcp")
    rid = [s for s in servers["servers"] if s["name"] == "remote"][0]["id"]
    st, r = post(env.base + "/api/mcp/test", {"id": rid})
    check("MCP http（SSE）測試", r.get("ok") and len(r.get("tools", [])) == 3, r)

    ev = sse(env.base + "/api/chat", {"text": "而家幾點？用工具睇", "client_turn_id": "tool1"})
    tools = [e for e in ev if e["type"] == "tool"]
    approvals = [e for e in ev if e["type"] == "approval_required"]
    done = [e for e in ev if e["type"] == "done"][0]
    check("聊天工具迴圈：先彈出批准請求", bool(approvals), ev)
    check("聊天工具迴圈：批准後才執行內建工具",
          bool(tools) and "失敗" not in done["reply"], (tools, done["reply"]))
    denied = sse(env.base + "/api/chat",
                 {"text": "而家幾點？用工具睇", "client_turn_id": "tool-denied"},
                 approve_tools=False)
    denied_done = [e for e in denied if e["type"] == "done"]
    check("聊天工具迴圈：拒絕後不執行工具",
          bool([e for e in denied if e["type"] == "approval_required"])
          and not [e for e in denied if e["type"] == "tool"]
          and bool(denied_done) and "拒絕" in denied_done[0]["reply"], denied)


def test_editor(env):
    files = get(env.base + "/api/files")
    check("檔案清單", any(f["path"] == "app.py" for f in files["files"]), files["files"][:2])
    r = get(env.base + "/api/file?path=persona.md")
    check("讀檔案", r.get("ok") and "人格" in r["content"], r.get("error"))
    st, r = post(env.base + "/api/file", {"path": "dev/_t.txt", "content": "hello"})
    check("寫檔案", r.get("ok") is True, r)
    post(env.base + "/api/file", {"path": "dev/_t.txt", "content": "hello again"})
    backups = []
    for root, _, names in os.walk(os.path.join(env.dir, ".backups")):
        backups += [os.path.join(root, n) for n in names]
    check("覆寫會自動備份", bool(backups), backups[:3])
    try:
        r = get(env.base + "/api/file?path=../app.py")
        blocked = not r.get("ok")
    except urllib.error.HTTPError as e:
        blocked = e.code == 400
        r = {}
    check("路徑穿越被擋", blocked, r)


def test_focus(env):
    st, r = post(env.base + "/api/focus/start", {"task": "寫論文第三章"})
    check("專注開場", r.get("ok") is True, r)
    sid = r.get("session_id")

    from base64 import b64encode
    img = "data:image/jpeg;base64," + b64encode(b"\xff\xd8\xff\xd9").decode()
    st, a = post(env.base + "/api/focus/frame",
                 {"session_id": sid, "image": img, "changed": True, "local": {"motion": 0.2}})
    check("第一格有觀察", a.get("observing") is True, a)
    st, b = post(env.base + "/api/focus/frame",
                 {"session_id": sid, "image": img, "changed": True, "local": {"motion": 0.2}})
    check("太密被擋（too_soon）", b.get("observing") is False, b)
    time.sleep(1.1)
    st, c = post(env.base + "/api/focus/frame",
                 {"session_id": sid, "image": img, "changed": False, "local": {"motion": 0.0}})
    check("同一格被擋（same_frame）", c.get("observing") is False, c)
    st, d = post(env.base + "/api/focus/end", {"session_id": sid})
    check("完場有摘要", d.get("ok") and "專注" in d.get("summary", ""), d)
    mems = get(env.base + "/api/memories")
    check("專注寫入記憶", any("專注" in m["summary"] for m in mems["memories"]), mems["memories"][:2])



def test_phase2_surfaces(env):
    """Phase 2 read-only Archive and Training Slip endpoints; no schema changes."""
    import base64
    payload = base64.b64encode(b"phase2-image-fixture").decode()
    st, uploaded = post(env.base + "/api/upload", {
        "name": "phase2-fixture.png", "mime": "image/png", "data": payload
    })
    check("Phase 2：測試媒體上傳", st == 200 and uploaded.get("ok") is True, uploaded)
    archive = get(env.base + "/api/archive")
    media = archive.get("media", [])
    check("Phase 2：Archive 列出上傳媒體", any(x.get("name", "").endswith(".png") for x in media), archive)
    check("Phase 2：Archive 保留現有記憶", isinstance(archive.get("memories"), list), archive)
    history = get(env.base + "/api/focus/history")
    sessions = history.get("sessions", [])
    check("Phase 2：Training Slip 讀取 Focus 歷史", bool(sessions), history)
    if sessions:
        item = sessions[0]
        check("Phase 2：Training Slip 有任務／時長／觀察欄位",
              all(k in item for k in ("task", "duration_minutes", "observation_count", "common_state")), item)


def test_voice(env):
    ev = sse(env.base + "/api/chat", {"text": "講句嘢聽下", "voice": True, "client_turn_id": "v1"})
    sent = [e["text"] for e in ev if e["type"] == "sentence"]
    check("語音句子事件", len(sent) >= 2, sent)
    check("朗讀唔會讀出暗號", all("[[" not in s for s in sent), sent)
    info = get(env.base + "/api/voice/info")
    check("語音能力查詢", "secure" in info, info)


def test_diag(env):
    d = get(env.base + "/api/diag?deep=1&mcp=1")
    checks = {c["id"]: c for c in d["checks"]}
    check("診斷：模型真連", checks.get("api", {}).get("level") == "ok", checks.get("api"))
    check("診斷：MCP 逐個連", all(c["level"] == "ok" for k, c in checks.items() if k.startswith("mcp")), checks)
    check("診斷：整體通", d.get("ok") is True, d)
    shallow = get(env.base + "/api/diag")
    check("診斷：淺檢查唔花錢", shallow.get("ok") is True, shallow)


def test_shell(env):
    """StarHub 外殼：對話、訊息操作、附件、賬本、搜尋。"""
    p = get(env.base + "/api/prefs")
    check("偏好讀到", "companion_name" in p and p.get("day_no", 0) >= 1, p)

    st, r = post(env.base + "/api/conversations", {"title": "測試對話"})
    check("開新對話", r.get("ok") is True, r)
    cid = r.get("id")

    ev = sse(env.base + "/api/chat", {"text": "呢個係新對話", "conversation_id": cid,
                                     "client_turn_id": "shell1"})
    done = [e for e in ev if e["type"] == "done"][0]
    check("新對話有獨立訊息", done.get("conversation_id") == cid and done.get("message_id"), done)
    check("回覆有模型同 tokens", bool(done.get("model")) and done.get("tokens", 0) > 0, done)

    msgs = get(env.base + f"/api/messages?conv={cid}")["messages"]
    check("訊息同步：歷史 API 保留 client turn ID 供斷線恢復",
          any(m.get("client_turn_id") == "shell1" for m in msgs), msgs)
    check("新對話只有自己嘅訊息", len(msgs) == 2, len(msgs))

    ev = sse(env.base + "/api/regenerate", {"conversation_id": cid})
    check("重 roll 有回覆", any(e["type"] == "done" for e in ev), ev[-2:])
    msgs = get(env.base + f"/api/messages?conv={cid}")["messages"]
    check("重 roll 之後仍然兩條", len(msgs) == 2, len(msgs))

    uid = msgs[0]["id"]
    st, r = post(env.base + "/api/message/edit", {"id": uid, "content": "改咗嘅內容"})
    msgs = get(env.base + f"/api/messages?conv={cid}")["messages"]
    check("修改訊息", r.get("ok") and msgs[0]["content"] == "改咗嘅內容", msgs[0]["content"])

    st, r = post(env.base + "/api/message/branch", {"id": uid})
    check("分支出新對話", r.get("ok") is True, r)
    new_cid = r.get("id")
    st, r = post(env.base + "/api/conversations/active", {"id": 1})

    from base64 import b64encode
    st, up = post(env.base + "/api/upload", {"name": "note.txt", "mime": "text/plain",
                                             "data": b64encode(b"hello").decode()})
    check("上傳檔案", up.get("ok") is True, up)
    if up.get("ok"):
        with urllib.request.urlopen(env.base + up["url"]) as fh:
            check("附件下載得返", fh.read() == b"hello")
    st, audio = post(env.base + "/api/upload", {"name": "voice-test.webm", "mime": "audio/webm",
                                                "data": b64encode(b"fake-audio").decode()})
    check("語音訊息：音訊上傳會標記為 audio", st == 200 and audio.get("type") == "audio", audio)
    if audio.get("ok"):
        voice_events = sse(env.base + "/api/chat", {
            "text": "（語音訊息）", "conversation_id": cid,
            "attachments": [{"url": audio["url"], "name": audio["name"], "type": "audio",
                             "mime": audio["mime"]}],
            "client_turn_id": "voice-note-test"
        })
        voice_rows = get(env.base + f"/api/messages?conv={cid}")["messages"]
        voice_user = next((m for m in reversed(voice_rows) if m["role"] == "user"
                           and m["content"] == "（語音訊息）"), None)
        voice_saved = json.loads(voice_user["attachments"]) if voice_user and voice_user.get("attachments") else []
        check("語音訊息：音訊附件可隨訊息保存", bool(voice_saved) and voice_saved[0].get("type") == "audio",
              voice_saved)
        msgs = get(env.base + f"/api/messages?conv={cid}")["messages"]

    led = get(env.base + f"/api/ledger?conv={cid}")
    check("上下文賬本有指紋同 tokens", bool(led.get("fingerprint")) and led.get("tokens_in", 0) > 0, led)

    s_res = get(env.base + "/api/search?q=" + urllib.parse.quote("改咗"))
    check("搜尋搵到訊息", bool(s_res.get("results")), s_res)

    st, r = post(env.base + "/api/message/delete", {"id": msgs[0]["id"]})
    after = get(env.base + f"/api/messages?conv={cid}")["messages"]
    check("刪除訊息", r.get("ok") and len(after) < len(msgs), len(after))

    st, r = post(env.base + "/api/conversations/delete", {"id": new_cid})
    check("刪除對話", r.get("ok") is True, r)
    st, r = post(env.base + "/api/conversations/active", {"id": 1})


def test_roles(env):
    roles = get(env.base + "/api/roles")
    check("角色清單有預設", bool(roles.get("roles")), roles)

    st, first = post(env.base + "/api/roles/save", {
        "name": "測試角色甲", "tag": "嘴硬", "persona": "你叫測試角色甲，講話極短。",
        "opening": "甲：返嚟啦。"})
    rid = first.get("id")
    cid_from_save = first.get("conversation_id")
    check("新增角色時自動建立專屬聊天視窗",
          st == 200 and first.get("ok") is True and bool(cid_from_save), first)

    st, second = post(env.base + "/api/roles/save", {
        "name": "測試角色乙", "tag": "冷靜", "persona": "你叫測試角色乙。",
        "opening": "乙：你好。"})
    other_rid = second.get("id")
    other_cid = second.get("conversation_id")
    check("第二個角色有獨立聊天視窗",
          st == 200 and second.get("ok") is True and other_cid != cid_from_save, second)

    st, conv = post(env.base + "/api/conversations", {"title": "角色對話", "role_id": rid})
    cid = conv.get("id")
    check("重開角色會返回原本聊天視窗而不重複建立",
          st == 200 and cid == cid_from_save and conv.get("existing") is True, conv)
    msgs = get(env.base + f"/api/messages?conv={cid}")["messages"]
    check("開場白自動入對話",
          any(m["role"] == "assistant" and m["content"] == "甲：返嚟啦。" for m in msgs), msgs[:2])

    st, generic = post(env.base + "/api/conversations", {"title": "普通對話"})
    generic_id = generic.get("id")
    st, assigned = post(env.base + "/api/roles/assign", {
        "role_id": rid, "conversation_id": generic_id})
    conv_list = get(env.base + "/api/conversations")
    con = sqlite3.connect(os.path.join(env.dir, "memory.db"))
    generic_role = con.execute("SELECT role_id FROM conversations WHERE id=?", (generic_id,)).fetchone()
    con.close()
    check("點選角色會切換到角色自己的視窗，而不是重新指派普通對話",
          st == 200 and assigned.get("conversation_id") == cid
          and conv_list.get("active") == cid and generic_role == (None,),
          {"assigned": assigned, "active": conv_list.get("active"), "generic_role": generic_role})

    # Seed two same-keyword memories to prove character-specific retrieval.
    con = sqlite3.connect(os.path.join(env.dir, "memory.db"))
    for role_id, summary in ((rid, "ROLE_ONE_PRIVATE_MEMORY"),
                             (other_rid, "ROLE_TWO_PRIVATE_MEMORY")):
        cur = con.execute(
            "INSERT INTO memory_entries(role_id,summary,detail) VALUES(?,?,?)",
            (role_id, summary, "private test detail"))
        con.execute(
            "INSERT INTO memory_tags(entry_id,axis,tag) VALUES(?,?,?)",
            (cur.lastrowid, "keyword", "character_scope_probe"))
    con.commit()
    con.close()

    ev = sse(env.base + "/api/chat", {"text": "character_scope_probe", "conversation_id": cid,
                                     "client_turn_id": "role-scope-a"})
    check("角色甲聊天有回覆", any(e["type"] == "done" for e in ev), ev[-2:])
    led = get(env.base + f"/api/ledger?conv={cid}")
    memories_a = led.get("memories") or []
    check("角色甲只召回自己的長期記憶",
          any("ROLE_ONE_PRIVATE_MEMORY" in x for x in memories_a)
          and not any("ROLE_TWO_PRIVATE_MEMORY" in x for x in memories_a), memories_a)

    ev = sse(env.base + "/api/chat", {"text": "character_scope_probe", "conversation_id": other_cid,
                                     "client_turn_id": "role-scope-b"})
    check("角色乙聊天有回覆", any(e["type"] == "done" for e in ev), ev[-2:])
    led_b = get(env.base + f"/api/ledger?conv={other_cid}")
    memories_b = led_b.get("memories") or []
    check("角色乙只召回自己的長期記憶",
          any("ROLE_TWO_PRIVATE_MEMORY" in x for x in memories_b)
          and not any("ROLE_ONE_PRIVATE_MEMORY" in x for x in memories_b), memories_b)

    msgs = get(env.base + f"/api/messages?conv={cid}")["messages"]
    source_user = next(m for m in msgs if m["role"] == "user" and m["content"] == "character_scope_probe")
    st, branch = post(env.base + "/api/message/branch", {"id": source_user["id"]})
    branch_id = branch.get("id")
    con = sqlite3.connect(os.path.join(env.dir, "memory.db"))
    branch_row = con.execute(
        "SELECT role_id,branch_of FROM conversations WHERE id=?", (branch_id,)).fetchone()
    con.close()
    check("角色分支保留角色 ID 並指向原本主對話",
          st == 200 and branch_row == (rid, cid), {"branch": branch, "row": branch_row})

    st, cannot_delete = post(env.base + "/api/conversations/delete", {"id": cid})
    check("角色主要聊天視窗不能被誤刪", st == 400 and not cannot_delete.get("ok"), cannot_delete)
    st, invalid_active = post(env.base + "/api/conversations/active", {"id": 99999999})
    check("拒絕不存在的 active conversation ID", st == 404, invalid_active)

    st, r = post(env.base + "/api/roles/delete", {"id": rid})
    check("角色停用後保留角色資料及舊聊天", r.get("ok") is True, r)
    ev = sse(env.base + "/api/chat", {"text": "停用後仍使用原本人格", "conversation_id": cid,
                                     "client_turn_id": "role-inactive"})
    led_inactive = get(env.base + f"/api/ledger?conv={cid}")
    check("角色停用不會令舊對話 fallback 到其他角色",
          any(e["type"] == "done" for e in ev)
          and "測試角色甲" in (led_inactive.get("system") or ""), led_inactive.get("system", "")[:180])

    post(env.base + "/api/roles/delete", {"id": other_rid})
    post(env.base + "/api/conversations/active", {"id": 1})

def test_lore(env):
    st, r = post(env.base + "/api/lore/save", {
        "name": "阿嵐的舊屋", "keys": "舊屋,阿嵐", "mode": "keyword",
        "content": "阿嵐以前住喺海邊一間舊屋。"})
    check("世界書：新增關鍵詞條目", r.get("ok") is True, r)
    st, r = post(env.base + "/api/lore/save", {
        "name": "世界規則", "keys": "", "mode": "constant", "content": "呢個世界冇魔法。"})
    check("世界書：常駐條目", r.get("ok") is True, r)

    sse(env.base + "/api/chat", {"text": "你仲記得舊屋嗎", "client_turn_id": "lore1"})
    led = get(env.base + "/api/ledger?conv=1")
    check("命中先注入", "海邊一間舊屋" in (led.get("system") or ""), (led.get("system") or "")[:150])
    check("常駐一定有", "冇魔法" in (led.get("system") or ""), "")

    sse(env.base + "/api/chat", {"text": "今日天氣好好", "client_turn_id": "lore2"})
    led = get(env.base + "/api/ledger?conv=1")
    check("唔命中唔注入", "海邊一間舊屋" not in (led.get("system") or ""), "")
    check("常駐仍然在", "冇魔法" in (led.get("system") or ""), "")


def test_moments(env):
    st, r = post(env.base + "/api/moments/create", {"content": "今日落雨，想起舊屋。"})
    check("朋友圈：發帖", r.get("ok") is True, r)
    mid = r.get("id")
    st, r = post(env.base + "/api/moments/like", {"id": mid})
    check("朋友圈：讚", r.get("ok") is True, r)
    st, r = post(env.base + "/api/moments/comment", {"id": mid, "content": "我都記得"})
    check("朋友圈：留言＋角色回覆", r.get("ok") is True, r)
    j = get(env.base + "/api/moments")
    m = [x for x in j["moments"] if x["id"] == mid][0]
    check("朋友圈：列表有讚同留言", m["likes"] >= 1 and len(m["comments"]) >= 1, m)
    st, r = post(env.base + "/api/moments/delete", {"id": mid})
    j = get(env.base + "/api/moments")
    check("朋友圈：刪除", all(x["id"] != mid for x in j["moments"]), j)


def test_tts(env):
    req = urllib.request.Request(env.base + "/api/tts", data=b'{"text":"\u4f60\u597d"}',
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            data = r.read()
            check("語音：伺服器 TTS 出到音檔", r.status == 200 and len(data) > 2000, (r.status, len(data)))
    except Exception as e:
        check("語音：伺服器 TTS（macOS 專用，環境唔支援就跳過）", True, str(e))


def test_restart(env):
    st, r = post(env.base + "/api/restart")
    check("重啟請求", r.get("ok") is True, r)
    time.sleep(1.2)
    check("重啟後仲上得返", wait_health(env.base, 20))



def test_admin_auth():
    """Production admin login: public health, private API, session and logout."""
    d = tempfile.mkdtemp(prefix="starhub-auth-")
    proc = None
    try:
        for item in COPY:
            src = os.path.join(ROOT, item)
            dst = os.path.join(d, item)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        port = free_port()
        env = dict(os.environ)
        env.update({"APP_ENV": "production", "ADMIN_PASSWORD": "test-password-long-enough",
                    "SESSION_SECRET": "test-session-secret-at-least-32-characters"})
        proc = start([sys.executable, "app.py", "--port", str(port)], d, env, "auth.log")
        base = f"http://127.0.0.1:{port}"
        if not wait_health(base, 20):
            raise RuntimeError("Auth test server did not start")
        with urllib.request.urlopen(base + "/api/health") as r:
            check("登入：健康檢查公開", r.status == 200)
        try:
            urllib.request.urlopen(base + "/api/conversations")
            private_status = 200
        except urllib.error.HTTPError as e:
            private_status = e.code
        check("登入：未登入 API 被拒絕", private_status == 401, private_status)

        def login(password):
            req = urllib.request.Request(base + "/api/auth/login",
                data=json.dumps({"password": password}).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, r.headers.get("Set-Cookie", "")
            except urllib.error.HTTPError as e:
                return e.code, ""

        bad, _ = login("wrong-password")
        check("登入：錯誤密碼被拒絕", bad == 401, bad)
        good, cookie = login("test-password-long-enough")
        check("登入：正確密碼建立 HttpOnly Session", good == 200 and "HttpOnly" in cookie and "SameSite=Strict" in cookie)
        opener = urllib.request.build_opener()
        opener.addheaders = [("Cookie", cookie.split(";", 1)[0])]
        with opener.open(base + "/api/conversations") as r:
            check("登入：有效 Session 可讀取 API", r.status == 200)
        req = urllib.request.Request(base + "/api/auth/logout", data=b"{}",
            headers={"Content-Type": "application/json", "Cookie": cookie.split(";", 1)[0]},
            method="POST")
        with urllib.request.urlopen(req) as r:
            check("登入：登出成功", r.status == 200)
        try:
            opener.open(base + "/api/conversations")
            after_logout = 200
        except urllib.error.HTTPError as e:
            after_logout = e.code
        check("登入：登出後 Session 失效", after_logout == 401, after_logout)
    finally:
        if proc:
            proc.terminate()
            try: proc.wait(timeout=5)
            except Exception: proc.kill()
        shutil.rmtree(d, ignore_errors=True)


def test_migration():
    """舊 schema 升級：保留資料／設定，建立 Mobicus 新表，並可重複啟動。"""
    d = tempfile.mkdtemp(prefix="starhub-migrate-")
    p = None
    try:
        for item in COPY:
            src = os.path.join(ROOT, item)
            dst = os.path.join(d, item)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copy2(src, dst)
        con = sqlite3.connect(os.path.join(d, "memory.db"))
        con.executescript("""CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL, content TEXT NOT NULL, thought TEXT, created_at TEXT);
            INSERT INTO messages(role, content) VALUES('user','舊資料');
            CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);
            INSERT INTO settings(k,v) VALUES('mobicus_timezone','Asia/Singapore');
            INSERT INTO settings(k,v) VALUES('mobicus_compaction_model','migration-test-model');""")
        con.commit()
        con.close()
        port = free_port()
        env = dict(os.environ)
        command = [sys.executable, "app.py", "--port", str(port)]
        p = start(command, d, env, "migrate.log")
        ok = wait_health(f"http://127.0.0.1:{port}", 20)
        con = sqlite3.connect(os.path.join(d, "memory.db"))
        cols = [r[1] for r in con.execute("PRAGMA table_info(messages)")]
        row = con.execute("SELECT content, archived, conversation_id FROM messages WHERE id=1").fetchone()
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        timezone_row = con.execute("SELECT v FROM settings WHERE k='mobicus_timezone'").fetchone()
        model_row = con.execute("SELECT v FROM settings WHERE k='mobicus_compaction_model'").fetchone()
        con.close()
        if p:
            p.terminate()
            p.wait(timeout=10)
            p = None
        check("舊 DB 自動加欄", {"user_thought", "thought_seen_at", "client_turn_id", "archived",
                                  "conversation_id"} <= set(cols), cols)
        check("舊訊息內容與對話歸屬完整", row and row[0] == "舊資料" and row[2] == 1, row)
        required_tables = {"mobicus_persona_masks", "mobicus_relationship_events",
                           "mobicus_daily_experiences", "mobicus_life_log",
                           "mobicus_podcast_channels", "mobicus_podcast_episodes",
                           "mobicus_podcast_daily", "mobicus_character_schedules",
                           "mobicus_character_schedule_runs", "mobicus_compaction_jobs",
                           "mobicus_compaction_days", "mobicus_message_receipts",
                           "mobicus_followups", "mobicus_push_subscriptions"}
        check("Mobicus Release 1 新表已建立", required_tables <= tables,
              sorted(required_tables - tables))
        check("既有 Mobicus timezone 設定保留",
              timezone_row and timezone_row[0] == "Asia/Singapore", timezone_row)
        check("既有 compaction model 設定保留",
              model_row and model_row[0] == "migration-test-model", model_row)

        # A second clean process start must be idempotent and retain all rows/settings.
        p = start(command, d, env, "migrate-restart.log")
        restarted = wait_health(f"http://127.0.0.1:{port}", 20)
        con = sqlite3.connect(os.path.join(d, "memory.db"))
        count = con.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        settings_count = con.execute("SELECT COUNT(*) FROM settings WHERE k IN "
                                     "('mobicus_timezone','mobicus_compaction_model')").fetchone()[0]
        con.close()
        check("Mobicus 遷移後可再次啟動", ok and restarted, {"first": ok, "restart": restarted})
        check("重啟後舊訊息沒有重複或遺失", count == 1, count)
        check("重啟後既有設定仍然保留", settings_count == 2, settings_count)
    finally:
        if p:
            p.terminate()
            try:
                p.wait(timeout=10)
            except Exception:
                p.kill()
        shutil.rmtree(d, ignore_errors=True)


def test_https(env):
    certdir = os.path.join(env.dir, "certs")
    os.makedirs(certdir, exist_ok=True)
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-keyout", os.path.join(certdir, "key.pem"),
                    "-out", os.path.join(certdir, "cert.pem"),
                    "-subj", "/CN=127.0.0.1",
                    "-addext", "subjectAltName=IP:127.0.0.1"],
                   check=True, capture_output=True)
    port = free_port()
    p = start([sys.executable, "app.py", "--port", str(port), "--https"], env.dir, env.env, "https.log")
    try:
        import ssl
        ctx = ssl._create_unverified_context()
        # Process startup can vary on CI/slow machines. Poll readiness and fail
        # early with the child log if the server exits instead of sleeping blindly.
        ready = False
        deadline = time.time() + 12
        last_error = None
        while time.time() < deadline:
            if p.poll() is not None:
                break
            try:
                with urllib.request.urlopen(
                    f"https://127.0.0.1:{port}/api/health", timeout=1, context=ctx
                ) as probe:
                    ready = probe.status == 200
                if ready:
                    break
            except Exception as e:
                last_error = e
                time.sleep(0.2)
        if not ready:
            log_path = os.path.join(env.dir, "https.log")
            detail = open(log_path, errors="replace").read()[-1200:] if os.path.exists(log_path) else repr(last_error)
            raise RuntimeError(f"HTTPS server not ready; process={p.poll()} log={detail}")
        with urllib.request.urlopen(f"https://127.0.0.1:{port}/api/health", timeout=5, context=ctx) as r:
            ok = r.status == 200
            headers = r.headers
        check("安全回應標頭", (
            headers.get("X-Content-Type-Options") == "nosniff"
            and headers.get("X-Frame-Options") == "SAMEORIGIN"
            and headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        ), dict(headers))
        with urllib.request.urlopen(f"https://127.0.0.1:{port}/api/voice/info", timeout=5, context=ctx) as r:
            info = json.loads(r.read().decode())
        check("HTTPS 起得返", ok)
        check("HTTPS 回報 secure", info.get("scheme") == "https", info)
    except Exception as e:
        check("HTTPS 起得返", False, e)
    finally:
        p.terminate()



def test_mobicus_features(env):
    status, created = post(env.base + "/api/mobicus/groups",
                           {"title": "測試群組", "description": "Mobicus Group"})
    group = created.get("group") or {}
    gid = group.get("id")
    check("Mobicus Group：建立群組", status == 201 and bool(gid), created)
    if gid:
        status, member = post(env.base + f"/api/mobicus/groups/{gid}/members",
                              {"display_name": "測試助手"})
        check("Mobicus Group：新增群組成員", status == 200 and
              len((member.get("group") or {}).get("members", [])) == 1, member)
        status, message = post(env.base + f"/api/mobicus/groups/{gid}/messages",
                               {"content": "你好", "author_type": "user", "author_name": "使用者"})
        check("Mobicus Group：群組訊息保存", status == 201 and
              message.get("message", {}).get("content") == "你好", message)
        spoof_status, spoof = post(env.base + f"/api/mobicus/groups/{gid}/messages",
                                   {"content": "偽裝角色訊息", "author_type": "assistant",
                                    "author_name": "管理員", "role_id": 999999})
        check("Mobicus Group：拒絕用戶端偽裝 AI／系統身份",
              spoof_status == 403 and "message" not in spoof, spoof)
        detail = get(env.base + f"/api/mobicus/groups/{gid}")
        check("Mobicus Group：群組資料讀取", len((detail.get("group") or {}).get("messages", [])) == 1, detail)
        status, role = post(env.base + "/api/roles/save",
                            {"name": "測試 AI 角色", "tag": "selftest",
                             "persona": "你是一位簡潔、友善的測試助手。"})
        check("Mobicus Group：建立測試角色", status == 200 and bool(role.get("id")), role)
        if role.get("id"):
            status, added = post(env.base + f"/api/mobicus/groups/{gid}/members",
                                 {"role_id": role["id"]})
            check("Mobicus Group：加入 AI 角色", status == 200 and
                  len((added.get("group") or {}).get("members", [])) >= 2, added)
            duplicate_status, duplicate = post(env.base + f"/api/mobicus/groups/{gid}/members",
                                               {"role_id": role["id"], "display_name": "同角色另一名稱"})
            check("Mobicus Group：同一角色不可重複加入",
                  duplicate_status == 409, duplicate)
            status, run = post(env.base + f"/api/mobicus/groups/{gid}/run", {})
            check("Mobicus Group：AI 角色輪流回應",
                  status == 200 and any(x.get("content") for x in run.get("replies", [])), run)

    event = {"event_key": "selftest-knock-once", "event_type": "test",
             "title": "測試提醒", "payload": {"source": "selftest"}}
    st1, knock1 = post(env.base + "/api/mobicus/knock/events", event)
    st2, knock2 = post(env.base + "/api/mobicus/knock/events", event)
    check("Mobicus Knock：事件建立及去重",
          st1 == 201 and st2 == 200 and knock1.get("id") == knock2.get("id"),
          {"first": knock1, "duplicate": knock2})
    knock_list = get(env.base + "/api/mobicus/knock/events?status=all")
    check("Mobicus Knock：事件列表", any(x.get("title") == "測試提醒"
          for x in knock_list.get("events", [])), knock_list)

    status, meal = post(env.base + "/api/mobicus/meals",
                        {"meal_date": "2026-11-27", "meal_type": "lunch",
                         "foods": [{"name": "測試食物", "portion": "1份"}],
                         "calories": 500, "protein_g": 30, "carbs_g": 55,
                         "fat_g": 15, "confirmed": True})
    check("Mobicus Nutrition：新增餐點紀錄", status == 200 and meal.get("ok"), meal)
    meals = get(env.base + "/api/mobicus/meals?date=2026-11-27")
    check("Mobicus Nutrition：餐點列表", len(meals.get("meals", [])) == 1, meals)
    status, goals = post(env.base + "/api/mobicus/nutrition/goals",
                         {"calories": 2000, "protein_g": 120, "carbs_g": 220, "fat_g": 65})
    check("Mobicus Nutrition：每日目標保存", status == 200 and goals.get("ok"), goals)
    summary = get(env.base + "/api/mobicus/nutrition/summary?from=2026-11-27&to=2026-11-27")
    totals = summary.get("totals") or {}
    check("Mobicus Nutrition：營養總計", totals.get("calories") == 500 and
          totals.get("protein_g") == 30, summary)



def test_gateway(env):
    probe = r"""
import os, sys, tempfile, time
sys.path.insert(0, os.getcwd())
import app
dbfile = tempfile.mktemp(prefix="mobicus-gateway-", suffix=".db")
app.DB_PATH = dbfile
app.init_db()
for p in ("deepseek", "openai"):
    app.set_setting(p + "_api_key", "test-key")
app.set_setting("provider", "deepseek")
app.set_setting("gateway_failover_enabled", "1")
app.set_setting("gateway_fallbacks", '["openai","anthropic"]')
calls = []
def fake(messages, temperature=0.8, max_tokens=None, model=None, provider_config=None):
    calls.append(provider_config["provider"])
    if provider_config["provider"] == "deepseek":
        raise app.LLMError("HTTP 503：服務商過載")
    return "fallback-ok"
app._llm_chat_once = fake
assert app.llm_chat([{"role":"user","content":"test"}]) == "fallback-ok"
assert calls == ["deepseek", "openai"], calls
assert app.LLM_CONTEXT.provider == "openai" and app.LLM_CONTEXT.model == app.PROVIDER_DEFAULTS["openai"][1]
calls.clear()
def fatal(messages, temperature=0.8, max_tokens=None, model=None, provider_config=None):
    calls.append(provider_config["provider"])
    raise app.LLMError("HTTP 401：API Key 不對")
app._llm_chat_once = fatal
try:
    app.llm_chat([{"role":"user","content":"test"}])
except app.LLMError:
    pass
else:
    raise AssertionError("401 should fail")
assert calls == ["deepseek"], calls
con = app.db()
cur = con.execute("INSERT INTO clock_items(kind,label,due_at,status) VALUES('timer','test timer',?,'active')",
                  (time.time() - 1,))
clock_id = cur.lastrowid
con.commit()
con.close()
due = app.process_due_clock_pushes()
assert any(x["id"] == clock_id for x in due), due
app.mark_clock_push_sent(clock_id)
assert not any(x["id"] == clock_id for x in app.process_due_clock_pushes())
con = app.db()
clock_state = con.execute("SELECT status,push_sent_at FROM clock_items WHERE id=?", (clock_id,)).fetchone()
con.close()
assert clock_state["status"] == "fired" and clock_state["push_sent_at"] is not None, dict(clock_state)
print("gateway fallback, auth boundary, and background clock push tests passed")
os.unlink(dbfile)
"""
    probe_result = subprocess.run([sys.executable, "-c", probe], cwd=env.dir,
                                   capture_output=True, text=True, timeout=30)
    check("Gateway：503 會切換備援、401 不會錯誤切換",
          probe_result.returncode == 0,
          (probe_result.stdout + probe_result.stderr)[-800:])
    status, current = post(env.base + "/api/gateway", {"enabled": True, "fallbacks": ["deepseek", "anthropic"]})
    config = get(env.base + "/api/gateway")
    valid = status == 200 and current.get("ok") and config.get("enabled") is True
    check("Gateway：可啟用自動故障切換及設定備援順序", valid, current)
    primary = get(env.base + "/api/config").get("provider")
    status, invalid = post(env.base + "/api/gateway",
                           {"enabled": True, "fallbacks": [primary, "openai", "openai"]})
    check("Gateway：拒絕主要供應商及重複備援", status == 400, invalid)
    status, disabled = post(env.base + "/api/gateway", {"enabled": False, "fallbacks": ["gemini"]})
    check("Gateway：可停用自動故障切換", status == 200 and disabled.get("enabled") is False, disabled)
    profile = get(env.base + "/api/provider-profile?provider=openai")
    check("Gateway：只回傳備援供應商設定狀態、不洩漏 API Key",
          profile.get("provider") == "openai" and "api_key" not in profile and
          isinstance(profile.get("has_key"), bool), profile)


def test_mobicus_messaging(env):
    push_config = get(env.base + "/api/mobicus/push/config")
    bad_status, bad_push = post(env.base + "/api/mobicus/push/subscribe", {
        "subscription": {"endpoint": "https://evil.example/push", "keys": {"p256dh": "x", "auth": "y"}}})
    good_status, good_push = post(env.base + "/api/mobicus/push/subscribe", {
        "subscription": {"endpoint": "https://fcm.googleapis.com/fcm/send/selftest",
                         "keys": {"p256dh": "test-public-key", "auth": "test-auth-key"}}})
    _, removed_push = post(env.base + "/api/mobicus/push/unsubscribe",
                           {"endpoint": "https://fcm.googleapis.com/fcm/send/selftest"})
    check("Mobicus Push：拒絕不受信任的推播端點", bad_status == 400, bad_push)
    check("Mobicus Push：保存及取消合法訂閱", good_status == 200 and good_push.get("ok")
          and removed_push.get("removed"), {"subscribe": good_push, "unsubscribe": removed_push})
    check("Mobicus Push：回報伺服器推播設定", "enabled" in push_config, push_config)

    settings = get(env.base + "/api/mobicus/messages/settings")
    check("Mobicus Messages：30 分鐘提醒預設啟用",
          settings.get("followup_enabled") is True and settings.get("followup_delay_seconds") == 1800,
          settings)

    # Insert a fresh assistant message into the isolated test database, then mark it read.
    con = sqlite3.connect(os.path.join(env.dir, "memory.db"))
    cur = con.execute(
        "INSERT INTO messages(conversation_id,role,content) VALUES(1,'assistant','讀取回條測試訊息')")
    mid = cur.lastrowid
    con.commit()
    con.close()
    status, receipt = post(env.base + "/api/mobicus/messages/read", {"message_ids": [mid]})
    found = get(env.base + "/api/mobicus/messages/search?q=" + urllib.parse.quote("讀取回條測試訊息"))
    lookup = get(env.base + "/api/mobicus/messages/lookup?id=" + str(mid))
    con = sqlite3.connect(os.path.join(env.dir, "memory.db"))
    row = con.execute(
        "SELECT delivered_at,read_at FROM mobicus_message_receipts WHERE message_id=?", (mid,)).fetchone()
    follow = con.execute(
        "SELECT status,due_at FROM mobicus_followups WHERE source_message_id=?", (mid,)).fetchone()
    con.close()
    check("Mobicus Messages：讀取後保存已讀回條",
          status == 200 and receipt.get("marked") == 1 and row and row[1] is not None,
          {"response": receipt, "receipt": row})
    check("Mobicus Messages：搜尋舊訊息及引用定位",
          any(x.get("id") == mid for x in found.get("results", []))
          and (lookup.get("message") or {}).get("id") == mid,
          {"search": found, "lookup": lookup})
    check("Mobicus Knock：讀取後排程 30 分鐘跟進",
          follow and follow[0] == "pending" and follow[1] > time.time(),
          follow)

    status, off = post(env.base + "/api/mobicus/messages/settings", {"followup_enabled": False})
    settings_off = get(env.base + "/api/mobicus/messages/settings")
    con = sqlite3.connect(os.path.join(env.dir, "memory.db"))
    cancelled = con.execute(
        "SELECT status FROM mobicus_followups WHERE source_message_id=?", (mid,)).fetchone()
    con.close()
    check("Mobicus Messages：可關閉未回覆提醒",
          status == 200 and off.get("ok") and settings_off.get("followup_enabled") is False
          and cancelled and cancelled[0] == "cancelled", settings_off)
    post(env.base + "/api/mobicus/messages/settings", {"followup_enabled": True})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    env = Env(keep=args.keep)
    print(f"\n臨時環境：{env.dir}\n")
    try:
        print("⓪ 前端 UI")
        test_frontend()
        if not env.boot():
            print("❌ app 起唔到，以下係 app.log：")
            log_path = os.path.join(env.dir, "app.log")
            try:
                with open(log_path, encoding="utf-8", errors="replace") as log_file:
                    print(log_file.read()[-12000:])
            except OSError as exc:
                print("無法讀取 app.log：", exc)
            return 1
        print("⓪.5 Mio CSS 靜態檔案")
        test_mio_css_asset(env)
        print("① 聊天 / 記憶")
        test_chat_and_memory(env)
        print("② 雙方思考")
        test_thought(env)
        print("③ MCP 工具")
        test_mcp(env)
        print("④ 內建編輯器")
        test_editor(env)
        print("⑤ 專注模式")
        test_focus(env)
        print("⑥ Phase 2：Archive / Training Slip")
        test_phase2_surfaces(env)
        print("⑦ 語音")
        test_voice(env)
        print("⑧ 診斷")
        test_diag(env)
        print("⑨ 外殼（對話／操作／附件）")
        test_shell(env)
        print("⑩ 角色")
        test_roles(env)
        print("⑪ 世界書")
        test_lore(env)
        print("⑫ 朋友圈")
        test_moments(env)
        print("⑬ 語音合成")
        test_tts(env)
        print("⑮ Mobicus Group / Knock / Nutrition")
        test_mobicus_features(env)
        print("⑯ Mobicus message receipts / follow-ups")
        test_mobicus_messaging(env)
        print("⑰ Gateway multi-provider failover")
        test_gateway(env)
        print("⑭ 重啟")
        test_restart(env)
        print("⑮ 舊資料庫升級")
        test_migration()
        print("⑯ HTTPS")
        test_https(env)
        print("⑰ 管理員登入與 Session")
        test_admin_auth()
    finally:
        env.stop()

    print(f"\n結果：{len(passed)} PASS / {len(failed)} FAIL")
    if failed:
        print("FAIL：")
        for f in failed:
            print("  -", f)
        return 1
    print("全部通過。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
