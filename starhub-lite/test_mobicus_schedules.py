"""Tests for scheduled character proactive messages."""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
import mobicus_schedules


class Handler:
    def __init__(self,body=None): self.body=body or {};self.path="/api/mobicus/character-schedules";self.response=None
    def _body(self): return self.body
    def _json(self,value,status=200): self.response=(status,value);return self.response


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.NamedTemporaryFile(delete=False);self.tmp.close();self.path=self.tmp.name
        c=self.db()
        c.executescript("""
          CREATE TABLE roles(id INTEGER PRIMARY KEY,name TEXT,active INTEGER DEFAULT 1);
          CREATE TABLE conversations(id INTEGER PRIMARY KEY,title TEXT,updated_at TEXT,role_id INTEGER);
          UPDATE conversations SET role_id=1 WHERE id=1;
          CREATE TABLE messages(id INTEGER PRIMARY KEY,conversation_id INTEGER,role TEXT,content TEXT,
            meta_json TEXT,created_at TEXT,archived INTEGER DEFAULT 0);
          CREATE TABLE mobicus_message_receipts(message_id INTEGER PRIMARY KEY,delivered_at REAL,read_at REAL);
          INSERT INTO roles(id,name,active) VALUES(1,'Mio',1);
          INSERT INTO conversations(id,title) VALUES(1,'Mio chat');
        """)
        mobicus_schedules.init_db(c);c.commit();c.close()
    def tearDown(self): os.unlink(self.path)
    def db(self):
        c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row;return c
    def create(self,extra=None):
        body={"action":"create","role_id":1,"conversation_id":1,"title":"Morning hello",
              "time_local":"09:00","timezone":"Asia/Singapore","weekdays":[0,1,2,3,4,5,6],
              "quiet_start":"22:00","quiet_end":"08:00","instruction":"Say hello naturally"}
        body.update(extra or {})
        h=Handler(body)
        result=mobicus_schedules.handle_post(h,h.path,self.db)
        return result
    def test_create_and_validate_quiet_hours(self):
        self.assertEqual(self.create()[0],201)
        self.assertEqual(self.create({"time_local":"23:30"})[0],400)
        self.assertEqual(self.create({"time_local":"not-time"})[0],400)
    def test_due_schedule_sends_one_character_message_once_per_day(self):
        self.assertEqual(self.create()[0],201)
        now=datetime(2026,11,28,9,5,tzinfo=ZoneInfo("Asia/Singapore"))
        generate=lambda schedule:"早晨，今天也慢慢來。"
        result=mobicus_schedules.process_due_schedules(self.db,generate,now=now)
        self.assertEqual(result["status"],"delivered")
        again=mobicus_schedules.process_due_schedules(self.db,generate,now=now)
        self.assertEqual(again["status"],"idle")
        c=self.db()
        row=c.execute("SELECT content,meta_json FROM messages").fetchone()
        self.assertEqual(row["content"],"早晨，今天也慢慢來。")
        self.assertIn('"mobicus_proactive": true',row["meta_json"])
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM mobicus_character_schedule_runs WHERE status='delivered'").fetchone()["n"],1)
        c.close()
    def test_recent_user_activity_suppresses_proactive_message(self):
        self.create()
        c=self.db();c.execute("INSERT INTO messages(conversation_id,role,content,created_at) VALUES(1,'user','Hi','2026-11-28T01:00:00Z')");c.commit();c.close()
        now=datetime(2026,11,28,9,5,tzinfo=ZoneInfo("Asia/Singapore"))
        result=mobicus_schedules.process_due_schedules(self.db,lambda s:"Hello",now=now)
        self.assertEqual(result["status"],"idle")
        c=self.db()
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM messages WHERE role='assistant'").fetchone()["n"],0)
        self.assertEqual(c.execute("SELECT status FROM mobicus_character_schedule_runs").fetchone()["status"],"skipped_active")
        c.close()
    def test_fresh_processing_claim_prevents_duplicate_delivery(self):
        self.create()
        c=self.db()
        c.execute("INSERT INTO mobicus_character_schedule_runs(schedule_id,local_date,status,created_at) "
                  "VALUES(1,'2026-11-28','processing','2026-11-28T01:00:00Z')")
        c.commit();c.close()
        now=datetime(2026,11,28,9,5,tzinfo=ZoneInfo("Asia/Singapore"))
        generated=[]
        result=mobicus_schedules.process_due_schedules(
            self.db,lambda schedule:generated.append("called") or "Hello",now=now)
        self.assertEqual(result["status"],"idle")
        self.assertEqual(generated,[])
        c=self.db()
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM messages").fetchone()["n"],0)
        c.close()

    def test_stale_processing_claim_is_recovered_after_worker_restart(self):
        self.create()
        c=self.db()
        c.execute("INSERT INTO mobicus_character_schedule_runs(schedule_id,local_date,status,created_at) "
                  "VALUES(1,'2026-11-28','processing','2026-11-28T00:00:00Z')")
        c.commit();c.close()
        now=datetime(2026,11,28,9,5,tzinfo=ZoneInfo("Asia/Singapore"))
        result=mobicus_schedules.process_due_schedules(
            self.db,lambda schedule:"角色在工作程序重啟後補發訊息。",now=now)
        self.assertEqual(result["status"],"delivered")
        c=self.db()
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM messages WHERE role='assistant'").fetchone()["n"],1)
        self.assertEqual(c.execute("SELECT status FROM mobicus_character_schedule_runs").fetchone()["status"],"delivered")
        c.close()

    def test_disabled_schedule_does_not_send(self):
        self.create()
        h=Handler({"action":"toggle","id":1})
        mobicus_schedules.handle_post(h,h.path,self.db)
        now=datetime(2026,11,28,9,5,tzinfo=ZoneInfo("Asia/Singapore"))
        self.assertEqual(mobicus_schedules.process_due_schedules(self.db,lambda s:"Hello",now=now)["status"],"idle")


if __name__=="__main__":unittest.main()
