#!/usr/bin/env python3
"""Safely rehearse the current app migration against a read-only source DB snapshot.

The supplied database is opened read-only and copied with SQLite's backup API.
All schema changes are applied only to a temporary snapshot which is deleted on exit.
The report intentionally contains counts and pass/fail details only, never message text,
settings values, API keys, or other private content.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile


REQUIRED_TABLES = {
    "mobicus_persona_masks",
    "mobicus_relationship_events",
    "mobicus_daily_experiences",
    "mobicus_life_log",
    "mobicus_podcast_channels",
    "mobicus_podcast_episodes",
    "mobicus_podcast_daily",
    "mobicus_character_schedules",
    "mobicus_character_schedule_runs",
    "mobicus_compaction_jobs",
    "mobicus_compaction_days",
    "mobicus_message_receipts",
    "mobicus_followups",
    "mobicus_push_subscriptions",
}


def table_names(con):
    return {row[0] for row in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )}


def message_fingerprint(con):
    if "messages" not in table_names(con):
        return 0, hashlib.sha256(b"").hexdigest()
    columns = {row[1] for row in con.execute("PRAGMA table_info(messages)")}
    selected = [name for name in ("id", "role", "content", "thought", "created_at")
                if name in columns]
    if not {"id", "role", "content"} <= set(selected):
        raise RuntimeError("The source messages table is missing required legacy columns")
    digest = hashlib.sha256()
    count = 0
    sql = "SELECT " + ",".join('"' + name + '"' for name in selected) + " FROM messages ORDER BY id"
    for row in con.execute(sql):
        digest.update(json.dumps(tuple(row), ensure_ascii=False, default=str,
                                 separators=(",", ":")).encode("utf-8"))
        digest.update(b"\n")
        count += 1
    return count, digest.hexdigest()


def original_settings(con):
    if "settings" not in table_names(con):
        return {}
    return {str(row[0]): row[1] for row in con.execute("SELECT k,v FROM settings")}


def main():
    parser = argparse.ArgumentParser(
        description="Test Mobicus database migrations on a temporary copy; never writes to the source DB."
    )
    parser.add_argument("database", help="Path to the existing memory.db (read-only source)")
    args = parser.parse_args()
    source = os.path.abspath(os.path.expanduser(args.database))
    if not os.path.isfile(source):
        parser.error("database file does not exist")
    source_uri = "file:" + source.replace("?", "%3f") + "?mode=ro"

    try:
        with sqlite3.connect(source_uri, uri=True, timeout=10) as original:
            before_messages, before_hash = message_fingerprint(original)
            before_settings = original_settings(original)
            with tempfile.TemporaryDirectory(prefix="mobicus-release-migration-") as tmp:
                snapshot = os.path.join(tmp, "memory.db")
                target = sqlite3.connect(snapshot, timeout=10)
                try:
                    original.backup(target)
                finally:
                    target.close()

                # app.init_db uses this module-level path. Point it only at the
                # temporary SQLite snapshot; the supplied source remains read-only.
                import app
                app.DB_PATH = snapshot
                app.init_db()
                app.init_db()  # second pass verifies migration idempotency

                with sqlite3.connect(snapshot, timeout=10) as migrated:
                    migrated.row_factory = sqlite3.Row
                    integrity = migrated.execute("PRAGMA integrity_check").fetchone()[0]
                    after_messages, after_hash = message_fingerprint(migrated)
                    after_tables = table_names(migrated)
                    after_settings = original_settings(migrated)

                missing = sorted(REQUIRED_TABLES - after_tables)
                preserved_settings = []
                changed_settings = []
                legacy_default_migration = (
                    not before_settings.get("provider")
                    or str(before_settings.get("provider") or "").lower() == "deepseek"
                )
                allowed_default_keys = {"provider", "api_base", "model", "gateway_fallbacks"}
                for key, value in before_settings.items():
                    if legacy_default_migration and key in allowed_default_keys:
                        continue
                    if key in after_settings and after_settings[key] == value:
                        preserved_settings.append(key)
                    else:
                        changed_settings.append(key)

                checks = {
                    "source_opened_read_only": True,
                    "sqlite_integrity_check": integrity == "ok",
                    "messages_count_preserved": before_messages == after_messages,
                    "messages_content_fingerprint_preserved": before_hash == after_hash,
                    "release_1_tables_created": not missing,
                    "existing_settings_preserved": not changed_settings,
                }
                report = {
                    "source_database_modified": False,
                    "snapshot_migrated_twice": True,
                    "messages_checked": before_messages,
                    "existing_settings_checked": len(before_settings),
                    "existing_settings_preserved": len(preserved_settings),
                    "missing_release_tables": missing,
                    "changed_existing_settings": changed_settings,
                    "integrity_check": integrity,
                    "checks": checks,
                }
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 0 if all(checks.values()) else 1
    except Exception as exc:
        # Do not print database contents or exception payloads that might contain data.
        print(json.dumps({"ok": False, "error_type": type(exc).__name__,
                          "message": "Migration rehearsal could not be completed; source DB was opened read-only."},
                         ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
