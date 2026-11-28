"""Focused tests for Mobicus Serein credential storage and endpoint validation."""
import os
import sqlite3
import unittest
from unittest.mock import patch

import app
import mobicus_features


class SereinSecurityTests(unittest.TestCase):
    def setUp(self):
        self.old_secret = os.environ.get("SESSION_SECRET")
        os.environ["SESSION_SECRET"] = "test-session-secret-with-at-least-32-characters"

    def tearDown(self):
        if self.old_secret is None:
            os.environ.pop("SESSION_SECRET", None)
        else:
            os.environ["SESSION_SECRET"] = self.old_secret

    def test_gateway_key_is_encrypted_and_round_trips(self):
        plaintext = "test-gateway-token-value-123456"
        encrypted = mobicus_features.encrypt_serein_gateway_key(plaintext)
        self.assertTrue(encrypted.startswith("enc:v1:"))
        self.assertNotIn(plaintext, encrypted)
        self.assertEqual(mobicus_features.decrypt_serein_gateway_key(encrypted), plaintext)

    def test_modified_ciphertext_is_rejected(self):
        encrypted = mobicus_features.encrypt_serein_gateway_key("test-gateway-token-value-123456")
        replacement = "A" if encrypted[-1] != "A" else "B"
        tampered = encrypted[:-1] + replacement
        with self.assertRaises(Exception):
            mobicus_features.decrypt_serein_gateway_key(tampered)

    def test_only_the_configured_tailscale_https_host_is_accepted(self):
        self.assertTrue(mobicus_features._valid_serein_base_url(
            "https://mobicus-serein-hk.tailf12a45.ts.net"))
        self.assertFalse(mobicus_features._valid_serein_base_url("https://example.com"))
        self.assertFalse(mobicus_features._valid_serein_base_url(
            "http://mobicus-serein-hk.tailf12a45.ts.net"))
        self.assertFalse(mobicus_features._valid_serein_base_url(
            "https://mobicus-serein-hk.tailf12a45.ts.net:8443"))
        self.assertFalse(mobicus_features._valid_serein_base_url(
            "https://mobicus-serein-hk.tailf12a45.ts.net/private"))
        self.assertFalse(mobicus_features._valid_serein_base_url(
            "https://user@mobicus-serein-hk.tailf12a45.ts.net"))

    def test_encryption_requires_a_strong_session_secret(self):
        os.environ["SESSION_SECRET"] = "short"
        with self.assertRaises(ValueError):
            mobicus_features.encrypt_serein_gateway_key("test-gateway-token-value-123456")

    def test_serein_transcript_and_recall_are_blocked_until_scope_authorization_is_ready(self):
        self.assertFalse(app.SEREIN_TRANSCRIPT_SYNC_READY)
        config = {
            "enabled": True,
            "base_url": "https://mobicus-serein-hk.tailf12a45.ts.net",
            "gateway_key": "test-gateway-token-value-123456",
        }
        con = sqlite3.connect(":memory:")
        try:
            with patch.object(app, "_serein_config_from_db", return_value=config), \
                 patch.object(app, "_serein_post", side_effect=AssertionError("Serein must remain blocked")):
                context, recalled_ids, returned_config = app._serein_recall(con, "private query", 42)
                self.assertEqual(context, "")
                self.assertEqual(recalled_ids, [])
                self.assertIs(returned_config, config)
                app._serein_ingest(config, 42, 1, 2, "private user text", "private assistant text", "now")
        finally:
            con.close()


if __name__ == "__main__":
    unittest.main()
