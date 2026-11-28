"""Regression tests for Mobicus companion APIs and Serein secret storage."""
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import mobicus_features


class FakeHandler:
    def __init__(self, body=None, path="/"):
        self.body = body or {}
        self.path = path
        self.response = None

    def _body(self):
        return self.body

    def _json(self, value, status=200):
        self.response = (status, value)
        return self.response


class CompanionFeatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
        self.tmp.close()
        self.path = self.tmp.name
        con = self.connect()
        con.executescript("""
            CREATE TABLE roles(id INTEGER PRIMARY KEY, name TEXT, active INTEGER DEFAULT 1);
            CREATE TABLE conversations(id INTEGER PRIMARY KEY, title TEXT, role_id INTEGER);
            CREATE TABLE messages(id INTEGER PRIMARY KEY, conversation_id INTEGER, content TEXT);
            CREATE TABLE settings(k TEXT PRIMARY KEY, v TEXT NOT NULL DEFAULT '');
            INSERT INTO roles(id,name,active) VALUES(1,'Mio',1);
            INSERT INTO conversations(id,title) VALUES(1,'Test conversation');
            INSERT INTO messages(id,conversation_id,content) VALUES(10,1,'A source message');
        """)
        mobicus_features.init_db(con)
        con.close()

    def tearDown(self):
        try:
            os.unlink(self.path)
        except OSError:
            pass

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        return con

    def db(self):
        return self.connect()

    def test_init_db_is_idempotent_and_adds_companion_tables(self):
        con = self.connect()
        mobicus_features.init_db(con)
        names = {r["name"] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        con.close()
        expected = {
            "mobicus_persona_masks", "mobicus_relationship_events",
            "mobicus_pending_thoughts", "mobicus_daily_experiences",
            "mobicus_life_log"
        }
        self.assertTrue(expected.issubset(names))

    def test_legacy_chat_data_survives_additive_init_db_migration(self):
        legacy = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
        legacy.close()
        try:
            con = sqlite3.connect(legacy.name)
            con.row_factory = sqlite3.Row
            con.executescript("""
                CREATE TABLE roles(id INTEGER PRIMARY KEY, name TEXT, active INTEGER DEFAULT 1);
                CREATE TABLE conversations(id INTEGER PRIMARY KEY, title TEXT, role_id INTEGER);
                CREATE TABLE messages(id INTEGER PRIMARY KEY, conversation_id INTEGER, content TEXT);
                CREATE TABLE settings(k TEXT PRIMARY KEY, v TEXT NOT NULL DEFAULT '');
                INSERT INTO roles(id,name,active) VALUES(7,'Legacy character',1);
                INSERT INTO conversations(id,title,role_id) VALUES(21,'Legacy chat',7);
                INSERT INTO messages(id,conversation_id,content) VALUES(31,21,'Keep this message');
            """)
            mobicus_features.init_db(con)
            mobicus_features.init_db(con)
            columns = {row["name"] for row in con.execute("PRAGMA table_info(conversations)")}
            self.assertIn("persona_mask_id", columns)
            self.assertEqual(con.execute(
                "SELECT name FROM roles WHERE id=7").fetchone()["name"], "Legacy character")
            self.assertEqual(con.execute(
                "SELECT title FROM conversations WHERE id=21").fetchone()["title"], "Legacy chat")
            self.assertIsNone(con.execute(
                "SELECT persona_mask_id FROM conversations WHERE id=21").fetchone()["persona_mask_id"])
            self.assertEqual(con.execute(
                "SELECT content FROM messages WHERE id=31").fetchone()["content"], "Keep this message")
            con.close()
        finally:
            try:
                os.unlink(legacy.name)
            except OSError:
                pass

    def test_persona_mask_create_and_read(self):
        handler = FakeHandler({"name":"Study mode","bio":"A focused persona",
                               "personality":"Calm","style_rules":"Ask one question at a time",
                               "is_default":True})
        result = mobicus_features.handle_post(handler, "/api/mobicus/persona-masks", self.db)
        self.assertEqual(result[0], 201)
        selected = FakeHandler({"action":"select","conversation_id":1,"id":result[1]["id"]})
        self.assertEqual(mobicus_features.handle_post(
            selected, "/api/mobicus/persona-masks", self.db)[0], 200)
        read = FakeHandler(path="/api/mobicus/companion?date=2026-11-28&conversation_id=1")
        mobicus_features.handle_get(read, "/api/mobicus/companion", self.db)
        masks = read.response[1]["persona_masks"]
        self.assertEqual(len(masks), 1)
        self.assertEqual(masks[0]["name"], "Study mode")
        self.assertEqual(masks[0]["is_default"], 1)
        self.assertEqual(read.response[1]["selected_mask_id"], result[1]["id"])

    def test_relationship_event_requires_existing_role(self):
        handler = FakeHandler({"role_id":1,"event_type":"first_meeting",
                               "title":"First meeting","event_date":"2026-11-28"})
        result = mobicus_features.handle_post(handler, "/api/mobicus/relationships", self.db)
        self.assertEqual(result[0], 201)
        invalid = FakeHandler({"role_id":999,"title":"No role","event_date":"2026-11-28"})
        result = mobicus_features.handle_post(invalid, "/api/mobicus/relationships", self.db)
        self.assertEqual(result[0], 404)

    def test_pending_thought_create_complete_and_filter(self):
        created = FakeHandler({"title":"Continue the book discussion",
                               "conversation_id":1,"role_id":1,"source_message_id":10})
        result = mobicus_features.handle_post(created, "/api/mobicus/pending-thoughts", self.db)
        self.assertEqual(result[0], 201)
        thought_id = result[1]["id"]
        complete = FakeHandler({"action":"complete","id":thought_id})
        result = mobicus_features.handle_post(complete, "/api/mobicus/pending-thoughts", self.db)
        self.assertEqual(result[1]["status"], "completed")
        read = FakeHandler(path="/api/mobicus/companion?role_id=1&date=2026-11-28")
        mobicus_features.handle_get(read, "/api/mobicus/companion", self.db)
        self.assertEqual(read.response[1]["pending_thoughts"], [])

    def test_daily_experience_checks_message_belongs_to_conversation(self):
        good = FakeHandler({"date":"2026-11-28","role_id":1,"conversation_id":1,
                            "segment_no":1,"title":"Morning","summary":"A short summary",
                            "source_start_msg_id":10,"source_end_msg_id":10})
        self.assertEqual(mobicus_features.handle_post(
            good, "/api/mobicus/daily-experiences", self.db)[0], 201)
        bad = FakeHandler({"date":"2026-11-28","conversation_id":1,
                           "title":"Bad","summary":"Bad source",
                           "source_start_msg_id":999})
        self.assertEqual(mobicus_features.handle_post(
            bad, "/api/mobicus/daily-experiences", self.db)[0], 404)

    def test_serein_gateway_key_is_persisted_as_ciphertext(self):
        with patch.dict(os.environ, {"SESSION_SECRET":"test-session-secret-that-is-long-enough-123"}):
            handler = FakeHandler({
                "enabled":True,
                "base_url":"https://mobicus-serein-hk.tailf12a45.ts.net",
                "gateway_key":"test-gateway-key-value-long-enough"
            })
            result = mobicus_features.handle_post(handler, "/api/mobicus/serein-memory", self.db)
            self.assertEqual(result[0], 200)
            con = self.connect()
            stored = con.execute(
                "SELECT v FROM settings WHERE k='serein_memory_gateway_key'").fetchone()["v"]
            con.close()
            self.assertTrue(stored.startswith(mobicus_features._SEREIN_KEY_PREFIX))
            self.assertNotIn("test-gateway-key-value-long-enough", stored)
            self.assertEqual(mobicus_features.decrypt_serein_gateway_key(stored),
                             "test-gateway-key-value-long-enough")

    def test_ai_pending_thought_proposal_requires_approval(self):
        proposed = FakeHandler({"action":"propose","conversation_id":1,
                                "items":[{"title":"Continue planning","detail":"Review the next steps"}]})
        result = mobicus_features.handle_post(proposed, "/api/mobicus/pending-thoughts", self.db)
        self.assertEqual(result[0], 201)
        proposal_id = result[1]["proposal_ids"][0]
        denied = FakeHandler({"action":"approve_proposal","id":proposal_id})
        self.assertEqual(mobicus_features.handle_post(
            denied, "/api/mobicus/pending-thoughts", self.db)[0], 403)
        approved = FakeHandler({"action":"approve_proposal","id":proposal_id,"confirmed":True})
        result = mobicus_features.handle_post(approved, "/api/mobicus/pending-thoughts", self.db)
        self.assertEqual(result[1]["status"], "approved")
        read = FakeHandler(path="/api/mobicus/companion?date=2026-11-28&conversation_id=1")
        mobicus_features.handle_get(read, "/api/mobicus/companion", self.db)
        self.assertEqual(len(read.response[1]["pending_thoughts"]), 1)
        self.assertEqual(read.response[1]["pending_thoughts"][0]["title"], "Continue planning")
        self.assertEqual(read.response[1]["pending_thought_proposals"], [])

    def test_life_log_records_actual_backend_events(self):
        con = self.connect()
        event_id = mobicus_features.record_life_event(
            con, "chat_wakeup", "Chat started", "A real request arrived.",
            "chat", {"conversation_id": 1, "user_message_id": 10}, occurred_at=1795860000)
        con.commit()
        row = con.execute("SELECT * FROM mobicus_life_log WHERE id=?", (event_id,)).fetchone()
        con.close()
        self.assertEqual(row["event_type"], "chat_wakeup")
        self.assertEqual(row["source"], "chat")
        self.assertIn('"conversation_id": 1', row["metadata_json"])


if __name__ == "__main__":
    unittest.main()
