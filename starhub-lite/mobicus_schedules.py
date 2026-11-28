"""Scheduled, character-aware proactive messages for Mobicus."""
import json
import re
import time
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def init_db(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS mobicus_character_schedules (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      role_id INTEGER NOT NULL,
      conversation_id INTEGER NOT NULL,
      title TEXT NOT NULL,
      instruction TEXT NOT NULL DEFAULT '',
      time_local TEXT NOT NULL,
      timezone TEXT NOT NULL DEFAULT 'Asia/Singapore',
      weekdays_json TEXT NOT NULL DEFAULT '[0,1,2,3,4,5,6]',
      quiet_start TEXT NOT NULL DEFAULT '22:00',
      quiet_end TEXT NOT NULL DEFAULT '08:00',
      enabled INTEGER NOT NULL DEFAULT 1,
      last_run_local_date TEXT,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_character_schedules_enabled
      ON mobicus_character_schedules(enabled,time_local);
    CREATE TABLE IF NOT EXISTS mobicus_character_schedule_runs (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      schedule_id INTEGER NOT NULL REFERENCES mobicus_character_schedules(id) ON DELETE CASCADE,
      local_date TEXT NOT NULL,
      status TEXT NOT NULL,
      message_id INTEGER,
      detail TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      UNIQUE(schedule_id,local_date)
    );
    """)
    con.commit()


def _time(value, label):
    value=str(value or "")
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value):
        raise ValueError(label+" must use HH:MM")
    return value


def _quiet(value,start,end):
    if start < end:
        return start <= value < end
    return value >= start or value < end


def _body(handler):
    value=handler._body()
    return value if isinstance(value,dict) else {}


def handle_get(handler,path,db):
    if path!="/api/mobicus/character-schedules":
        return False
    con=db()
    try:
        rows=con.execute(
            "SELECT s.*,r.name AS role_name FROM mobicus_character_schedules s "
            "LEFT JOIN roles r ON r.id=s.role_id ORDER BY s.enabled DESC,s.time_local,s.id").fetchall()
        items=[]
        for row in rows:
            item=dict(row)
            try:item["weekdays"]=json.loads(item.pop("weekdays_json") or "[]")
            except Exception:item["weekdays"]=[]
            items.append(item)
        runs=[dict(r) for r in con.execute(
            "SELECT * FROM mobicus_character_schedule_runs ORDER BY id DESC LIMIT 20").fetchall()]
        return handler._json({"schedules":items,"recent_runs":runs})
    finally:
        con.close()


def handle_post(handler,path,db):
    if path!="/api/mobicus/character-schedules":
        return False
    body=_body(handler)
    action=str(body.get("action") or "create")
    con=db()
    try:
        if action=="create":
            try:
                role_id=int(body.get("role_id"))
                conversation_id=int(body.get("conversation_id"))
                time_local=_time(body.get("time_local"),"Schedule time")
                quiet_start=_time(body.get("quiet_start") or "22:00","Quiet start")
                quiet_end=_time(body.get("quiet_end") or "08:00","Quiet end")
                timezone_name=str(body.get("timezone") or "Asia/Singapore")
                ZoneInfo(timezone_name)
            except (TypeError,ValueError,ZoneInfoNotFoundError) as exc:
                return handler._json({"error":"Invalid role, conversation, time or IANA timezone: "+str(exc)},400)
            if _quiet(time_local,quiet_start,quiet_end):
                return handler._json({"error":"Schedule time falls inside quiet hours"},400)
            if not con.execute("SELECT 1 FROM roles WHERE id=? AND active=1",(role_id,)).fetchone():
                return handler._json({"error":"Character not found"},404)
            conversation=con.execute("SELECT role_id FROM conversations WHERE id=?",(conversation_id,)).fetchone()
            if not conversation:
                return handler._json({"error":"Conversation not found"},404)
            conversation_role=conversation["role_id"]
            if conversation_role is None:
                first_role=con.execute("SELECT id FROM roles WHERE active=1 ORDER BY id LIMIT 1").fetchone()
                conversation_role=first_role["id"] if first_role else None
            if conversation_role != role_id:
                return handler._json({"error":"Choose a conversation that belongs to this character"},400)
            days=body.get("weekdays",[0,1,2,3,4,5,6])
            if not isinstance(days,list) or not days:
                return handler._json({"error":"Choose at least one weekday"},400)
            try: days=sorted(set(int(x) for x in days))
            except (TypeError,ValueError): return handler._json({"error":"Invalid weekdays"},400)
            if any(x<0 or x>6 for x in days):
                return handler._json({"error":"Weekdays must be 0-6 (Sunday-Saturday)"},400)
            title=str(body.get("title") or "Character check-in").strip()[:120]
            instruction=str(body.get("instruction") or "").strip()[:1500]
            if not title:
                return handler._json({"error":"Schedule title is required"},400)
            cur=con.execute(
                "INSERT INTO mobicus_character_schedules(role_id,conversation_id,title,instruction,time_local,"
                "timezone,weekdays_json,quiet_start,quiet_end) VALUES(?,?,?,?,?,?,?,?,?)",
                (role_id,conversation_id,title,instruction,time_local,timezone_name,
                 json.dumps(days),quiet_start,quiet_end))
            con.commit()
            return handler._json({"ok":True,"id":cur.lastrowid},201)
        if action in ("toggle","delete"):
            try:schedule_id=int(body.get("id"))
            except (TypeError,ValueError):return handler._json({"error":"Invalid schedule id"},400)
            exists=con.execute("SELECT id FROM mobicus_character_schedules WHERE id=?",(schedule_id,)).fetchone()
            if not exists:return handler._json({"error":"Schedule not found"},404)
            if action=="delete":
                con.execute("DELETE FROM mobicus_character_schedules WHERE id=?",(schedule_id,))
            else:
                con.execute("UPDATE mobicus_character_schedules SET enabled=CASE WHEN enabled=1 THEN 0 ELSE 1 END,"
                            "updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",(schedule_id,))
            con.commit()
            return handler._json({"ok":True})
        return handler._json({"error":"Unknown schedule action"},400)
    finally:
        con.close()


def process_due_schedules(db,generate_message,record_event=None,push_sender=None,now=None):
    """Deliver at most one due scheduled message per tick, using local schedule time."""
    now=now or datetime.now(timezone.utc)
    if now.tzinfo is None:now=now.replace(tzinfo=timezone.utc)
    con=db()
    try:
        schedules=con.execute("SELECT * FROM mobicus_character_schedules WHERE enabled=1 ORDER BY time_local,id").fetchall()
        for row in schedules:
            item=dict(row)
            local=None
            zone=None
            try:
                zone=ZoneInfo(item["timezone"])
                local=now.astimezone(zone)
                local_date=local.date().isoformat()
                weekday=(local.weekday()+1)%7
                days=json.loads(item.get("weekdays_json") or "[0,1,2,3,4,5,6]")
                if weekday not in days or local.strftime("%H:%M")<item["time_local"]:
                    continue
                if _quiet(local.strftime("%H:%M"),item["quiet_start"],item["quiet_end"]):
                    continue
                if item.get("last_run_local_date")==local_date:
                    continue
                recent=con.execute(
                    "SELECT created_at FROM messages WHERE conversation_id=? AND role='user' AND archived=0 "
                    "ORDER BY id DESC LIMIT 1",(item["conversation_id"],)).fetchone()
                if recent and recent["created_at"]:
                    try:
                        stamp=datetime.strptime(recent["created_at"],"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                        if (now-stamp).total_seconds()<900:
                            con.execute(
                                "INSERT OR IGNORE INTO mobicus_character_schedule_runs(schedule_id,local_date,status,detail) "
                                "VALUES(?,?,'skipped_active','User was recently active')",(item["id"],local_date))
                            con.execute("UPDATE mobicus_character_schedules SET last_run_local_date=? WHERE id=?",
                                        (local_date,item["id"]))
                            con.commit()
                            continue
                    except ValueError:pass
                # Claim the schedule/date before calling the model. The unique key
                # prevents two workers from generating and delivering the same event.
                # A stale processing claim can be retried after a worker crash.
                now_utc=now.astimezone(timezone.utc)
                now_stamp=now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
                stale_before=(now_utc-timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
                prior=con.execute(
                    "SELECT status,created_at FROM mobicus_character_schedule_runs WHERE schedule_id=? AND local_date=?",
                    (item["id"],local_date)).fetchone()
                if prior and prior["status"] in ("delivered","skipped_active","skipped_empty"):
                    con.execute("UPDATE mobicus_character_schedules SET last_run_local_date=? WHERE id=?",
                                (local_date,item["id"]))
                    con.commit()
                    continue
                if prior and prior["status"]=="processing":
                    claimed=con.execute(
                        "UPDATE mobicus_character_schedule_runs SET created_at=?,detail='Recovered stale worker claim' "
                        "WHERE schedule_id=? AND local_date=? AND status='processing' AND created_at<?",
                        (now_stamp,item["id"],local_date,stale_before))
                    if claimed.rowcount!=1:
                        con.commit()
                        continue
                elif prior and prior["status"]=="failed":
                    claimed=con.execute(
                        "UPDATE mobicus_character_schedule_runs SET status='processing',created_at=?,detail='' "
                        "WHERE schedule_id=? AND local_date=? AND status='failed'",
                        (now_stamp,item["id"],local_date))
                    if claimed.rowcount!=1:
                        con.commit()
                        continue
                elif not prior:
                    claimed=con.execute(
                        "INSERT OR IGNORE INTO mobicus_character_schedule_runs(schedule_id,local_date,status,created_at) "
                        "VALUES(?,?,'processing',?)",(item["id"],local_date,now_stamp))
                    if claimed.rowcount!=1:
                        con.commit()
                        continue
                else:
                    con.commit()
                    continue
                con.commit()
                content=str(generate_message(item) or "").strip()
                content=re.sub(r"\x60\x60\x60mobicus_thoughts[\s\S]*?\x60\x60\x60","",content,flags=re.I).strip()
                content=re.sub(r"\[\[\s*THOUGHT\s*:.*?\]\]","",content,flags=re.I|re.S).strip()
                if not content:
                    con.execute(
                        "INSERT INTO mobicus_character_schedule_runs(schedule_id,local_date,status,detail) "
                        "VALUES(?,?,'skipped_empty','AI returned no message') "
                        "ON CONFLICT(schedule_id,local_date) DO UPDATE SET status='skipped_empty',detail=excluded.detail",
                        (item["id"],local_date))
                    con.execute("UPDATE mobicus_character_schedules SET last_run_local_date=? WHERE id=?",
                                (local_date,item["id"]))
                    con.commit()
                    continue
                content=content[:4000]
                meta=json.dumps({"mobicus_proactive":True,"schedule_id":item["id"],
                                 "role_id":item["role_id"]},ensure_ascii=False)
                cur=con.execute(
                    "INSERT INTO messages(conversation_id,role,content,meta_json) VALUES(?,'assistant',?,?)",
                    (item["conversation_id"],content,meta))
                message_id=cur.lastrowid
                con.execute(
                    "INSERT INTO mobicus_message_receipts(message_id,delivered_at) VALUES(?,?) "
                    "ON CONFLICT(message_id) DO UPDATE SET delivered_at=COALESCE(delivered_at,excluded.delivered_at)",
                    (message_id,time.time()))
                con.execute(
                    "INSERT INTO mobicus_character_schedule_runs(schedule_id,local_date,status,message_id) "
                    "VALUES(?,?,'delivered',?) ON CONFLICT(schedule_id,local_date) DO UPDATE SET "
                    "status='delivered',message_id=excluded.message_id,detail=''",
                    (item["id"],local_date,message_id))
                con.execute(
                    "UPDATE mobicus_character_schedules SET last_run_local_date=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') "
                    "WHERE id=?",(local_date,item["id"]))
                con.execute(
                    "UPDATE conversations SET updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE id=?",
                    (item["conversation_id"],))
                if record_event:
                    record_event(con,item,message_id,local_date)
                con.commit()
                if push_sender:
                    try: push_sender(db,"Mobicus · "+item["title"],content[:180],"/","mobicus-schedule-"+str(item["id"]))
                    except Exception: pass
                return {"status":"delivered","schedule_id":item["id"],"message_id":message_id,
                        "local_date":local_date}
            except Exception as exc:
                try:
                    con.rollback()
                    if local:
                        local_date=local.date().isoformat()
                    else:
                        local_date=now.date().isoformat()
                    con.execute(
                        "INSERT INTO mobicus_character_schedule_runs(schedule_id,local_date,status,detail) "
                        "VALUES(?,?,'failed',?) ON CONFLICT(schedule_id,local_date) DO UPDATE SET "
                        "status='failed',detail=excluded.detail",
                        (item["id"],local_date,str(exc)[:1000]))
                    con.commit()
                except Exception:pass
                continue
        return {"status":"idle"}
    finally:
        con.close()
