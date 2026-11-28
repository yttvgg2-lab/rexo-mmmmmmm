"""Mobicus feature APIs: groups, proactive events (Knock), and nutrition logs.

This module is intentionally additive: it uses separate tables and never rewrites
existing Mobicus conversations, memory, roles, clock items, or provider settings.
"""
import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from datetime import date
from urllib.parse import parse_qs, urlparse



_SEREIN_KEY_PREFIX = "enc:v1:"
_SEREIN_KEY_AAD = b"Mobicus Serein Gateway Key v1"


def _serein_encryption_key():
    secret = os.environ.get("SESSION_SECRET", "")
    if len(secret) < 32:
        return None
    return hmac.new(secret.encode("utf-8"),
                    b"mobicus:serein-gateway-key:v1",
                    hashlib.sha256).digest()


def encrypt_serein_gateway_key(value):
    key = _serein_encryption_key()
    if not key:
        raise ValueError("SESSION_SECRET must contain at least 32 characters")
    nonce = secrets.token_bytes(12)
    encrypted = AESGCM(key).encrypt(nonce, value.encode("utf-8"), _SEREIN_KEY_AAD)
    return _SEREIN_KEY_PREFIX + base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")


def decrypt_serein_gateway_key(value):
    if not isinstance(value, str) or not value.startswith(_SEREIN_KEY_PREFIX):
        raise ValueError("Serein Gateway Key is not encrypted")
    key = _serein_encryption_key()
    if not key:
        raise ValueError("SESSION_SECRET is unavailable")
    raw = base64.urlsafe_b64decode(value[len(_SEREIN_KEY_PREFIX):].encode("ascii"))
    if len(raw) < 29:
        raise ValueError("Encrypted Serein Gateway Key is invalid")
    return AESGCM(key).decrypt(raw[:12], raw[12:], _SEREIN_KEY_AAD).decode("utf-8")


def _valid_serein_base_url(value):
    try:
        parsed = urlparse(value)
        if (parsed.scheme != "https" or parsed.hostname != "mobicus-serein-hk.tailf12a45.ts.net"
                or parsed.port not in (None, 443) or parsed.username or parsed.password
                or parsed.query or parsed.fragment or parsed.path not in ("", "/")):
            return False
        return True
    except (TypeError, ValueError):
        return False


def init_db(con):
    con.executescript("""

    CREATE TABLE IF NOT EXISTS mobicus_persona_masks (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      bio TEXT NOT NULL DEFAULT '',
      personality TEXT NOT NULL DEFAULT '',
      style_rules TEXT NOT NULL DEFAULT '',
      is_default INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL DEFAULT 'active',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_persona_masks_status
      ON mobicus_persona_masks(status,is_default,id);
    CREATE TABLE IF NOT EXISTS mobicus_relationship_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      role_id INTEGER NOT NULL,
      event_type TEXT NOT NULL DEFAULT 'moment',
      title TEXT NOT NULL,
      detail TEXT NOT NULL DEFAULT '',
      event_date TEXT NOT NULL,
      media_ref TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_relationship_events
      ON mobicus_relationship_events(role_id,event_date,id);
    CREATE TABLE IF NOT EXISTS mobicus_pending_thoughts (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      role_id INTEGER,
      conversation_id INTEGER,
      title TEXT NOT NULL,
      detail TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'open',
      due_at REAL,
      source_message_id INTEGER,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      completed_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_pending_thoughts
      ON mobicus_pending_thoughts(status,due_at,updated_at);
    CREATE TABLE IF NOT EXISTS mobicus_pending_thought_proposals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      role_id INTEGER,
      conversation_id INTEGER NOT NULL,
      title TEXT NOT NULL,
      detail TEXT NOT NULL DEFAULT '',
      status TEXT NOT NULL DEFAULT 'pending',
      thought_id INTEGER,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      decided_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_pending_thought_proposals
      ON mobicus_pending_thought_proposals(status,conversation_id,id);
    CREATE TABLE IF NOT EXISTS mobicus_daily_experiences (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      experience_date TEXT NOT NULL,
      role_id INTEGER,
      conversation_id INTEGER,
      segment_no INTEGER NOT NULL DEFAULT 1,
      title TEXT NOT NULL,
      summary TEXT NOT NULL,
      source_start_msg_id INTEGER,
      source_end_msg_id INTEGER,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_daily_experiences
      ON mobicus_daily_experiences(experience_date,role_id,conversation_id,segment_no);
    CREATE TABLE IF NOT EXISTS mobicus_life_log (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      event_type TEXT NOT NULL,
      title TEXT NOT NULL,
      detail TEXT NOT NULL DEFAULT '',
      source TEXT NOT NULL DEFAULT 'system',
      occurred_at REAL NOT NULL,
      metadata_json TEXT NOT NULL DEFAULT '{}',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_life_log
      ON mobicus_life_log(occurred_at DESC,id DESC);

    CREATE TABLE IF NOT EXISTS mobicus_groups (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE TABLE IF NOT EXISTS mobicus_group_members (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      group_id INTEGER NOT NULL REFERENCES mobicus_groups(id) ON DELETE CASCADE,
      role_id INTEGER,
      display_name TEXT NOT NULL,
      persona_snapshot TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      UNIQUE(group_id, role_id, display_name)
    );
    CREATE TABLE IF NOT EXISTS mobicus_group_messages (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      group_id INTEGER NOT NULL REFERENCES mobicus_groups(id) ON DELETE CASCADE,
      author_type TEXT NOT NULL DEFAULT 'user',
      author_name TEXT NOT NULL,
      role_id INTEGER,
      content TEXT NOT NULL,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_group_messages
      ON mobicus_group_messages(group_id, id);
    CREATE TABLE IF NOT EXISTS mobicus_knock_events (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      event_key TEXT UNIQUE,
      event_type TEXT NOT NULL,
      title TEXT NOT NULL,
      payload TEXT NOT NULL DEFAULT '{}',
      due_at REAL,
      status TEXT NOT NULL DEFAULT 'pending',
      delivered_at REAL,
      push_sent_at REAL,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_knock_due
      ON mobicus_knock_events(status, due_at);
    CREATE TABLE IF NOT EXISTS mobicus_daily_tasks (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      task_date TEXT NOT NULL,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      priority TEXT NOT NULL DEFAULT 'normal',
      status TEXT NOT NULL DEFAULT 'open',
      due_at REAL,
      reminder_at REAL,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_daily_tasks_date
      ON mobicus_daily_tasks(task_date,status,due_at);
    CREATE TABLE IF NOT EXISTS mobicus_serein_deliveries (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      conversation_id INTEGER NOT NULL,
      delivered_ids_json TEXT NOT NULL DEFAULT '[]',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_serein_deliveries
      ON mobicus_serein_deliveries(conversation_id,id DESC);
    CREATE TABLE IF NOT EXISTS mobicus_daily_task_proposals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      task_date TEXT NOT NULL,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      priority TEXT NOT NULL DEFAULT 'normal',
      due_at REAL,
      reminder_at REAL,
      status TEXT NOT NULL DEFAULT 'pending',
      task_id INTEGER,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      decided_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_daily_task_proposals
      ON mobicus_daily_task_proposals(task_date,status,id);
    CREATE TABLE IF NOT EXISTS mobicus_daily_sessions (
      session_date TEXT PRIMARY KEY,
      english_completed INTEGER NOT NULL DEFAULT 0,
      planning_started INTEGER NOT NULL DEFAULT 0,
      evening_reviewed INTEGER NOT NULL DEFAULT 0,
      review_at REAL,
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE TABLE IF NOT EXISTS mobicus_meals (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      meal_date TEXT NOT NULL,
      meal_type TEXT NOT NULL DEFAULT 'meal',
      foods TEXT NOT NULL DEFAULT '[]',
      calories REAL NOT NULL DEFAULT 0,
      protein_g REAL NOT NULL DEFAULT 0,
      carbs_g REAL NOT NULL DEFAULT 0,
      fat_g REAL NOT NULL DEFAULT 0,
      notes TEXT NOT NULL DEFAULT '',
      photo_ref TEXT NOT NULL DEFAULT '',
      confirmed INTEGER NOT NULL DEFAULT 0,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_meals_date
      ON mobicus_meals(meal_date, id);
    CREATE TABLE IF NOT EXISTS mobicus_nutrition_goals (
      id INTEGER PRIMARY KEY CHECK(id=1),
      calories REAL NOT NULL DEFAULT 0,
      protein_g REAL NOT NULL DEFAULT 0,
      carbs_g REAL NOT NULL DEFAULT 0,
      fat_g REAL NOT NULL DEFAULT 0,
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    INSERT OR IGNORE INTO mobicus_nutrition_goals(id) VALUES(1);
    """)
    # Conversation persona selection is additive; legacy conversations default to no mask.
    conversation_cols = {r["name"] for r in con.execute("PRAGMA table_info(conversations)")}
    if conversation_cols and "persona_mask_id" not in conversation_cols:
        con.execute("ALTER TABLE conversations ADD COLUMN persona_mask_id INTEGER")
    event_cols = {r["name"] for r in con.execute("PRAGMA table_info(mobicus_knock_events)")}
    if "push_sent_at" not in event_cols:
        con.execute("ALTER TABLE mobicus_knock_events ADD COLUMN push_sent_at REAL")
    con.commit()



def record_life_event(con, event_type, title, detail="", source="system", metadata=None, occurred_at=None):
    """Record a real backend event; never store model chain-of-thought or raw secrets."""
    event_type = str(event_type or "system")[:60]
    title = str(title or "系統活動")[:200]
    detail = str(detail or "")[:2000]
    source = str(source or "system")[:60]
    stamp = float(occurred_at if occurred_at is not None else time.time())
    if not math.isfinite(stamp) or stamp < 0:
        raise ValueError("occurred_at must be a finite Unix timestamp")
    payload = metadata if isinstance(metadata, dict) else {}
    con.execute(
        "INSERT INTO mobicus_life_log(event_type,title,detail,source,occurred_at,metadata_json) "
        "VALUES(?,?,?,?,?,?)",
        (event_type,title,detail,source,stamp,json.dumps(payload,ensure_ascii=False)[:8000]))
    return con.execute("SELECT last_insert_rowid() id").fetchone()["id"]


def process_due_knock_pushes(db):
    """Return due, delivered Knock events that have not yet been pushed."""
    con = db()
    try:
        now = time.time()
        con.execute(
            "UPDATE mobicus_knock_events SET status='delivered',delivered_at=COALESCE(delivered_at,?) "
            "WHERE status='pending' AND due_at IS NOT NULL AND due_at<=?", (now, now))
        con.commit()
        rows = con.execute(
            "SELECT id,event_type,title,payload FROM mobicus_knock_events "
            "WHERE status='delivered' AND (due_at IS NULL OR due_at<=?) "
            "AND push_sent_at IS NULL "
            "AND created_at>=strftime('%Y-%m-%dT%H:%M:%SZ','now','-1 day') "
            "ORDER BY COALESCE(due_at,0),id LIMIT 30", (now,)).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            try: item["payload"] = json.loads(item.get("payload") or "{}")
            except Exception: item["payload"] = {}
            out.append(item)
        return out
    finally:
        con.close()


def mark_knock_push_sent(db, event_id):
    con = db()
    try:
        con.execute("UPDATE mobicus_knock_events SET push_sent_at=? WHERE id=? AND push_sent_at IS NULL",
                    (time.time(), int(event_id)))
        con.commit()
    finally:
        con.close()


def _date(value):
    value = str(value or date.today().isoformat())
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("日期格式必須是 YYYY-MM-DD")
    date.fromisoformat(value)
    return value


def _number(value, label, maximum=100000):
    try:
        n = float(value or 0)
    except (TypeError, ValueError):
        raise ValueError(label + "必須是數字")
    if n < 0 or n > maximum:
        raise ValueError(label + "超出允許範圍")
    return n


def _json_body(handler):
    body = handler._body()
    return body if isinstance(body, dict) else {}


def _group_payload(con, group_id):
    group = con.execute("SELECT * FROM mobicus_groups WHERE id=?", (group_id,)).fetchone()
    if not group:
        return None
    members = con.execute(
        "SELECT id,role_id,display_name,persona_snapshot,created_at "
        "FROM mobicus_group_members WHERE group_id=? ORDER BY id", (group_id,)).fetchall()
    messages = con.execute(
        "SELECT id,author_type,author_name,role_id,content,created_at "
        "FROM mobicus_group_messages WHERE group_id=? ORDER BY id DESC LIMIT 100",
        (group_id,)).fetchall()
    result = dict(group)
    result["members"] = [dict(x) for x in members]
    result["messages"] = [dict(x) for x in reversed(messages)]
    return result


def handle_get(handler, path, db):
    if path == "/api/mobicus/gateway":
        con = db()
        try:
            get = lambda k, default="": (con.execute(
                "SELECT v FROM settings WHERE k=?", (k,)).fetchone() or {"v": default})["v"]
            provider = get("provider", "deepseek")
            keys = {}
            for name, env_name in (("openai","OPENAI_API_KEY"),("deepseek","DEEPSEEK_API_KEY"),
                                   ("anthropic","ANTHROPIC_API_KEY"),("gemini","GEMINI_API_KEY")):
                import os
                keys[name] = bool(get(name + "_api_key") or os.environ.get(env_name))
            return handler._json({"provider": provider, "providers": keys,
                                  "model": get("model"), "vision_model": get("vision_model")})
        finally:
            con.close()

    if path == "/api/mobicus/groups":
        con = db()
        try:
            rows = con.execute(
                "SELECT g.*,COUNT(DISTINCT m.id) AS member_count,"
                "(SELECT COUNT(*) FROM mobicus_group_messages x WHERE x.group_id=g.id) AS message_count "
                "FROM mobicus_groups g LEFT JOIN mobicus_group_members m ON m.group_id=g.id "
                "GROUP BY g.id ORDER BY g.updated_at DESC").fetchall()
            return handler._json({"groups": [dict(x) for x in rows]})
        finally:
            con.close()

    if path.startswith("/api/mobicus/groups/"):
        match = re.fullmatch(r"/api/mobicus/groups/(\d+)", path)
        if not match:
            return handler._json({"error": "not found"}, 404)
        con = db()
        try:
            result = _group_payload(con, int(match.group(1)))
            return handler._json({"group": result} if result else {"error": "group not found"}, 200 if result else 404)
        finally:
            con.close()

    if path == "/api/mobicus/serein-memory":
        con = db()
        try:
            get = lambda key, default="": (con.execute(
                "SELECT v FROM settings WHERE k=?", (key,)).fetchone() or {"v": default})["v"]
            return handler._json({"enabled": get("serein_memory_enabled") == "1",
                                  "base_url": get("serein_memory_base_url"),
                                  "has_key": bool(get("serein_memory_gateway_key"))})
        finally:
            con.close()

    if path == "/api/mobicus/daily":
        q = parse_qs(urlparse(handler.path).query)
        try:
            day = _date((q.get("date") or [date.today().isoformat()])[0])
        except ValueError as exc:
            return handler._json({"error": str(exc)}, 400)
        con = db()
        try:
            tasks = [dict(x) for x in con.execute(
                "SELECT * FROM mobicus_daily_tasks WHERE task_date=? ORDER BY "
                "CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, "
                "COALESCE(due_at, 9e99),id", (day,)).fetchall()]
            proposals = [dict(x) for x in con.execute(
                "SELECT * FROM mobicus_daily_task_proposals WHERE task_date=? AND status='pending' ORDER BY id",
                (day,)).fetchall()]
            session = con.execute(
                "SELECT * FROM mobicus_daily_sessions WHERE session_date=?", (day,)).fetchone()
            return handler._json({"date": day, "tasks": tasks, "proposals": proposals,
                                  "session": dict(session) if session else {
                                      "session_date": day, "english_completed": 0,
                                      "planning_started": 0, "evening_reviewed": 0}})
        finally:
            con.close()

    if path == "/api/mobicus/knock/events":
        q = parse_qs(urlparse(handler.path).query)
        status = (q.get("status") or ["pending"])[0]
        if status not in ("pending", "delivered", "dismissed", "all"):
            status = "pending"
        con = db()
        try:
            now = time.time()
            con.execute(
                "UPDATE mobicus_knock_events SET status='delivered',delivered_at=? "
                "WHERE status='pending' AND (due_at IS NULL OR due_at<=?)", (now, now))
            sql = "SELECT * FROM mobicus_knock_events"
            args = ()
            if status != "all":
                sql += " WHERE status=?"
                args = (status,)
            sql += " ORDER BY COALESCE(due_at,0),id DESC LIMIT 100"
            rows = con.execute(sql, args).fetchall()
            con.commit()
            items = []
            for row in rows:
                item = dict(row)
                try:
                    item["payload"] = json.loads(item["payload"] or "{}")
                except Exception:
                    item["payload"] = {}
                items.append(item)
            return handler._json({"events": items, "server_time": now})
        finally:
            con.close()

    if path == "/api/mobicus/meals":
        q = parse_qs(urlparse(handler.path).query)
        try:
            day = _date((q.get("date") or [date.today().isoformat()])[0])
        except ValueError as exc:
            return handler._json({"error": str(exc)}, 400)
        con = db()
        try:
            rows = con.execute("SELECT * FROM mobicus_meals WHERE meal_date=? ORDER BY id", (day,)).fetchall()
            meals = []
            for row in rows:
                item = dict(row)
                try:
                    item["foods"] = json.loads(item["foods"] or "[]")
                except Exception:
                    item["foods"] = []
                meals.append(item)
            return handler._json({"date": day, "meals": meals})
        finally:
            con.close()

    if path == "/api/mobicus/nutrition/summary":
        q = parse_qs(urlparse(handler.path).query)
        try:
            start = _date((q.get("from") or [date.today().isoformat()])[0])
            end = _date((q.get("to") or [start])[0])
            if end < start:
                raise ValueError("結束日期不可早於開始日期")
        except ValueError as exc:
            return handler._json({"error": str(exc)}, 400)
        con = db()
        try:
            totals = con.execute(
                "SELECT COUNT(*) AS meals,COALESCE(SUM(calories),0) calories,"
                "COALESCE(SUM(protein_g),0) protein_g,COALESCE(SUM(carbs_g),0) carbs_g,"
                "COALESCE(SUM(fat_g),0) fat_g FROM mobicus_meals WHERE meal_date BETWEEN ? AND ?",
                (start, end)).fetchone()
            daily = con.execute(
                "SELECT meal_date,COUNT(*) AS meals,COALESCE(SUM(calories),0) calories,"
                "COALESCE(SUM(protein_g),0) protein_g,COALESCE(SUM(carbs_g),0) carbs_g,"
                "COALESCE(SUM(fat_g),0) fat_g FROM mobicus_meals "
                "WHERE meal_date BETWEEN ? AND ? GROUP BY meal_date ORDER BY meal_date",
                (start, end)).fetchall()
            goals = con.execute("SELECT * FROM mobicus_nutrition_goals WHERE id=1").fetchone()
            return handler._json({"from": start, "to": end, "totals": dict(totals),
                                  "daily": [dict(row) for row in daily],
                                  "goals": dict(goals) if goals else {}})
        finally:
            con.close()

    if path == "/api/mobicus/nutrition/goals":
        con = db()
        try:
            row = con.execute("SELECT * FROM mobicus_nutrition_goals WHERE id=1").fetchone()
            return handler._json({"goals": dict(row) if row else {}})
        finally:
            con.close()

    if path == "/api/mobicus/companion":
        q = parse_qs(urlparse(handler.path).query)
        try:
            role_id = int((q.get("role_id") or [""])[0]) if (q.get("role_id") or [""])[0] else None
            conversation_id = int((q.get("conversation_id") or [""])[0]) if (q.get("conversation_id") or [""])[0] else None
        except (TypeError, ValueError):
            return handler._json({"error": "角色 ID 無效"}, 400)
        try:
            day = _date((q.get("date") or [date.today().isoformat()])[0])
        except ValueError as exc:
            return handler._json({"error": str(exc)}, 400)
        con = db()
        try:
            if role_id is not None and not con.execute("SELECT 1 FROM roles WHERE id=?", (role_id,)).fetchone():
                return handler._json({"error": "角色不存在"}, 404)
            selected_mask_id = None
            if conversation_id is not None:
                conversation = con.execute("SELECT persona_mask_id FROM conversations WHERE id=?", (conversation_id,)).fetchone()
                if not conversation:
                    return handler._json({"error": "對話不存在"}, 404)
                selected_mask_id = conversation["persona_mask_id"]
            masks = [dict(x) for x in con.execute(
                "SELECT * FROM mobicus_persona_masks WHERE status='active' ORDER BY is_default DESC,id").fetchall()]
            rel_sql = "SELECT * FROM mobicus_relationship_events"
            rel_args = ()
            if role_id is not None:
                rel_sql += " WHERE role_id=?"
                rel_args = (role_id,)
            rel_sql += " ORDER BY event_date DESC,id DESC LIMIT 100"
            relationships = [dict(x) for x in con.execute(rel_sql, rel_args).fetchall()]
            thought_sql = "SELECT * FROM mobicus_pending_thoughts WHERE status='open'"
            thought_args = []
            thought_scope = []
            if role_id is not None:
                thought_scope.append("(role_id=? OR role_id IS NULL)")
                thought_args.append(role_id)
            if conversation_id is not None:
                thought_scope.append("(conversation_id=? OR conversation_id IS NULL)")
                thought_args.append(conversation_id)
            if thought_scope:
                thought_sql += " AND (" + " OR ".join(thought_scope) + ")"
            thought_sql += " ORDER BY COALESCE(due_at,9e99),updated_at DESC,id DESC LIMIT 100"
            pending = [dict(x) for x in con.execute(thought_sql, thought_args).fetchall()]
            proposal_sql = "SELECT * FROM mobicus_pending_thought_proposals WHERE status='pending'"
            proposal_args = []
            if conversation_id is not None:
                proposal_sql += " AND conversation_id=?"
                proposal_args.append(conversation_id)
            elif role_id is not None:
                proposal_sql += " AND (role_id=? OR role_id IS NULL)"
                proposal_args.append(role_id)
            proposal_sql += " ORDER BY id DESC LIMIT 50"
            thought_proposals = [dict(x) for x in con.execute(proposal_sql, proposal_args).fetchall()]
            exp_sql = "SELECT * FROM mobicus_daily_experiences WHERE experience_date=?"
            exp_args = [day]
            if role_id is not None:
                exp_sql += " AND (role_id=? OR role_id IS NULL)"
                exp_args.append(role_id)
            exp_sql += " ORDER BY segment_no,id"
            experiences = [dict(x) for x in con.execute(exp_sql, exp_args).fetchall()]
            life = [dict(x) for x in con.execute(
                "SELECT * FROM mobicus_life_log ORDER BY occurred_at DESC,id DESC LIMIT 50").fetchall()]
            for item in life:
                try: item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
                except Exception: item["metadata"] = {}
            return handler._json({"date": day, "persona_masks": masks,
                                  "selected_mask_id": selected_mask_id,
                                  "relationships": relationships, "pending_thoughts": pending,
                                  "pending_thought_proposals": thought_proposals,
                                  "daily_experiences": experiences, "life_log": life})
        finally:
            con.close()

    return False


def handle_post(handler, path, db):
    if path == "/api/mobicus/groups":
        body = _json_body(handler)
        title = str(body.get("title") or "").strip()[:120]
        description = str(body.get("description") or "").strip()[:2000]
        if not title:
            return handler._json({"error": "群組名稱不可留空"}, 400)
        con = db()
        try:
            cur = con.execute("INSERT INTO mobicus_groups(title,description) VALUES(?,?)",
                              (title, description))
            gid = cur.lastrowid
            con.commit()
            return handler._json({"ok": True, "group": _group_payload(con, gid)}, 201)
        finally:
            con.close()

    match = re.fullmatch(r"/api/mobicus/groups/(\d+)/members", path)
    if match:
        body = _json_body(handler)
        gid = int(match.group(1))
        name = str(body.get("display_name") or "").strip()[:100]
        role_id = body.get("role_id")
        try:
            role_id = int(role_id) if role_id not in (None, "") else None
        except (TypeError, ValueError):
            return handler._json({"error": "角色 ID 無效"}, 400)
        con = db()
        try:
            if not con.execute("SELECT id FROM mobicus_groups WHERE id=?", (gid,)).fetchone():
                return handler._json({"error": "group not found"}, 404)
            persona = ""
            if role_id is not None:
                role = con.execute("SELECT id,name,persona FROM roles WHERE id=? AND active=1", (role_id,)).fetchone()
                if not role:
                    return handler._json({"error": "角色不存在或未啟用"}, 404)
                name = name or role["name"]
                persona = role["persona"] or ""
                if con.execute("SELECT 1 FROM mobicus_group_members WHERE group_id=? AND role_id=?",
                               (gid, role_id)).fetchone():
                    return handler._json({"error": "此角色已經是群組成員"}, 409)
            if not name:
                return handler._json({"error": "請提供角色名稱"}, 400)
            con.execute("INSERT OR IGNORE INTO mobicus_group_members(group_id,role_id,display_name,persona_snapshot) VALUES(?,?,?,?)",
                        (gid, role_id, name, persona))
            con.execute("UPDATE mobicus_groups SET updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?", (gid,))
            con.commit()
            return handler._json({"ok": True, "group": _group_payload(con, gid)})
        finally:
            con.close()

    match = re.fullmatch(r"/api/mobicus/groups/(\d+)/messages", path)
    if match:
        body = _json_body(handler)
        gid = int(match.group(1))
        content = str(body.get("content") or "").strip()[:12000]
        author_type = str(body.get("author_type") or "user")
        author_name = str(body.get("author_name") or "你").strip()[:100]
        role_id = body.get("role_id")
        # This endpoint is for the signed-in human only. AI/system messages are
        # created internally by the group runner, never trusted from the client.
        if author_type != "user" or role_id not in (None, ""):
            return handler._json({"error": "群組訊息身份不可由用戶端指定"}, 403)
        if not content or not author_name:
            return handler._json({"error": "訊息內容不可留空"}, 400)
        con = db()
        try:
            if not con.execute("SELECT id FROM mobicus_groups WHERE id=?", (gid,)).fetchone():
                return handler._json({"error": "group not found"}, 404)
            con.execute("INSERT INTO mobicus_group_messages(group_id,author_type,author_name,role_id,content) VALUES(?,?,?,?,?)",
                        (gid, "user", author_name, None, content))
            con.execute("UPDATE mobicus_groups SET updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?", (gid,))
            con.commit()
            row = con.execute("SELECT * FROM mobicus_group_messages WHERE id=last_insert_rowid()").fetchone()
            return handler._json({"ok": True, "message": dict(row)}, 201)
        except (TypeError, ValueError):
            return handler._json({"error": "role_id 無效"}, 400)
        finally:
            con.close()

    if path == "/api/mobicus/serein-memory":
        body = _json_body(handler)
        enabled = body.get("enabled", False)
        if not isinstance(enabled, bool):
            return handler._json({"error": "enabled 必須為 true 或 false"}, 400)
        base_url = str(body.get("base_url") or "").strip().rstrip("/")
        if base_url:
            parsed = urlparse(base_url)
            local_http = parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost", "::1")
            if (parsed.scheme != "https" and not local_http) or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ("", "/"):
                return handler._json({"error": "Serein 地址必須是 HTTPS 網址，或同一伺服器的 localhost HTTP；不可包含路徑或憑據"}, 400)
        key = str(body.get("gateway_key") or "").strip()
        if key and (len(key) < 16 or len(key) > 512 or any(ch.isspace() for ch in key)):
            return handler._json({"error": "Serein Gateway Key 格式無效"}, 400)
        if base_url and not _valid_serein_base_url(base_url):
            return handler._json({"error": "Serein 地址必須是指定的 Mobicus Tailscale HTTPS 網址"}, 400)
        if key:
            try:
                encrypted_key = encrypt_serein_gateway_key(key)
            except ValueError:
                return handler._json({"error": "伺服器 SESSION_SECRET 未正確設定，無法安全儲存 Gateway Key"}, 503)
        else:
            encrypted_key = ""
        con = db()
        try:
            if base_url:
                con.execute("INSERT INTO settings(k,v) VALUES('serein_memory_base_url',?) "
                            "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (base_url,))
            con.execute("INSERT INTO settings(k,v) VALUES('serein_memory_enabled',?) "
                        "ON CONFLICT(k) DO UPDATE SET v=excluded.v", ("1" if enabled else "0",))
            if key:
                con.execute("INSERT INTO settings(k,v) VALUES('serein_memory_gateway_key',?) "
                            "ON CONFLICT(k) DO UPDATE SET v=excluded.v", (encrypted_key,))
            if body.get("clear_key") is True:
                con.execute("DELETE FROM settings WHERE k='serein_memory_gateway_key'")
            con.commit()
            has_key = bool(con.execute("SELECT 1 FROM settings WHERE k='serein_memory_gateway_key' AND v<>''").fetchone())
            return handler._json({"ok": True, "enabled": enabled, "base_url": base_url,
                                  "has_key": has_key})
        finally:
            con.close()

    if path == "/api/mobicus/daily":
        body = _json_body(handler)
        action = str(body.get("action") or "")
        try:
            day = _date(body.get("date"))
        except ValueError as exc:
            return handler._json({"error": str(exc)}, 400)
        con = db()
        try:
            if action == "propose_tasks":
                items = body.get("items")
                if not isinstance(items, list) or not items or len(items) > 12:
                    return handler._json({"error": "任務草案必須是 1 至 12 項"}, 400)
                created = []
                for item in items:
                    if not isinstance(item, dict):
                        return handler._json({"error": "任務草案格式無效"}, 400)
                    title = str(item.get("title") or "").strip()[:200]
                    if not title:
                        return handler._json({"error": "任務草案名稱不可留空"}, 400)
                    description = str(item.get("description") or "").strip()[:3000]
                    priority = item.get("priority", "normal")
                    if priority not in ("high", "normal", "low"):
                        return handler._json({"error": "任務草案優先次序無效"}, 400)
                    try:
                        due_at = float(item["due_at"]) if item.get("due_at") not in (None, "") else None
                        reminder_at = float(item["reminder_at"]) if item.get("reminder_at") not in (None, "") else None
                    except (TypeError, ValueError):
                        return handler._json({"error": "任務草案時間格式無效"}, 400)
                    if any(value is not None and (not math.isfinite(value) or value < 0 or value > 4102444800)
                           for value in (due_at, reminder_at)):
                        return handler._json({"error": "任務草案時間超出有效範圍"}, 400)
                    if reminder_at is None and due_at is not None:
                        reminder_at = due_at - 1800
                    cur = con.execute(
                        "INSERT INTO mobicus_daily_task_proposals(task_date,title,description,priority,due_at,reminder_at) "
                        "VALUES(?,?,?,?,?,?)", (day,title,description,priority,due_at,reminder_at))
                    created.append(cur.lastrowid)
                con.commit()
                return handler._json({"ok": True, "proposal_ids": created}, 201)
            if action in ("approve_proposal", "reject_proposal"):
                if body.get("confirmed") is not True:
                    return handler._json({"error": "處理任務草案前必須取得你的確認"}, 403)
                try:
                    proposal_id = int(body.get("id"))
                except (TypeError, ValueError):
                    return handler._json({"error": "草案 ID 無效"}, 400)
                proposal = con.execute(
                    "SELECT * FROM mobicus_daily_task_proposals WHERE id=? AND task_date=? AND status='pending'",
                    (proposal_id,day)).fetchone()
                if not proposal:
                    return handler._json({"error": "草案不存在或已處理"}, 404)
                if action == "reject_proposal":
                    con.execute("UPDATE mobicus_daily_task_proposals SET status='rejected',decided_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                                (proposal_id,))
                    con.commit()
                    return handler._json({"ok": True, "status": "rejected"})
                cur = con.execute(
                    "INSERT INTO mobicus_daily_tasks(task_date,title,description,priority,due_at,reminder_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (day,proposal["title"],proposal["description"],proposal["priority"],
                     proposal["due_at"],proposal["reminder_at"]))
                task_id = cur.lastrowid
                if proposal["reminder_at"] is not None and proposal["reminder_at"] > time.time():
                    con.execute(
                        "INSERT OR IGNORE INTO mobicus_knock_events(event_key,event_type,title,payload,due_at) "
                        "VALUES(?,?,?,?,?)",
                        (f"daily-task-{task_id}-{int(proposal['reminder_at'])}","daily_task",
                         "任務提醒："+proposal["title"],
                         json.dumps({"task_id":task_id,"task_date":day},ensure_ascii=False),
                         proposal["reminder_at"]))
                con.execute(
                    "UPDATE mobicus_daily_task_proposals SET status='approved',task_id=?,"
                    "decided_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                    (task_id,proposal_id))
                con.commit()
                return handler._json({"ok": True, "status": "approved", "task_id": task_id}, 201)
            if action == "create_task":
                title = str(body.get("title") or "").strip()[:200]
                if not title:
                    return handler._json({"error": "任務名稱不可留空"}, 400)
                description = str(body.get("description") or "").strip()[:3000]
                priority = body.get("priority") if body.get("priority") in ("high", "normal", "low") else "normal"
                try:
                    due_at = float(body["due_at"]) if body.get("due_at") not in (None, "") else None
                    reminder_at = float(body["reminder_at"]) if body.get("reminder_at") not in (None, "") else None
                except (TypeError, ValueError):
                    return handler._json({"error": "時間格式無效"}, 400)
                if reminder_at is None and due_at is not None:
                    reminder_at = due_at - 1800
                cur = con.execute(
                    "INSERT INTO mobicus_daily_tasks(task_date,title,description,priority,due_at,reminder_at) "
                    "VALUES(?,?,?,?,?,?)", (day,title,description,priority,due_at,reminder_at))
                task_id = cur.lastrowid
                if reminder_at is not None and reminder_at > time.time():
                    con.execute(
                        "INSERT OR IGNORE INTO mobicus_knock_events(event_key,event_type,title,payload,due_at) "
                        "VALUES(?,?,?,?,?)",
                        (f"daily-task-{task_id}-{int(reminder_at)}","daily_task",
                         "任務提醒："+title,json.dumps({"task_id":task_id,"task_date":day},ensure_ascii=False),
                         reminder_at))
                con.commit()
                return handler._json({"ok": True, "id": task_id}, 201)
            if action in ("update_task", "delete_task"):
                if body.get("confirmed") is not True:
                    return handler._json({"error": "修改任務前必須取得使用者確認"}, 403)
                try:
                    task_id = int(body.get("id"))
                except (TypeError, ValueError):
                    return handler._json({"error": "任務 ID 無效"}, 400)
                row = con.execute("SELECT * FROM mobicus_daily_tasks WHERE id=? AND task_date=?",
                                  (task_id,day)).fetchone()
                if not row:
                    return handler._json({"error": "找不到任務"}, 404)
                if action == "delete_task":
                    con.execute("DELETE FROM mobicus_daily_tasks WHERE id=?", (task_id,))
                    con.execute("UPDATE mobicus_knock_events SET status='dismissed' "
                                "WHERE event_key LIKE ? AND status IN ('pending','delivered') AND push_sent_at IS NULL", (f"daily-task-{task_id}-%",))
                else:
                    allowed = {"title","description","priority","status","due_at","reminder_at"}
                    changes = {k:body[k] for k in allowed if k in body}
                    if not changes:
                        return handler._json({"error": "沒有可更新的欄位"}, 400)
                    if "title" in changes:
                        changes["title"] = str(changes["title"]).strip()[:200]
                        if not changes["title"]:
                            return handler._json({"error": "任務名稱不可留空"}, 400)
                    if "description" in changes: changes["description"] = str(changes["description"])[:3000]
                    if "priority" in changes and changes["priority"] not in ("high","normal","low"):
                        return handler._json({"error": "優先次序無效"}, 400)
                    if "status" in changes and changes["status"] not in ("open","done","postponed"):
                        return handler._json({"error": "任務狀態無效"}, 400)
                    for key in ("due_at","reminder_at"):
                        if key in changes and changes[key] not in (None,""):
                            try: changes[key] = float(changes[key])
                            except (TypeError,ValueError): return handler._json({"error":"時間格式無效"},400)
                    if "due_at" in changes and "reminder_at" not in changes:
                        changes["reminder_at"] = (changes["due_at"] - 1800) if changes["due_at"] is not None else None
                    sql = ",".join(k+"=?" for k in changes)
                    con.execute("UPDATE mobicus_daily_tasks SET "+sql+
                                ",updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                                tuple(changes.values())+(task_id,))
                    if changes.get("status") == "done" or "due_at" in changes or "reminder_at" in changes:
                        con.execute("UPDATE mobicus_knock_events SET status='dismissed' "
                                    "WHERE event_key LIKE ? AND status IN ('pending','delivered') AND push_sent_at IS NULL", (f"daily-task-{task_id}-%",))
                    if changes.get("status") != "done" and ("due_at" in changes or "reminder_at" in changes):
                        reminder = changes.get("reminder_at", row["reminder_at"])
                        if reminder is not None and reminder > time.time():
                            con.execute(
                                "INSERT OR IGNORE INTO mobicus_knock_events(event_key,event_type,title,payload,due_at) "
                                "VALUES(?,?,?,?,?)",
                                (f"daily-task-{task_id}-{int(reminder)}","daily_task",
                                 "任務提醒："+changes.get("title",row["title"]),
                                 json.dumps({"task_id":task_id,"task_date":day},ensure_ascii=False),reminder))
                con.commit()
                return handler._json({"ok": True})
            if action == "session":
                field = body.get("field")
                if field not in ("english_completed","planning_started","evening_reviewed"):
                    return handler._json({"error": "進度欄位無效"}, 400)
                value = 1 if body.get("value") else 0
                review_at = body.get("review_at")
                try:
                    review_at = float(review_at) if review_at not in (None, "") else None
                except (TypeError, ValueError):
                    return handler._json({"error": "晚間回顧時間無效"}, 400)
                con.execute(
                    "INSERT INTO mobicus_daily_sessions(session_date,"+field+",review_at) VALUES(?,?,?) "
                    "ON CONFLICT(session_date) DO UPDATE SET "+field+"=excluded."+field+
                    ",review_at=COALESCE(excluded.review_at,mobicus_daily_sessions.review_at),"
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')", (day,value,review_at))
                if field == "planning_started" and value and review_at and review_at > time.time():
                    con.execute(
                        "INSERT OR IGNORE INTO mobicus_knock_events(event_key,event_type,title,payload,due_at) "
                        "VALUES(?,?,?,?,?)",
                        ("daily-evening-review-"+day,"evening_review","晚間回顧時間",
                         json.dumps({"task_date":day},ensure_ascii=False),review_at))
                if field == "evening_reviewed" and value:
                    con.execute("UPDATE mobicus_knock_events SET status='dismissed' "
                                "WHERE event_key=? AND status IN ('pending','delivered') AND push_sent_at IS NULL", ("daily-evening-review-"+day,))
                con.commit()
                return handler._json({"ok": True})
            return handler._json({"error": "未知的每日規劃操作"}, 400)
        finally:
            con.close()

    if path == "/api/mobicus/knock/events":
        body = _json_body(handler)
        event_type = str(body.get("event_type") or "reminder").strip()[:60]
        title = str(body.get("title") or "").strip()[:200]
        event_key = str(body.get("event_key") or "").strip()[:180] or None
        payload = body.get("payload") if isinstance(body.get("payload"), dict) else {}
        due_at = body.get("due_at")
        try:
            due_at = float(due_at) if due_at not in (None, "") else None
        except (TypeError, ValueError):
            return handler._json({"error": "due_at 必須是 Unix 時間戳"}, 400)
        if not title:
            return handler._json({"error": "提醒標題不可留空"}, 400)
        con = db()
        try:
            try:
                cur = con.execute(
                    "INSERT INTO mobicus_knock_events(event_key,event_type,title,payload,due_at) VALUES(?,?,?,?,?)",
                    (event_key, event_type, title, json.dumps(payload, ensure_ascii=False), due_at))
                eid = cur.lastrowid
                con.commit()
                created = True
            except Exception as exc:
                if event_key and "UNIQUE" in str(exc).upper():
                    row = con.execute("SELECT id FROM mobicus_knock_events WHERE event_key=?", (event_key,)).fetchone()
                    eid = row["id"] if row else None
                    created = False
                else:
                    raise
            return handler._json({"ok": True, "created": created, "id": eid}, 201 if created else 200)
        finally:
            con.close()

    if path == "/api/mobicus/knock/ack":
        body = _json_body(handler)
        try:
            eid = int(body.get("id"))
        except (TypeError, ValueError):
            return handler._json({"error": "事件 ID 無效"}, 400)
        action = body.get("action", "dismiss")
        status = "delivered" if action == "delivered" else "dismissed"
        con = db()
        try:
            cur = con.execute("UPDATE mobicus_knock_events SET status=? WHERE id=? AND status IN ('pending','delivered')",
                              (status, eid))
            con.commit()
            return handler._json({"ok": cur.rowcount > 0})
        finally:
            con.close()

    if path == "/api/mobicus/meals":
        body = _json_body(handler)
        action = body.get("action", "save")
        con = db()
        try:
            if action == "delete":
                try:
                    mid = int(body.get("id"))
                except (TypeError, ValueError):
                    return handler._json({"error": "餐點 ID 無效"}, 400)
                cur = con.execute("DELETE FROM mobicus_meals WHERE id=?", (mid,))
                con.commit()
                return handler._json({"ok": cur.rowcount > 0})
            try:
                day = _date(body.get("meal_date"))
                calories = _number(body.get("calories"), "熱量", 20000)
                protein = _number(body.get("protein_g"), "蛋白質", 2000)
                carbs = _number(body.get("carbs_g"), "碳水", 3000)
                fat = _number(body.get("fat_g"), "脂肪", 2000)
            except ValueError as exc:
                return handler._json({"error": str(exc)}, 400)
            meal_type = str(body.get("meal_type") or "meal")[:40]
            foods = body.get("foods") if isinstance(body.get("foods"), list) else []
            foods = foods[:40]
            notes = str(body.get("notes") or "").strip()[:3000]
            photo_ref = str(body.get("photo_ref") or "").strip()[:500]
            confirmed = 1 if body.get("confirmed") else 0
            mid = body.get("id")
            values = (day, meal_type, json.dumps(foods, ensure_ascii=False), calories,
                      protein, carbs, fat, notes, photo_ref, confirmed)
            if mid:
                try:
                    mid = int(mid)
                except (TypeError, ValueError):
                    return handler._json({"error": "餐點 ID 無效"}, 400)
                con.execute(
                    "UPDATE mobicus_meals SET meal_date=?,meal_type=?,foods=?,calories=?,protein_g=?,"
                    "carbs_g=?,fat_g=?,notes=?,photo_ref=?,confirmed=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                    values + (mid,))
            else:
                cur = con.execute(
                    "INSERT INTO mobicus_meals(meal_date,meal_type,foods,calories,protein_g,carbs_g,fat_g,notes,photo_ref,confirmed) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?)", values)
                mid = cur.lastrowid
            con.commit()
            return handler._json({"ok": True, "id": mid})
        finally:
            con.close()

    if path == "/api/mobicus/nutrition/goals":
        body = _json_body(handler)
        try:
            calories = _number(body.get("calories"), "每日熱量目標", 20000)
            protein = _number(body.get("protein_g"), "每日蛋白質目標", 2000)
            carbs = _number(body.get("carbs_g"), "每日碳水目標", 3000)
            fat = _number(body.get("fat_g"), "每日脂肪目標", 2000)
        except ValueError as exc:
            return handler._json({"error": str(exc)}, 400)
        con = db()
        try:
            con.execute(
                "UPDATE mobicus_nutrition_goals SET calories=?,protein_g=?,carbs_g=?,fat_g=?,"
                "updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=1",
                (calories, protein, carbs, fat))
            con.commit()
            return handler._json({"ok": True})
        finally:
            con.close()


    if path == "/api/mobicus/persona-masks":
        body = _json_body(handler)
        action = str(body.get("action") or "create")
        con = db()
        try:
            if action == "select":
                try:
                    conversation_id = int(body.get("conversation_id"))
                    mask_id = int(body.get("id")) if body.get("id") not in (None, "", 0, "0") else None
                except (TypeError, ValueError):
                    return handler._json({"error": "對話或身份面具 ID 無效"}, 400)
                if not con.execute("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)).fetchone():
                    return handler._json({"error": "對話不存在"}, 404)
                if mask_id is not None and not con.execute(
                    "SELECT 1 FROM mobicus_persona_masks WHERE id=? AND status='active'", (mask_id,)).fetchone():
                    return handler._json({"error": "身份面具不存在"}, 404)
                con.execute("UPDATE conversations SET persona_mask_id=? WHERE id=?", (mask_id,conversation_id))
                con.commit()
                return handler._json({"ok": True, "conversation_id": conversation_id, "selected_mask_id": mask_id})
            if action == "delete":
                if body.get("confirmed") is not True:
                    return handler._json({"error": "刪除身份面具前必須取得確認"}, 403)
                try: mask_id = int(body.get("id"))
                except (TypeError, ValueError): return handler._json({"error": "身份面具 ID 無效"}, 400)
                cur = con.execute("UPDATE mobicus_persona_masks SET status='archived',updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=? AND status='active'", (mask_id,))
                con.commit()
                return handler._json({"ok": cur.rowcount > 0}, 200 if cur.rowcount else 404)
            name = str(body.get("name") or "").strip()[:100]
            if not name:
                return handler._json({"error": "身份名稱不可留空"}, 400)
            bio = str(body.get("bio") or "").strip()[:2000]
            personality = str(body.get("personality") or "").strip()[:4000]
            style_rules = str(body.get("style_rules") or "").strip()[:4000]
            is_default = 1 if body.get("is_default") is True else 0
            if action == "update":
                try: mask_id = int(body.get("id"))
                except (TypeError, ValueError): return handler._json({"error": "身份面具 ID 無效"}, 400)
                row = con.execute("SELECT id FROM mobicus_persona_masks WHERE id=? AND status='active'", (mask_id,)).fetchone()
                if not row: return handler._json({"error": "身份面具不存在"}, 404)
                if is_default:
                    con.execute("UPDATE mobicus_persona_masks SET is_default=0")
                con.execute("UPDATE mobicus_persona_masks SET name=?,bio=?,personality=?,style_rules=?,is_default=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                            (name,bio,personality,style_rules,is_default,mask_id))
                con.commit()
                return handler._json({"ok": True, "id": mask_id})
            if action != "create":
                return handler._json({"error": "身份面具操作無效"}, 400)
            if is_default:
                con.execute("UPDATE mobicus_persona_masks SET is_default=0")
            cur = con.execute("INSERT INTO mobicus_persona_masks(name,bio,personality,style_rules,is_default) VALUES(?,?,?,?,?)",
                              (name,bio,personality,style_rules,is_default))
            con.commit()
            return handler._json({"ok": True, "id": cur.lastrowid}, 201)
        finally:
            con.close()

    if path == "/api/mobicus/relationships":
        body = _json_body(handler)
        action = str(body.get("action") or "create")
        con = db()
        try:
            if action == "delete":
                if body.get("confirmed") is not True:
                    return handler._json({"error": "刪除關係紀錄前必須取得確認"}, 403)
                try: event_id = int(body.get("id"))
                except (TypeError, ValueError): return handler._json({"error": "紀錄 ID 無效"}, 400)
                cur = con.execute("DELETE FROM mobicus_relationship_events WHERE id=?", (event_id,))
                con.commit()
                return handler._json({"ok": cur.rowcount > 0}, 200 if cur.rowcount else 404)
            try: role_id = int(body.get("role_id"))
            except (TypeError, ValueError): return handler._json({"error": "角色 ID 無效"}, 400)
            if not con.execute("SELECT 1 FROM roles WHERE id=?", (role_id,)).fetchone():
                return handler._json({"error": "角色不存在"}, 404)
            event_type = str(body.get("event_type") or "moment")
            if event_type not in ("first_meeting","anniversary","shared_moment","photo","note"):
                return handler._json({"error": "關係事件類型無效"}, 400)
            title = str(body.get("title") or "").strip()[:160]
            detail = str(body.get("detail") or "").strip()[:4000]
            try: event_date = _date(body.get("event_date"))
            except ValueError as exc: return handler._json({"error": str(exc)}, 400)
            media_ref = str(body.get("media_ref") or "").strip()[:500]
            if not title: return handler._json({"error": "紀錄標題不可留空"}, 400)
            cur = con.execute("INSERT INTO mobicus_relationship_events(role_id,event_type,title,detail,event_date,media_ref) VALUES(?,?,?,?,?,?)",
                              (role_id,event_type,title,detail,event_date,media_ref))
            con.commit()
            return handler._json({"ok": True, "id": cur.lastrowid}, 201)
        finally:
            con.close()

    if path == "/api/mobicus/pending-thoughts":
        body = _json_body(handler)
        action = str(body.get("action") or "create")
        con = db()
        try:
            if action == "propose":
                items = body.get("items")
                try: conversation_id = int(body.get("conversation_id"))
                except (TypeError, ValueError): return handler._json({"error": "對話 ID 無效"}, 400)
                conversation = con.execute("SELECT id,role_id FROM conversations WHERE id=?", (conversation_id,)).fetchone()
                if not conversation: return handler._json({"error": "對話不存在"}, 404)
                if not isinstance(items, list) or not items or len(items) > 5:
                    return handler._json({"error": "待續話題草案必須是 1 至 5 項"}, 400)
                created = []
                for item in items:
                    if not isinstance(item, dict): return handler._json({"error": "待續話題草案格式無效"}, 400)
                    title = str(item.get("title") or "").strip()[:200]
                    detail = str(item.get("detail") or "").strip()[:4000]
                    if not title: return handler._json({"error": "待續話題標題不可留空"}, 400)
                    cur = con.execute(
                        "INSERT INTO mobicus_pending_thought_proposals(role_id,conversation_id,title,detail) VALUES(?,?,?,?)",
                        (conversation["role_id"],conversation_id,title,detail))
                    created.append(cur.lastrowid)
                con.commit()
                return handler._json({"ok": True, "proposal_ids": created}, 201)
            if action in ("approve_proposal","reject_proposal"):
                if body.get("confirmed") is not True:
                    return handler._json({"error": "處理 AI 待續話題草案前必須取得確認"}, 403)
                try: proposal_id = int(body.get("id"))
                except (TypeError, ValueError): return handler._json({"error": "草案 ID 無效"}, 400)
                proposal = con.execute(
                    "SELECT * FROM mobicus_pending_thought_proposals WHERE id=? AND status='pending'",
                    (proposal_id,)).fetchone()
                if not proposal: return handler._json({"error": "草案不存在或已處理"}, 404)
                if action == "reject_proposal":
                    con.execute("UPDATE mobicus_pending_thought_proposals SET status='rejected',decided_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                                (proposal_id,))
                    con.commit()
                    return handler._json({"ok": True, "status": "rejected"})
                cur = con.execute(
                    "INSERT INTO mobicus_pending_thoughts(role_id,conversation_id,title,detail) VALUES(?,?,?,?)",
                    (proposal["role_id"],proposal["conversation_id"],proposal["title"],proposal["detail"]))
                thought_id = cur.lastrowid
                con.execute(
                    "UPDATE mobicus_pending_thought_proposals SET status='approved',thought_id=?,decided_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                    (thought_id,proposal_id))
                con.commit()
                return handler._json({"ok": True, "status": "approved", "thought_id": thought_id}, 201)
            if action == "create":
                title = str(body.get("title") or "").strip()[:200]
                detail = str(body.get("detail") or "").strip()[:4000]
                if not title: return handler._json({"error": "待續想法標題不可留空"}, 400)
                try:
                    role_id = int(body["role_id"]) if body.get("role_id") not in (None,"") else None
                    conversation_id = int(body["conversation_id"]) if body.get("conversation_id") not in (None,"") else None
                    source_message_id = int(body["source_message_id"]) if body.get("source_message_id") not in (None,"") else None
                    due_at = float(body["due_at"]) if body.get("due_at") not in (None,"") else None
                except (TypeError, ValueError): return handler._json({"error": "待續想法關聯資料無效"}, 400)
                if role_id is not None and not con.execute("SELECT 1 FROM roles WHERE id=?", (role_id,)).fetchone():
                    return handler._json({"error": "角色不存在"}, 404)
                if conversation_id is not None and not con.execute("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)).fetchone():
                    return handler._json({"error": "對話不存在"}, 404)
                if source_message_id is not None and not con.execute("SELECT 1 FROM messages WHERE id=? AND (? IS NULL OR conversation_id=?)",
                                                                      (source_message_id,conversation_id,conversation_id)).fetchone():
                    return handler._json({"error": "來源訊息不存在或不屬於指定對話"}, 404)
                if due_at is not None and (not math.isfinite(due_at) or due_at < 0 or due_at > 4102444800):
                    return handler._json({"error": "提醒時間無效"}, 400)
                cur = con.execute("INSERT INTO mobicus_pending_thoughts(role_id,conversation_id,title,detail,due_at,source_message_id) VALUES(?,?,?,?,?,?)",
                                  (role_id,conversation_id,title,detail,due_at,source_message_id))
                con.commit()
                return handler._json({"ok": True, "id": cur.lastrowid}, 201)
            try: thought_id = int(body.get("id"))
            except (TypeError, ValueError): return handler._json({"error": "待續想法 ID 無效"}, 400)
            row = con.execute("SELECT * FROM mobicus_pending_thoughts WHERE id=?", (thought_id,)).fetchone()
            if not row: return handler._json({"error": "待續想法不存在"}, 404)
            if action == "update":
                fields, values = [], []
                if "title" in body:
                    title = str(body.get("title") or "").strip()[:200]
                    if not title: return handler._json({"error": "標題不可留空"}, 400)
                    fields.append("title=?"); values.append(title)
                if "detail" in body:
                    fields.append("detail=?"); values.append(str(body.get("detail") or "").strip()[:4000])
                if "due_at" in body:
                    try: due = float(body["due_at"]) if body["due_at"] not in (None,"") else None
                    except (TypeError,ValueError): return handler._json({"error": "提醒時間無效"}, 400)
                    if due is not None and (not math.isfinite(due) or due < 0 or due > 4102444800):
                        return handler._json({"error": "提醒時間無效"}, 400)
                    fields.append("due_at=?"); values.append(due)
                if not fields: return handler._json({"error": "沒有可更新欄位"}, 400)
                fields.append("updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')")
                con.execute("UPDATE mobicus_pending_thoughts SET "+",".join(fields)+" WHERE id=?",tuple(values)+(thought_id,))
                con.commit()
                return handler._json({"ok": True})
            if action in ("complete","cancel"):
                status = "completed" if action == "complete" else "cancelled"
                con.execute("UPDATE mobicus_pending_thoughts SET status=?,completed_at=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                            (status,time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if status == "completed" else None,thought_id))
                con.commit()
                return handler._json({"ok": True, "status": status})
            return handler._json({"error": "待續想法操作無效"}, 400)
        finally:
            con.close()

    if path == "/api/mobicus/daily-experiences":
        body = _json_body(handler)
        try:
            experience_date = _date(body.get("date"))
            role_id = int(body["role_id"]) if body.get("role_id") not in (None,"") else None
            conversation_id = int(body["conversation_id"]) if body.get("conversation_id") not in (None,"") else None
            segment_no = int(body.get("segment_no") or 1)
            source_start = int(body["source_start_msg_id"]) if body.get("source_start_msg_id") not in (None,"") else None
            source_end = int(body["source_end_msg_id"]) if body.get("source_end_msg_id") not in (None,"") else None
        except (TypeError, ValueError) as exc:
            return handler._json({"error": "體驗紀錄日期或關聯 ID 無效"}, 400)
        title = str(body.get("title") or "").strip()[:160]
        summary = str(body.get("summary") or "").strip()[:12000]
        if not title or not summary or segment_no < 1 or segment_no > 1000:
            return handler._json({"error": "體驗標題、摘要或分段編號無效"}, 400)
        if source_start is not None and source_end is not None and source_start > source_end:
            return handler._json({"error": "來源訊息範圍無效"}, 400)
        con = db()
        try:
            if role_id is not None and not con.execute("SELECT 1 FROM roles WHERE id=?", (role_id,)).fetchone():
                return handler._json({"error": "角色不存在"}, 404)
            if conversation_id is not None and not con.execute("SELECT 1 FROM conversations WHERE id=?", (conversation_id,)).fetchone():
                return handler._json({"error": "對話不存在"}, 404)
            for mid in (source_start, source_end):
                if mid is not None and not con.execute("SELECT 1 FROM messages WHERE id=? AND (? IS NULL OR conversation_id=?)",
                                                        (mid,conversation_id,conversation_id)).fetchone():
                    return handler._json({"error": "來源訊息不存在或不屬於指定對話"}, 404)
            cur = con.execute("INSERT INTO mobicus_daily_experiences(experience_date,role_id,conversation_id,segment_no,title,summary,source_start_msg_id,source_end_msg_id) VALUES(?,?,?,?,?,?,?,?)",
                              (experience_date,role_id,conversation_id,segment_no,title,summary,source_start,source_end))
            con.commit()
            return handler._json({"ok": True, "id": cur.lastrowid}, 201)
        finally:
            con.close()


    return False
