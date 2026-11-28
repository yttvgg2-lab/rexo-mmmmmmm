"""Podcast library and one-episode-per-local-day tracking for Mobicus.

Playback stays in the browser (HTMLAudioElement); this module stores channels,
episodes, progress and daily completion. It never fetches user-supplied URLs.
"""
import ipaddress
import math
import re
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse


def init_db(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS mobicus_podcast_channels (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      source_url TEXT NOT NULL DEFAULT '',
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      active INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS mobicus_podcast_episodes (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      channel_id INTEGER REFERENCES mobicus_podcast_channels(id) ON DELETE SET NULL,
      title TEXT NOT NULL,
      description TEXT NOT NULL DEFAULT '',
      audio_url TEXT NOT NULL,
      external_url TEXT NOT NULL DEFAULT '',
      duration_seconds INTEGER,
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      active INTEGER NOT NULL DEFAULT 1
    );
    CREATE INDEX IF NOT EXISTS idx_mobicus_podcast_episodes
      ON mobicus_podcast_episodes(active,channel_id,id DESC);
    CREATE TABLE IF NOT EXISTS mobicus_podcast_daily (
      local_date TEXT PRIMARY KEY,
      episode_id INTEGER NOT NULL REFERENCES mobicus_podcast_episodes(id),
      status TEXT NOT NULL DEFAULT 'in_progress'
        CHECK(status IN ('in_progress','completed')),
      position_seconds REAL NOT NULL DEFAULT 0,
      duration_seconds REAL,
      started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
      completed_at TEXT,
      updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
    );
    """)
    con.commit()


def _valid_date(value):
    value = str(value or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("local_date must use YYYY-MM-DD")
    from datetime import date
    date.fromisoformat(value)
    return value



def _local_today(con):
    """Return the server-authoritative Podcast date in the configured Mobicus timezone."""
    row = con.execute("SELECT v FROM settings WHERE k='mobicus_timezone'").fetchone()
    timezone_name = (row["v"] if row else "") or "Asia/Singapore"
    try:
        zone = ZoneInfo(timezone_name)
    except Exception:
        zone = ZoneInfo("Asia/Singapore")
    return datetime.now(zone).date().isoformat()


def _valid_https_url(value):
    if not isinstance(value, str) or len(value) > 2048:
        return False
    try:
        u = urlparse(value.strip())
        if u.scheme != "https" or not u.hostname or u.username or u.password or u.fragment:
            return False
        if u.port not in (None, 443):
            return False
        host = u.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            if not ip.is_global:
                return False
        except ValueError:
            if not re.fullmatch(r"[a-z0-9.-]+", host) or ".." in host:
                return False
        return True
    except (TypeError, ValueError):
        return False


def _body(handler):
    value = handler._body()
    return value if isinstance(value, dict) else {}


def handle_get(handler, path, db):
    if path != "/api/mobicus/podcast":
        return False
    from urllib.parse import parse_qs, urlparse as parse_url
    query = parse_qs(parse_url(handler.path).query)
    try:
        day = _valid_date((query.get("date") or [""])[0])
    except ValueError as exc:
        return handler._json({"error": str(exc)}, 400)
    con = db()
    try:
        channels = [dict(r) for r in con.execute(
            "SELECT * FROM mobicus_podcast_channels WHERE active=1 ORDER BY id DESC").fetchall()]
        episodes = [dict(r) for r in con.execute(
            "SELECT e.*,c.title AS channel_title FROM mobicus_podcast_episodes e "
            "LEFT JOIN mobicus_podcast_channels c ON c.id=e.channel_id "
            "WHERE e.active=1 ORDER BY e.id DESC LIMIT 200").fetchall()]
        daily = con.execute(
            "SELECT d.*,e.title AS episode_title,e.audio_url,e.external_url,e.description "
            "FROM mobicus_podcast_daily d JOIN mobicus_podcast_episodes e ON e.id=d.episode_id "
            "WHERE d.local_date=?", (day,)).fetchone()
        return handler._json({"date": day, "channels": channels, "episodes": episodes,
                              "daily": dict(daily) if daily else None,
                              "locked": bool(daily and daily["status"] == "completed")})
    finally:
        con.close()


def handle_post(handler, path, db):
    if path != "/api/mobicus/podcast":
        return False
    body = _body(handler)
    action = str(body.get("action") or "")
    con = db()
    try:
        if action == "add_channel":
            title = str(body.get("title") or "").strip()[:120]
            source_url = str(body.get("source_url") or "").strip()
            if not title:
                return handler._json({"error": "Channel title is required"}, 400)
            if source_url and not _valid_https_url(source_url):
                return handler._json({"error": "Channel URL must be a public HTTPS URL"}, 400)
            cur = con.execute(
                "INSERT INTO mobicus_podcast_channels(title,description,source_url) VALUES(?,?,?)",
                (title, str(body.get("description") or "")[:2000], source_url))
            con.commit()
            return handler._json({"ok": True, "id": cur.lastrowid}, 201)

        if action == "add_episode":
            title = str(body.get("title") or "").strip()[:200]
            audio_url = str(body.get("audio_url") or "").strip()
            external_url = str(body.get("external_url") or "").strip()
            channel_id = body.get("channel_id")
            if not title or not _valid_https_url(audio_url):
                return handler._json({"error": "Episode title and public HTTPS audio URL are required"}, 400)
            if external_url and not _valid_https_url(external_url):
                return handler._json({"error": "External URL must be HTTPS"}, 400)
            if channel_id is not None:
                try:
                    channel_id = int(channel_id)
                except (TypeError, ValueError):
                    return handler._json({"error": "Invalid channel"}, 400)
                if not con.execute("SELECT 1 FROM mobicus_podcast_channels WHERE id=? AND active=1",
                                   (channel_id,)).fetchone():
                    return handler._json({"error": "Channel not found"}, 404)
            duration = body.get("duration_seconds")
            if duration is not None:
                try:
                    duration = int(duration)
                except (TypeError, ValueError):
                    return handler._json({"error": "Invalid duration"}, 400)
                if duration < 1 or duration > 86400:
                    return handler._json({"error": "Duration out of range"}, 400)
            cur = con.execute(
                "INSERT INTO mobicus_podcast_episodes(channel_id,title,description,audio_url,external_url,duration_seconds) "
                "VALUES(?,?,?,?,?,?)",
                (channel_id,title,str(body.get("description") or "")[:4000],audio_url,external_url,duration))
            con.commit()
            return handler._json({"ok": True, "id": cur.lastrowid}, 201)

        if action in ("start", "progress", "complete"):
            try:
                requested_day = _valid_date(body.get("local_date"))
                episode_id = int(body.get("episode_id"))
            except (ValueError, TypeError):
                return handler._json({"error": "A valid local_date and episode_id are required"}, 400)
            day = _local_today(con)
            if requested_day != day:
                return handler._json({"error": "Podcast date does not match the configured local day", "local_date": day}, 409)
            episode = con.execute(
                "SELECT id,duration_seconds FROM mobicus_podcast_episodes WHERE id=? AND active=1",
                (episode_id,)).fetchone()
            if not episode:
                return handler._json({"error": "Episode not found"}, 404)
            existing = con.execute(
                "SELECT * FROM mobicus_podcast_daily WHERE local_date=?", (day,)).fetchone()
            if existing and existing["status"] == "completed":
                return handler._json({"error": "Today's podcast is already completed"}, 409)
            if existing and existing["episode_id"] != episode_id and action != "start":
                return handler._json({"error": "This is not the episode selected for today"}, 409)
            if action == "start":
                if existing and existing["episode_id"] != episode_id:
                    con.execute(
                        "UPDATE mobicus_podcast_daily SET episode_id=?,position_seconds=0,"
                        "duration_seconds=?,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') "
                        "WHERE local_date=? AND status='in_progress'",
                        (episode_id,episode["duration_seconds"],day))
                else:
                    con.execute(
                        "INSERT OR IGNORE INTO mobicus_podcast_daily(local_date,episode_id,duration_seconds) "
                        "VALUES(?,?,?)", (day,episode_id,episode["duration_seconds"]))
            elif action == "progress":
                try:
                    position = float(body.get("position_seconds", 0))
                    duration = float(body.get("duration_seconds") or episode["duration_seconds"] or 0)
                except (TypeError, ValueError):
                    return handler._json({"error": "Invalid playback progress"}, 400)
                if (not math.isfinite(position) or not math.isfinite(duration)
                        or position < 0 or position > 86400 or duration < 0 or duration > 86400):
                    return handler._json({"error": "Playback progress out of range"}, 400)
                if not existing or existing["episode_id"] != episode_id or existing["status"] != "in_progress":
                    con.rollback()
                    return handler._json({"error": "Start today's selected episode before saving progress"}, 409)
                con.execute(
                    "UPDATE mobicus_podcast_daily SET position_seconds=?,duration_seconds=?,"
                    "updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') WHERE local_date=? AND episode_id=? AND status='in_progress'",
                    (position,duration or None,day,episode_id))
            else:
                # Completion must come from the audio player's ended position, not an
                # arbitrary early request. The browser can still be tampered with, but
                # this prevents accidental/API misuse from locking a partially played episode.
                try:
                    position = float(body.get("position_seconds"))
                    duration = float(body.get("duration_seconds") or episode["duration_seconds"] or 0)
                except (TypeError, ValueError):
                    return handler._json({"error": "Playback completion position is required"}, 400)
                if (not math.isfinite(position) or not math.isfinite(duration)
                        or not (0 < duration <= 86400) or not (0 <= position <= 86400)
                        or position < max(0, duration - 3)):
                    return handler._json({"error": "Episode must reach its end before it can be completed"}, 409)
                if not existing or existing["episode_id"] != episode_id or existing["status"] != "in_progress":
                    con.rollback()
                    return handler._json({"error": "Start today's selected episode before completing it"}, 409)
                con.execute(
                    "INSERT INTO mobicus_podcast_daily(local_date,episode_id,status,position_seconds,duration_seconds,completed_at) "
                    "VALUES(?,?,'completed',?,?,strftime('%Y-%m-%dT%H:%M:%SZ','now')) "
                    "ON CONFLICT(local_date) DO UPDATE SET status='completed',"
                    "position_seconds=excluded.position_seconds,duration_seconds=excluded.duration_seconds,"
                    "completed_at=excluded.completed_at,updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now') "
                    "WHERE mobicus_podcast_daily.episode_id=excluded.episode_id "
                    "AND mobicus_podcast_daily.status='in_progress'",
                    (day,episode_id,float(body.get("position_seconds") or 0),
                     float(body.get("duration_seconds") or episode["duration_seconds"] or 0) or None))
                check = con.execute("SELECT status,episode_id FROM mobicus_podcast_daily WHERE local_date=?",
                                    (day,)).fetchone()
                if not check or check["episode_id"] != episode_id or check["status"] != "completed":
                    con.rollback()
                    return handler._json({"error": "Could not complete today's episode"}, 409)
            con.commit()
            row = con.execute("SELECT * FROM mobicus_podcast_daily WHERE local_date=?", (day,)).fetchone()
            return handler._json({"ok": True, "daily": dict(row)})
        return handler._json({"error": "Unknown podcast action"}, 400)
    finally:
        con.close()
