"""Tests the production migration rehearsal is isolated and does not leak DB contents."""
import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(ROOT, "release_migration_check.py")


class ReleaseMigrationCheckTests(unittest.TestCase):
    def test_migration_runs_on_temporary_snapshot_and_never_writes_source(self):
        with tempfile.TemporaryDirectory(prefix="mobicus-migration-check-test-") as tmp:
            source = os.path.join(tmp, "memory.db")
            con = sqlite3.connect(source)
            con.executescript("""
                CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL, content TEXT NOT NULL, thought TEXT, created_at TEXT);
                INSERT INTO messages(role,content,thought,created_at)
                    VALUES('user','private test conversation','not for output','2026-11-28T10:00:00Z');
                CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT);
                INSERT INTO settings(k,v) VALUES('mobicus_timezone','Asia/Singapore');
                INSERT INTO settings(k,v) VALUES('mobicus_compaction_model','migration-test-model');
                INSERT INTO settings(k,v) VALUES('serein_gateway_key','enc:v1:private-test-value');
            """)
            con.commit()
            con.close()

            def digest():
                h=hashlib.sha256()
                with open(source,"rb") as stream:
                    for chunk in iter(lambda:stream.read(65536),b""):
                        h.update(chunk)
                return h.hexdigest()

            before=digest()
            result=subprocess.run(
                [sys.executable,SCRIPT,source],cwd=ROOT,text=True,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45
            )
            after=digest()
            self.assertEqual(result.returncode,0,result.stdout+"\n"+result.stderr)
            self.assertEqual(before,after,"source SQLite file changed during rehearsal")
            self.assertIn('"source_database_modified": false',result.stdout)
            self.assertIn('"messages_content_fingerprint_preserved": true',result.stdout)
            self.assertIn('"release_1_tables_created": true',result.stdout)
            self.assertNotIn("private test conversation",result.stdout)
            self.assertNotIn("private-test-value",result.stdout)


if __name__ == "__main__":
    unittest.main()
