"""Regression tests for Mobicus messaging receipts, search and push validation."""
import os
import sqlite3
import tempfile
import unittest

import mobicus_messaging


class FakeHandler:
    def __init__(self, body=None, path="/", headers=None):
        self._payload = body or {}
        self.path = path
        self.headers = headers or {}
        self.response = None

    def _body(self):
        return self._payload

    def _json(self, value, status=200):
        self.response = (status, value)
        return self.response


class MessagingTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
        handle.close()
        self.path = handle.name
        con = self.connect()
        con.executescript("""
            CREATE TABLE conversations (
              id INTEGER PRIMARY KEY,
              title TEXT NOT NULL,
              role_id INTEGER
            );
            CREATE TABLE messages (
              id INTEGER PRIMARY KEY,
              conversation_id INTEGER NOT NULL,
              role TEXT NOT NULL,
              content TEXT NOT NULL,
              archived INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              meta_json TEXT
            );
            INSERT INTO conversations(id,title) VALUES(1,'Study chat');
            INSERT INTO messages(id,conversation_id,role,content,created_at)
              VALUES(10,1,'assistant','Remember the vocabulary list','2026-11-28T10:00:00Z');
            INSERT INTO messages(id,conversation_id,role,content,created_at,archived)
              VALUES(11,1,'assistant','Archived result','2026-11-28T10:01:00Z',1);
        """)
        mobicus_messaging.init_db(con)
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

    def test_init_db_backfills_receipts_without_changing_messages(self):
        con = self.connect()
        mobicus_messaging.init_db(con)
        receipt = con.execute(
            "SELECT message_id,delivered_at,read_at FROM mobicus_message_receipts WHERE message_id=10"
        ).fetchone()
        archived = con.execute(
            "SELECT content,archived FROM messages WHERE id=11"
        ).fetchone()
        con.close()
        self.assertIsNotNone(receipt)
        self.assertIsNotNone(receipt["delivered_at"])
        self.assertIsNone(receipt["read_at"])
        self.assertEqual(archived["content"], "Archived result")
        self.assertEqual(archived["archived"], 1)

    def test_search_returns_only_active_messages(self):
        handler = FakeHandler(path="/api/mobicus/messages/search?q=vocabulary")
        result = mobicus_messaging.handle_get(handler, "/api/mobicus/messages/search", self.db)
        self.assertIsNot(result, False)
        self.assertEqual(len(handler.response[1]["results"]), 1)
        self.assertEqual(handler.response[1]["results"][0]["id"], 10)
        self.assertEqual(handler.response[1]["results"][0]["title"], "Study chat")

    def test_push_endpoint_requires_provider_https_port_and_no_userinfo(self):
        self.assertTrue(mobicus_messaging._valid_push_endpoint(
            "https://fcm.googleapis.com/fcm/send/example"))
        self.assertFalse(mobicus_messaging._valid_push_endpoint(
            "https://fcm.googleapis.com:8443/fcm/send/example"))
        self.assertFalse(mobicus_messaging._valid_push_endpoint(
            "https://user@fcm.googleapis.com/fcm/send/example"))
        self.assertFalse(mobicus_messaging._valid_push_endpoint(
            "https://fcm.googleapis.com:bad/fcm/send/example"))
        self.assertFalse(mobicus_messaging._valid_push_endpoint(
            "http://fcm.googleapis.com/fcm/send/example"))

    def test_push_subscription_rejects_lookalike_host(self):
        handler = FakeHandler({
            "subscription": {
                "endpoint": "https://fcm.googleapis.com.attacker.example/send/123",
                "keys": {"p256dh": "public", "auth": "auth"}
            }
        })
        result = mobicus_messaging.handle_post(
            handler, "/api/mobicus/push/subscribe", self.db)
        self.assertEqual(result[0], 400)
        self.assertEqual(result[1]["error"], "推播服務端點不受支援")
        con = self.connect()
        count = con.execute("SELECT COUNT(*) n FROM mobicus_push_subscriptions").fetchone()["n"]
        con.close()
        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
