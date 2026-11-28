"""Low-cost daily experience compaction for Mobicus conversations.

The worker summarizes visible messages only. It never reads or stores hidden
model reasoning. It creates rolling experience segments during the day and
aggregates the previous local day after 04:00.
"""
import json
import re
from datetime import datetime, date, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import parse_qs, urlparse


DEFAULT_TIMEZONE = "Asia/Singapore"
CHUNK_SIZE = 20
SUMMARY_SYSTEM = """你是 Mobicus 的對話經驗整理器。只根據提供的使用者及 AI 可見訊息整理。
輸出繁體中文、精簡而有用的經驗摘要，保留具體事件、決定、偏好、承諾、未完成事項和重要情緒脈絡。
不要虛構；不確定就省略。不要輸出或推測隱藏思考。只輸出摘要正文，不要 JSON 或 Markdown 標題。"""


def init_db(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS mobicus_compaction_jobs (
      local_date TEXT NOT NULL,
      conversation_id INTEGER NOT NULL,
      last_message_id INTEGER NOT NULL DEFAULT 0,
      status TEXT NOT NULL DEFAULT 'open',
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      PRIMARY KEY(local_date,conversation_id)
    );
    CREATE TABLE IF NOT EXISTS mobicus_compaction_days (
      local_date TEXT PRIMARY KEY,
      status TEXT NOT NULL DEFAULT 'processing',
      aggregate_entry_id INTEGER,
      last_error TEXT NOT NULL DEFAULT '',
      completed_at TEXT
    );
    """)
    con.commit()


def _timezone(con):
    row = con.execute("SELECT v FROM settings WHERE k='mobicus_timezone'").fetchone()
    value = (row["v"] if row else "") or DEFAULT_TIMEZONE
    try:
        return value, ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        return DEFAULT_TIMEZONE, ZoneInfo(DEFAULT_TIMEZONE)


def _utc_range(day, zone):
    start = datetime.combine(day, time.min, tzinfo=zone).astimezone(timezone.utc)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ")


def _summarize(llm_chat, messages, model=None):
    content = []
    for row in messages:
        who = "使用者" if row["role"] == "user" else "Mobicus"
        text = str(row["content"] or "").strip()
        if text:
            content.append(f"{who}：{text[:2500]}")
    if not content:
        return ""
    prompt = "請整理以下一段對話：\n\n" + "\n".join(content)
    kwargs = {"temperature": 0.2, "max_tokens": 650}
    if model:
        kwargs["model"] = model
    result = llm_chat([{"role":"system","content":SUMMARY_SYSTEM},
                       {"role":"user","content":prompt}], **kwargs)
    result = re.sub(r"^\s*(摘要|總結)[:：]\s*", "", str(result or "").strip())
    if not result:
        raise ValueError("AI returned an empty experience summary")
    return result[:6000]


def process_compaction_tick(db, llm_chat, now=None):
    """Process at most one LLM chunk per call; safe to call from a short worker loop."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    con = db()
    day_text = ""
    try:
        timezone_name, zone = _timezone(con)
        local_now = now.astimezone(zone)
        today = local_now.date()
        finalize_yesterday = local_now.hour >= 4
        yesterday = today - timedelta(days=1)
        yesterday_state = con.execute(
            "SELECT status FROM mobicus_compaction_days WHERE local_date=?",
            (yesterday.isoformat(),)).fetchone() if finalize_yesterday else None
        if finalize_yesterday and not (yesterday_state and yesterday_state["status"] == "completed"):
            target_day = yesterday
            finalize_day = True
        else:
            target_day = today
            finalize_day = False
        day_text = target_day.isoformat()
        day_state = con.execute(
            "SELECT status FROM mobicus_compaction_days WHERE local_date=?", (day_text,)).fetchone()
        if day_state and day_state["status"] == "completed":
            return {"status":"idle","date":day_text,"timezone":timezone_name}

        start_utc, end_utc = _utc_range(target_day, zone)
        conversations = con.execute(
            "SELECT DISTINCT conversation_id FROM messages WHERE archived=0 "
            "AND created_at>=? AND created_at<? ORDER BY conversation_id",
            (start_utc,end_utc)).fetchall()
        for item in conversations:
            con.execute(
                "INSERT OR IGNORE INTO mobicus_compaction_jobs(local_date,conversation_id) VALUES(?,?)",
                (day_text,int(item["conversation_id"])))
        con.execute(
            "INSERT OR IGNORE INTO mobicus_compaction_days(local_date,status) VALUES(?,'processing')",
            (day_text,))
        con.commit()

        jobs = con.execute(
            "SELECT * FROM mobicus_compaction_jobs WHERE local_date=? AND status='open' "
            "ORDER BY conversation_id", (day_text,)).fetchall()
        for job in jobs:
            rows = con.execute(
                "SELECT id,role,content FROM messages WHERE conversation_id=? AND archived=0 "
                "AND created_at>=? AND created_at<? AND id>? ORDER BY id LIMIT ?",
                (job["conversation_id"],start_utc,end_utc,job["last_message_id"],CHUNK_SIZE)).fetchall()
            if rows and (finalize_day or len(rows) >= CHUNK_SIZE):
                model_row = con.execute(
                    "SELECT v FROM settings WHERE k='mobicus_compaction_model'").fetchone()
                model = (model_row["v"] if model_row else "") or None
                summary = _summarize(llm_chat, rows, model)
                segment_no = con.execute(
                    "SELECT COALESCE(MAX(segment_no),0)+1 n FROM mobicus_daily_experiences "
                    "WHERE experience_date=? AND conversation_id=?",
                    (day_text,job["conversation_id"])).fetchone()["n"]
                title = f"對話經驗 {segment_no}"
                con.execute(
                    "INSERT INTO mobicus_daily_experiences(experience_date,conversation_id,segment_no,title,summary,"
                    "source_start_msg_id,source_end_msg_id) VALUES(?,?,?,?,?,?,?)",
                    (day_text,job["conversation_id"],segment_no,title,summary,rows[0]["id"],rows[-1]["id"]))
                con.execute(
                    "UPDATE mobicus_compaction_jobs SET last_message_id=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') "
                    "WHERE local_date=? AND conversation_id=?",
                    (rows[-1]["id"],day_text,job["conversation_id"]))
                con.commit()
                return {"status":"segment_created","date":day_text,"conversation_id":job["conversation_id"],
                        "segment_no":segment_no,"timezone":timezone_name}
            if finalize_day and not rows:
                con.execute(
                    "UPDATE mobicus_compaction_jobs SET status='completed',updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') "
                    "WHERE local_date=? AND conversation_id=?", (day_text,job["conversation_id"]))
                con.commit()
                return {"status":"conversation_completed","date":day_text,"conversation_id":job["conversation_id"],
                        "timezone":timezone_name}

        if not finalize_day:
            return {"status":"waiting_for_more_messages","date":day_text,"timezone":timezone_name}

        open_jobs = con.execute(
            "SELECT COUNT(*) n FROM mobicus_compaction_jobs WHERE local_date=? AND status='open'",
            (day_text,)).fetchone()["n"]
        if open_jobs:
            return {"status":"processing","date":day_text,"remaining":open_jobs,"timezone":timezone_name}

        segments = con.execute(
            "SELECT conversation_id,segment_no,title,summary FROM mobicus_daily_experiences "
            "WHERE experience_date=? ORDER BY conversation_id,segment_no", (day_text,)).fetchall()
        if segments:
            model_row = con.execute(
                "SELECT v FROM settings WHERE k='mobicus_compaction_model'").fetchone()
            model = (model_row["v"] if model_row else "") or None
            if len(segments) == 1:
                aggregate = segments[0]["summary"]
            else:
                lines = [f"{r['title']}：{r['summary']}" for r in segments]
                aggregate = _summarize(llm_chat,
                    [{"role":"user","content":"以下是同一天各段對話經驗摘要，請整合成一份每日回顧，合併重複內容並保留重要事項：\n"+"\n".join(lines)}],
                    model)
            existing = con.execute(
                "SELECT id,version FROM memory_diary_entries WHERE entry_date=? AND role_id IS NULL "
                "AND kind='daily_review' ORDER BY version DESC LIMIT 1", (day_text,)).fetchone()
            version = int(existing["version"])+1 if existing else 1
            if existing:
                con.execute(
                    "INSERT INTO memory_diary_entries(entry_date,role_id,kind,content,version) "
                    "VALUES(?,NULL,'daily_review',?,?)", (day_text,aggregate,version))
                entry_id = con.execute("SELECT last_insert_rowid() id").fetchone()["id"]
            else:
                con.execute(
                    "INSERT INTO memory_diary_entries(entry_date,role_id,kind,content,version) "
                    "VALUES(?,NULL,'daily_review',?,1)", (day_text,aggregate))
                entry_id = con.execute("SELECT last_insert_rowid() id").fetchone()["id"]
        else:
            entry_id = None
        con.execute(
            "UPDATE mobicus_compaction_days SET status='completed',aggregate_entry_id=?,"
            "completed_at=strftime('%Y-%m-%dT%H:%M:%SZ','now'),last_error='' WHERE local_date=?",
            (entry_id,day_text))
        con.commit()
        return {"status":"day_completed","date":day_text,"aggregate_entry_id":entry_id,
                "segments":len(segments),"timezone":timezone_name}
    except Exception as exc:
        try:
            error_day = day_text or (now.astimezone(ZoneInfo(DEFAULT_TIMEZONE)).date()-timedelta(days=1)).isoformat()
            con.execute(
                "INSERT INTO mobicus_compaction_days(local_date,status,last_error) VALUES(?, 'processing', ?) "
                "ON CONFLICT(local_date) DO UPDATE SET last_error=excluded.last_error",
                (error_day, str(exc)[:1000]))
            con.commit()
        except Exception:
            pass
        raise
    finally:
        con.close()


def context_experiences(con, now=None):
    now = now or datetime.now(timezone.utc).astimezone()
    timezone_name, zone = _timezone(con)
    local_today = now.astimezone(zone).date()
    yesterday = (local_today-timedelta(days=1)).isoformat()
    today = local_today.isoformat()
    blocks = []
    row = con.execute(
        "SELECT content FROM memory_diary_entries WHERE entry_date=? AND role_id IS NULL "
        "AND kind='daily_review' ORDER BY version DESC LIMIT 1", (yesterday,)).fetchone()
    if row and row["content"]:
        blocks.append("昨日每日回顧：\n"+str(row["content"])[:6000])
    rows = con.execute(
        "SELECT title,summary FROM mobicus_daily_experiences WHERE experience_date=? "
        "ORDER BY conversation_id,segment_no LIMIT 12", (today,)).fetchall()
    if rows:
        blocks.append("今日已整理的對話經驗：\n"+"\n".join(
            "· "+str(r["title"])+ "："+str(r["summary"]) for r in rows)[:10000])
    return blocks


def handle_get(handler, path, db):
    if path != "/api/mobicus/memory-compaction":
        return False
    con=db()
    try:
        timezone_name,_=_timezone(con)
        model=con.execute("SELECT v FROM settings WHERE k='mobicus_compaction_model'").fetchone()
        days=[dict(r) for r in con.execute(
            "SELECT local_date,status,completed_at,last_error FROM mobicus_compaction_days "
            "ORDER BY local_date DESC LIMIT 7").fetchall()]
        return handler._json({"timezone":timezone_name,"model":(model["v"] if model else "") or "",
                              "days":days,"chunk_size":CHUNK_SIZE,"aggregation_time":"04:00"})
    finally:
        con.close()


def handle_post(handler, path, db):
    if path != "/api/mobicus/memory-compaction":
        return False
    body=handler._body()
    if not isinstance(body,dict):
        body={}
    timezone_name=str(body.get("timezone") or "").strip()
    model=str(body.get("model") or "").strip()[:120]
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError,ValueError):
        return handler._json({"error":"Please provide a valid IANA timezone, e.g. Asia/Singapore"},400)
    con=db()
    try:
        con.execute("INSERT INTO settings(k,v) VALUES('mobicus_timezone',?) "
                    "ON CONFLICT(k) DO UPDATE SET v=excluded.v",(timezone_name,))
        con.execute("INSERT INTO settings(k,v) VALUES('mobicus_compaction_model',?) "
                    "ON CONFLICT(k) DO UPDATE SET v=excluded.v",(model,))
        con.commit()
        return handler._json({"ok":True,"timezone":timezone_name,"model":model})
    finally:
        con.close()
