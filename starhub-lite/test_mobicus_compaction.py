"""Tests for scheduled experience segmentation and daily aggregation."""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
import mobicus_compaction


class Handler:
    def __init__(self, body=None, path="/api/mobicus/memory-compaction"):
        self.body=body or {}; self.path=path; self.response=None
    def _body(self): return self.body
    def _json(self,value,status=200): self.response=(status,value); return self.response


class CompactionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.NamedTemporaryFile(delete=False);self.tmp.close();self.path=self.tmp.name
        c=self.db()
        c.executescript("""
          CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);
          CREATE TABLE messages(id INTEGER PRIMARY KEY,conversation_id INTEGER,role TEXT,content TEXT,
            created_at TEXT,archived INTEGER DEFAULT 0);
          CREATE TABLE memory_diary_entries(id INTEGER PRIMARY KEY,entry_date TEXT,role_id INTEGER,
            kind TEXT,content TEXT,version INTEGER DEFAULT 1,source_start_msg_id INTEGER,
            source_end_msg_id INTEGER,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
          CREATE TABLE mobicus_daily_experiences(id INTEGER PRIMARY KEY,experience_date TEXT,
            role_id INTEGER,conversation_id INTEGER,segment_no INTEGER,title TEXT,summary TEXT,
            source_start_msg_id INTEGER,source_end_msg_id INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        """)
        mobicus_compaction.init_db(c);c.commit();c.close()
    def tearDown(self): os.unlink(self.path)
    def db(self):
        c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row;return c
    def insert_messages(self,day,count):
        c=self.db()
        for i in range(count):
            c.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(1,?,?,?)",
                ("user" if i%2==0 else "assistant",f"Message {i}",f"{day}T10:{i%60:02d}:00Z"))
        c.commit();c.close()
    def fake_llm(self,messages,**kwargs): return "使用者今天討論了重要計畫及待辦事項。"
    def test_current_day_compacts_after_twenty_messages(self):
        self.insert_messages("2026-11-28",20)
        now=datetime(2026,11,28,20,0,tzinfo=ZoneInfo("Asia/Singapore"))
        mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        result=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        self.assertEqual(result["status"],"segment_created")
        c=self.db()
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM mobicus_daily_experiences").fetchone()["n"],1)
        c.close()
    def test_four_am_finalizes_yesterday_and_aggregates(self):
        self.insert_messages("2026-11-28",3)
        now=datetime(2026,11,29,4,5,tzinfo=ZoneInfo("Asia/Singapore"))
        a=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        b=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        c=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        self.assertEqual(a["status"],"segment_created")
        self.assertEqual(b["status"],"conversation_completed")
        self.assertEqual(c["status"],"day_completed")
        con=self.db()
        row=con.execute("SELECT content FROM memory_diary_entries WHERE entry_date='2026-11-28'").fetchone()
        self.assertIn("重要計畫",row["content"])
        again=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        self.assertEqual(again["status"],"waiting_for_more_messages")
        con=self.db()
        self.assertEqual(con.execute(
            "SELECT COUNT(*) n FROM memory_diary_entries WHERE entry_date='2026-11-28' AND kind='daily_review'"
        ).fetchone()["n"],1)
        con.close()

    def test_failed_summary_retries_without_advancing_message_watermark(self):
        self.insert_messages("2026-11-28",20)
        now=datetime(2026,11,28,20,0,tzinfo=ZoneInfo("Asia/Singapore"))
        # After 04:00 local time, the first tick finalizes yesterday; the next
        # tick begins today's rolling experience chunks.
        first=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        self.assertEqual(first["status"],"day_completed")
        def failing_llm(messages,**kwargs):
            raise RuntimeError("temporary model outage")
        with self.assertRaisesRegex(RuntimeError,"temporary model outage"):
            mobicus_compaction.process_compaction_tick(self.db,failing_llm,now)
        con=self.db()
        job=con.execute("SELECT last_message_id,status FROM mobicus_compaction_jobs").fetchone()
        day=con.execute("SELECT status,last_error FROM mobicus_compaction_days WHERE local_date='2026-11-28'").fetchone()
        self.assertEqual(job["last_message_id"],0)
        self.assertEqual(job["status"],"open")
        self.assertIn("temporary model outage",day["last_error"])
        con.close()
        result=mobicus_compaction.process_compaction_tick(self.db,self.fake_llm,now)
        self.assertEqual(result["status"],"segment_created")
        con=self.db()
        self.assertEqual(con.execute("SELECT COUNT(*) n FROM mobicus_daily_experiences").fetchone()["n"],1)
        con.close()

    def test_context_includes_yesterday_and_today(self):
        c=self.db()
        c.execute("INSERT INTO memory_diary_entries(entry_date,kind,content) VALUES('2026-11-27','daily_review','Yesterday summary')")
        c.execute("INSERT INTO mobicus_daily_experiences(experience_date,conversation_id,segment_no,title,summary) VALUES('2026-11-28',1,1,'Morning','Today segment')")
        c.commit()
        now=datetime(2026,11,28,12,0,tzinfo=ZoneInfo("Asia/Singapore"))
        blocks=mobicus_compaction.context_experiences(c,now)
        self.assertTrue(any("Yesterday summary" in x for x in blocks))
        self.assertTrue(any("Today segment" in x for x in blocks))
        c.close()
    def test_timezone_setting_validation(self):
        bad=Handler({"timezone":"Not/A_Zone","model":""})
        self.assertEqual(mobicus_compaction.handle_post(bad,"/api/mobicus/memory-compaction",self.db)[0],400)
        good=Handler({"timezone":"Asia/Singapore","model":"small-model"})
        self.assertEqual(mobicus_compaction.handle_post(good,"/api/mobicus/memory-compaction",self.db)[0],200)


if __name__=="__main__": unittest.main()
