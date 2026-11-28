"""Tests for Podcast daily completion, resume and URL validation."""
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import mobicus_podcast


class Handler:
    def __init__(self, body=None, path="/api/mobicus/podcast"):
        self.body = body or {}
        self.path = path
        self.response = None
    def _body(self): return self.body
    def _json(self, value, status=200):
        self.response = (status, value)
        return self.response


class PodcastTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False)
        self.tmp.close()
        self.path = self.tmp.name
        c = self.db()
        c.execute("CREATE TABLE settings(k TEXT PRIMARY KEY,v TEXT)")
        c.execute("INSERT INTO settings(k,v) VALUES('mobicus_timezone','Asia/Singapore')")
        mobicus_podcast.init_db(c)
        c.execute("INSERT INTO mobicus_podcast_channels(title) VALUES('English')")
        c.execute("INSERT INTO mobicus_podcast_episodes(channel_id,title,audio_url) VALUES(1,'IELTS','https://cdn.example.org/episode.mp3')")
        c.execute("INSERT INTO mobicus_podcast_episodes(channel_id,title,audio_url) VALUES(1,'Second','https://cdn.example.org/second.mp3')")
        c.commit(); c.close()
    def tearDown(self):
        os.unlink(self.path)
    def db(self):
        c=sqlite3.connect(self.path); c.row_factory=sqlite3.Row; return c
    def post(self, body):
        h=Handler(body)
        with patch.object(mobicus_podcast,"_local_today",return_value="2026-11-28"):
            mobicus_podcast.handle_post(h,"/api/mobicus/podcast",self.db)
        return h.response

    def test_get_uses_server_configured_local_day_not_browser_query(self):
        h=Handler(path="/api/mobicus/podcast?date=2026-11-27")
        with patch.object(mobicus_podcast,"_local_today",return_value="2026-11-28"):
            mobicus_podcast.handle_get(h,"/api/mobicus/podcast",self.db)
        self.assertEqual(h.response[0],200)
        self.assertEqual(h.response[1]["date"],"2026-11-28")

    def test_rejects_client_supplied_date_outside_configured_local_day(self):
        result=self.post({"action":"start","local_date":"2026-11-29","episode_id":1})
        self.assertEqual(result[0],409)
        self.assertEqual(result[1]["local_date"],"2026-11-28")

    def test_progress_requires_started_episode(self):
        result=self.post({"action":"progress","local_date":"2026-11-28","episode_id":1,
                          "position_seconds":10,"duration_seconds":900})
        self.assertEqual(result[0],409)

    def test_progress_rejects_non_finite_values(self):
        self.post({"action":"start","local_date":"2026-11-28","episode_id":1})
        result=self.post({"action":"progress","local_date":"2026-11-28","episode_id":1,
                          "position_seconds":"nan","duration_seconds":900})
        self.assertEqual(result[0],400)

    def test_start_and_resume_progress(self):
        self.assertEqual(self.post({"action":"start","local_date":"2026-11-28","episode_id":1})[0],200)
        self.assertEqual(self.post({"action":"progress","local_date":"2026-11-28","episode_id":1,"position_seconds":245,"duration_seconds":900})[1]["daily"]["position_seconds"],245)
    def test_unfinished_episode_can_be_changed_before_completion(self):
        self.post({"action":"start","local_date":"2026-11-28","episode_id":1})
        self.post({"action":"progress","local_date":"2026-11-28","episode_id":1,"position_seconds":120})
        result=self.post({"action":"start","local_date":"2026-11-28","episode_id":2})
        self.assertEqual(result[0],200)
        self.assertEqual(result[1]["daily"]["episode_id"],2)
        self.assertEqual(result[1]["daily"]["position_seconds"],0)
    def test_completion_locks_out_second_episode(self):
        self.post({"action":"start","local_date":"2026-11-28","episode_id":1})
        self.assertEqual(self.post({"action":"complete","local_date":"2026-11-28","episode_id":1,"position_seconds":900,"duration_seconds":900})[0],200)
        self.assertEqual(self.post({"action":"start","local_date":"2026-11-28","episode_id":2})[0],409)
    def test_cannot_complete_different_episode_after_start(self):
        self.post({"action":"start","local_date":"2026-11-28","episode_id":1})
        self.assertEqual(self.post({"action":"complete","local_date":"2026-11-28","episode_id":2})[0],409)

    def test_cannot_mark_episode_complete_before_audio_ends(self):
        self.post({"action":"start","local_date":"2026-11-28","episode_id":1})
        early=self.post({"action":"complete","local_date":"2026-11-28","episode_id":1,
                         "position_seconds":120,"duration_seconds":900})
        self.assertEqual(early[0],409)
        self.assertIn("reach its end",early[1]["error"])
        finished=self.post({"action":"complete","local_date":"2026-11-28","episode_id":1,
                            "position_seconds":900,"duration_seconds":900})
        self.assertEqual(finished[0],200)
    def test_url_validation_blocks_local_and_non_https(self):
        for url in ("http://example.org/a.mp3","https://localhost/a.mp3","https://127.0.0.1/a.mp3","https://example.org:8443/a.mp3"):
            self.assertFalse(mobicus_podcast._valid_https_url(url))
        self.assertTrue(mobicus_podcast._valid_https_url("https://cdn.example.org/a.mp3"))
    def test_episode_requires_safe_audio_url(self):
        h=Handler({"action":"add_episode","title":"Bad","audio_url":"http://127.0.0.1/x"})
        self.assertEqual(mobicus_podcast.handle_post(h,"/api/mobicus/podcast",self.db)[0],400)


    def test_cannot_complete_without_starting_playback(self):
        result=self.post({"action":"complete","local_date":"2026-11-28","episode_id":1,
                          "position_seconds":900,"duration_seconds":900})
        self.assertEqual(result[0],409)

    def test_completion_requires_finite_duration(self):
        self.post({"action":"start","local_date":"2026-11-28","episode_id":1})
        result=self.post({"action":"complete","local_date":"2026-11-28","episode_id":1,
                          "position_seconds":900,"duration_seconds":"nan"})
        self.assertEqual(result[0],409)

if __name__ == "__main__":
    unittest.main()
