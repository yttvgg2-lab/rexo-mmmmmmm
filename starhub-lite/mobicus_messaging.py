"""Mobicus messaging receipts, quoting helpers and no-reply follow-ups.

Additive SQLite tables only. Follow-up delivery is performed by the app's
background worker, so it still runs while the browser is closed.
"""
import json
import os
import time
from urllib.parse import parse_qs, urlparse


def _valid_push_endpoint(endpoint):
    """Accept HTTPS push endpoints only on known provider domains and port 443."""
    try:
        parsed = urlparse(str(endpoint or "").strip())
        host = (parsed.hostname or "").lower().rstrip(".")
        allowed = ("push.apple.com", "fcm.googleapis.com",
                   "push.services.mozilla.com", "notify.windows.com")
        return bool(
            parsed.scheme == "https"
            and host
            and any(host == domain or host.endswith("." + domain) for domain in allowed)
            and parsed.port in (None, 443)
            and not parsed.username
            and not parsed.password
            and not parsed.fragment
        )
    except (TypeError, ValueError):
        return False


def init_db(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS mobicus_message_receipts (
      message_id INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
      delivered_at REAL,
      read_at REAL
    );
    CREATE TABLE IF NOT EXISTS mobicus_followups (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      conversation_id INTEGER NOT NULL,
      source_message_id INTEGER NOT NULL UNIQUE,
      due_at REAL NOT NULL,
      status TEXT NOT NULL DEFAULT 'pending',
      delivered_message_id INTEGER,
      created_at REAL NOT NULL,
      delivered_at REAL
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_followups_due
      ON mobicus_followups(status, due_at);
    CREATE TABLE IF NOT EXISTS mobicus_message_settings (
      key TEXT PRIMARY KEY,
      value TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS mobicus_push_subscriptions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      endpoint TEXT NOT NULL UNIQUE,
      subscription_json TEXT NOT NULL,
      user_agent TEXT NOT NULL DEFAULT '',
      created_at REAL NOT NULL,
      updated_at REAL NOT NULL,
      last_success_at REAL
    );
    INSERT OR IGNORE INTO mobicus_message_settings(key,value) VALUES
      ('followup_enabled','1'), ('followup_delay_seconds','1800');
    """)
    # Backfill delivery timestamps for existing messages without changing their content.
    con.execute(
        "INSERT OR IGNORE INTO mobicus_message_receipts(message_id,delivered_at) "
        "SELECT id,CAST(strftime('%s',created_at) AS REAL) FROM messages")
    con.commit()


def mark_delivered(con, message_id):
    con.execute(
        "INSERT INTO mobicus_message_receipts(message_id,delivered_at) VALUES(?,?) "
        "ON CONFLICT(message_id) DO UPDATE SET delivered_at=COALESCE(delivered_at,excluded.delivered_at)",
        (int(message_id), time.time()))


def cancel_followups_for_conversation(con, conversation_id):
    con.execute(
        "UPDATE mobicus_followups SET status='cancelled' "
        "WHERE conversation_id=? AND status='pending'", (int(conversation_id),))


def handle_get(handler, path, db):
    if path == "/api/mobicus/push/config":
        ready = bool(os.environ.get("MOBICUS_VAPID_PUBLIC_KEY")
                     and os.environ.get("MOBICUS_VAPID_PRIVATE_KEY")
                     and os.environ.get("MOBICUS_VAPID_SUBJECT"))
        try:
            import importlib.util
            library_available = importlib.util.find_spec("pywebpush") is not None
        except Exception:
            library_available = False
        return handler._json({
            "enabled": ready and library_available,
            "reason": "pywebpush_not_installed" if ready and not library_available else
                      ("vapid_not_configured" if not ready else ""),
            "public_key": os.environ.get("MOBICUS_VAPID_PUBLIC_KEY", "") if ready else ""
        })

    if path == "/api/mobicus/messages/lookup":
        q = parse_qs(urlparse(handler.path).query)
        try:
            mid = int((q.get("id") or ["0"])[0])
        except (TypeError, ValueError):
            return handler._json({"error": "訊息 ID 無效"}, 400)
        con = db()
        try:
            row = con.execute(
                "SELECT id,conversation_id,role,content,created_at FROM messages "
                "WHERE id=? AND archived=0", (mid,)).fetchone()
            return handler._json({"message": dict(row)} if row else {"error": "訊息不存在"}, 200 if row else 404)
        finally:
            con.close()

    if path == "/api/mobicus/messages/settings":
        con = db()
        try:
            values = {r["key"]: r["value"] for r in con.execute(
                "SELECT key,value FROM mobicus_message_settings")}
            return handler._json({
                "followup_enabled": values.get("followup_enabled", "1") == "1",
                "followup_delay_seconds": int(values.get("followup_delay_seconds", "1800"))
            })
        finally:
            con.close()

    if path == "/api/mobicus/messages/search":
        q = (parse_qs(urlparse(handler.path).query).get("q") or [""])[0].strip()[:160]
        if not q:
            return handler._json({"results": []})
        con = db()
        try:
            rows = con.execute(
                "SELECT m.id,m.conversation_id,m.role,m.content,m.created_at,c.title "
                "FROM messages m JOIN conversations c ON c.id=m.conversation_id "
                "WHERE m.archived=0 AND m.content LIKE ? "
                "ORDER BY m.id DESC LIMIT 40", ("%" + q + "%",)).fetchall()
            return handler._json({"results": [dict(r) for r in rows]})
        finally:
            con.close()
    return False


def handle_post(handler, path, db):
    if path == "/api/mobicus/push/subscribe":
        body = handler._body()
        subscription = body.get("subscription")
        if not isinstance(subscription, dict):
            return handler._json({"error": "推播訂閱資料無效"}, 400)
        endpoint = str(subscription.get("endpoint") or "").strip()
        if len(endpoint) > 2048:
            return handler._json({"error": "推播端點過長"}, 400)
        if not _valid_push_endpoint(endpoint):
            return handler._json({"error": "推播服務端點不受支援"}, 400)
        keys = subscription.get("keys") if isinstance(subscription.get("keys"), dict) else {}
        if not keys.get("p256dh") or not keys.get("auth"):
            return handler._json({"error": "推播加密金鑰缺失"}, 400)
        now = time.time()
        con = db()
        try:
            con.execute(
                "INSERT INTO mobicus_push_subscriptions(endpoint,subscription_json,user_agent,created_at,updated_at) "
                "VALUES(?,?,?,?,?) ON CONFLICT(endpoint) DO UPDATE SET "
                "subscription_json=excluded.subscription_json,user_agent=excluded.user_agent,updated_at=excluded.updated_at",
                (endpoint, json.dumps(subscription, ensure_ascii=False),
                 str(handler.headers.get("User-Agent") or "")[:300], now, now))
            con.commit()
            return handler._json({"ok": True})
        finally:
            con.close()

    if path == "/api/mobicus/push/unsubscribe":
        body = handler._body()
        endpoint = str(body.get("endpoint") or "").strip()
        if not endpoint:
            return handler._json({"error": "推播端點缺失"}, 400)
        con = db()
        try:
            cur = con.execute("DELETE FROM mobicus_push_subscriptions WHERE endpoint=?", (endpoint,))
            con.commit()
            return handler._json({"ok": True, "removed": cur.rowcount > 0})
        finally:
            con.close()

    if path == "/api/mobicus/messages/read":
        body = handler._body()
        raw_ids = body.get("message_ids")
        if not isinstance(raw_ids, list):
            raw_ids = [body.get("message_id")]
        ids = []
        for value in raw_ids[:80]:
            try:
                mid = int(value)
                if mid > 0:
                    ids.append(mid)
            except (TypeError, ValueError):
                continue
        if not ids:
            return handler._json({"ok": True, "marked": 0})
        con = db()
        try:
            now = time.time()
            marked = 0
            for mid in set(ids):
                row = con.execute(
                    "SELECT id,conversation_id,role,meta_json FROM messages WHERE id=? AND archived=0",
                    (mid,)).fetchone()
                if not row or row["role"] != "assistant":
                    continue
                try:
                    meta = json.loads(row["meta_json"] or "{}")
                except Exception:
                    meta = {}
                cur = con.execute(
                    "INSERT INTO mobicus_message_receipts(message_id,delivered_at,read_at) VALUES(?,?,?) "
                    "ON CONFLICT(message_id) DO UPDATE SET read_at=COALESCE(read_at,excluded.read_at)",
                    (mid, now, now))
                if cur.rowcount:
                    marked += 1
                    if meta.get("mobicus_followup"):
                        continue
                    enabled = con.execute(
                        "SELECT value FROM mobicus_message_settings WHERE key='followup_enabled'").fetchone()
                    delay = con.execute(
                        "SELECT value FROM mobicus_message_settings WHERE key='followup_delay_seconds'").fetchone()
                    if not enabled or enabled["value"] == "1":
                        seconds = max(300, min(86400, int(delay["value"] if delay else 1800)))
                        later_user = con.execute(
                            "SELECT 1 FROM messages WHERE conversation_id=? AND role='user' "
                            "AND id>? AND archived=0 LIMIT 1", (row["conversation_id"], mid)).fetchone()
                        if not later_user:
                            con.execute(
                                "INSERT OR IGNORE INTO mobicus_followups(conversation_id,source_message_id,due_at,created_at) "
                                "VALUES(?,?,?,?)", (row["conversation_id"], mid, now + seconds, now))
            con.commit()
            return handler._json({"ok": True, "marked": marked})
        finally:
            con.close()

    if path == "/api/mobicus/messages/settings":
        body = handler._body()
        enabled = body.get("followup_enabled")
        delay = body.get("followup_delay_seconds")
        con = db()
        try:
            if enabled is not None:
                con.execute(
                    "INSERT INTO mobicus_message_settings(key,value) VALUES('followup_enabled',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    ("1" if bool(enabled) else "0",))
                if not bool(enabled):
                    con.execute("UPDATE mobicus_followups SET status='cancelled' WHERE status='pending'")
            if delay is not None:
                try:
                    seconds = int(delay)
                except (TypeError, ValueError):
                    return handler._json({"error": "提醒間隔必須是整數秒"}, 400)
                if seconds < 300 or seconds > 86400:
                    return handler._json({"error": "提醒間隔需介乎 5 分鐘至 24 小時"}, 400)
                con.execute(
                    "INSERT INTO mobicus_message_settings(key,value) VALUES('followup_delay_seconds',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(seconds),))
            con.commit()
            return handler._json({"ok": True})
        finally:
            con.close()
    return False


def send_push_notifications(db, title, body, url='/', tag='mobicus'):
    """Send visible Web Push notifications when VAPID is configured; safe no-op otherwise."""
    public_key = os.environ.get('MOBICUS_VAPID_PUBLIC_KEY', '')
    private_key = os.environ.get('MOBICUS_VAPID_PRIVATE_KEY', '')
    subject = os.environ.get('MOBICUS_VAPID_SUBJECT', '')
    if not (public_key and private_key and subject):
        return {'sent': 0, 'disabled': True}
    try:
        from pywebpush import webpush
    except Exception:
        return {'sent': 0, 'disabled': True, 'error': 'pywebpush_not_installed'}
    con = db()
    try:
        rows = con.execute('SELECT id,endpoint,subscription_json FROM mobicus_push_subscriptions').fetchall()
    finally:
        con.close()
    sent = removed = failed = 0
    payload = json.dumps({'title': str(title)[:100], 'body': str(body)[:240],
                          'url': str(url)[:500], 'tag': str(tag)[:100]}, ensure_ascii=False)
    for row in rows:
        try:
            webpush(subscription_info=json.loads(row['subscription_json']), data=payload,
                    vapid_private_key=private_key, vapid_claims={'sub': subject}, ttl=3600, timeout=8)
            con = db()
            con.execute('UPDATE mobicus_push_subscriptions SET last_success_at=?,updated_at=? WHERE id=?',
                        (time.time(), time.time(), row['id']))
            con.commit()
            con.close()
            sent += 1
        except Exception as exc:
            status = getattr(exc, 'status_code', None)
            if status in (404, 410):
                con = db()
                con.execute('DELETE FROM mobicus_push_subscriptions WHERE id=?', (row['id'],))
                con.commit()
                con.close()
                removed += 1
            else:
                failed += 1
    return {'sent': sent, 'removed': removed, 'failed': failed}

def process_due_followups(db):
    """Create at most one gentle assistant check-in for each read message."""
    con = db()
    try:
        now = time.time()
        rows = con.execute(
            "SELECT f.*,m.content AS source_content FROM mobicus_followups f "
            "JOIN messages m ON m.id=f.source_message_id "
            "WHERE f.status='pending' AND f.due_at<=? ORDER BY f.due_at LIMIT 20",
            (now,)).fetchall()
        sent = 0
        for row in rows:
            newer_user = con.execute(
                "SELECT 1 FROM messages WHERE conversation_id=? AND role='user' "
                "AND id>? AND archived=0 LIMIT 1",
                (row["conversation_id"], row["source_message_id"])).fetchone()
            if newer_user:
                con.execute("UPDATE mobicus_followups SET status='cancelled' WHERE id=?", (row["id"],))
                continue
            # Prevent duplicate reminders if another assistant reply arrived meanwhile.
            newer_assistant = con.execute(
                "SELECT 1 FROM messages WHERE conversation_id=? AND role='assistant' "
                "AND id>? AND archived=0 LIMIT 1",
                (row["conversation_id"], row["source_message_id"])).fetchone()
            if newer_assistant:
                con.execute("UPDATE mobicus_followups SET status='cancelled' WHERE id=?", (row["id"],))
                continue
            content = "我剛才那段訊息你看過了。你不用急著回覆；如果有哪裡不清楚，或想先放一放，都可以跟我說。"
            meta = json.dumps({"mobicus_followup": True, "reply_to_message_id": row["source_message_id"]})
            cur = con.execute(
                "INSERT INTO messages(conversation_id,role,content,meta_json) VALUES(?, 'assistant', ?, ?)",
                (row["conversation_id"], content, meta))
            mid = cur.lastrowid
            mark_delivered(con, mid)
            con.execute(
                "UPDATE conversations SET updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                (row["conversation_id"],))
            con.execute(
                "UPDATE mobicus_followups SET status='delivered',delivered_message_id=?,delivered_at=? WHERE id=?",
                (mid, now, row["id"]))
            sent += 1
        con.commit()
        if sent:
            send_push_notifications(db, 'Mobicus 有一則新訊息',
                                    '我剛才那段訊息你看過了。你不用急著回覆。',
                                    '/', 'mobicus-followup')
        return sent
    finally:
        con.close()
