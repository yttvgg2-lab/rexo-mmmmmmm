"""Mobicus feature APIs: groups, proactive events (Knock), and nutrition logs.

This module is intentionally additive: it uses separate tables and never rewrites
existing Mobicus conversations, memory, roles, clock items, or provider settings.
"""
import json
import re
import time
from datetime import date
from urllib.parse import parse_qs, urlparse


def init_db(con):
    con.executescript("""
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
    event_cols = {r["name"] for r in con.execute("PRAGMA table_info(mobicus_knock_events)")}
    if "push_sent_at" not in event_cols:
        con.execute("ALTER TABLE mobicus_knock_events ADD COLUMN push_sent_at REAL")
    con.commit()


def process_due_knock_pushes(db):
    """Return due, delivered Knock events that have not yet been pushed."""
    con = db()
    try:
        now = time.time()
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
        if author_type not in ("user", "assistant", "system"):
            return handler._json({"error": "author_type 無效"}, 400)
        if not content or not author_name:
            return handler._json({"error": "訊息內容不可留空"}, 400)
        con = db()
        try:
            if not con.execute("SELECT id FROM mobicus_groups WHERE id=?", (gid,)).fetchone():
                return handler._json({"error": "group not found"}, 404)
            con.execute("INSERT INTO mobicus_group_messages(group_id,author_type,author_name,role_id,content) VALUES(?,?,?,?,?)",
                        (gid, author_type, author_name, int(role_id) if role_id else None, content))
            con.execute("UPDATE mobicus_groups SET updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?", (gid,))
            con.commit()
            row = con.execute("SELECT * FROM mobicus_group_messages WHERE id=last_insert_rowid()").fetchone()
            return handler._json({"ok": True, "message": dict(row)}, 201)
        except (TypeError, ValueError):
            return handler._json({"error": "role_id 無效"}, 400)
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

    return False
