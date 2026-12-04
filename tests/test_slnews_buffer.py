import unittest
from unittest.mock import patch
import os
import time
from slnews_buffer import channel_for, publish_buffer, BufferError
from scripts.merge_news_checkpoint import merge_state

class BufferNewsTests(unittest.TestCase):
    def test_missing_key_never_calls_network(self):
        with patch.dict(os.environ, {"SLNEWS_BUFFER_API_KEY": ""}), patch("slnews_buffer.gql") as call:
            self.assertEqual(publish_buffer({}, time.time())["status"], "setup_required")
            call.assert_not_called()

    def test_wrong_channel_refused(self):
        with patch("slnews_buffer.gql", side_effect=[
            {"account": {"organizations": [{"id": "org"}]}},
            {"channels": [{"id": "wrong", "service": "tiktok", "externalLink": "https://www.tiktok.com/@sadalee1"}]}]):
            with self.assertRaises(BufferError):
                channel_for("key")

    def test_correct_channel(self):
        with patch("slnews_buffer.gql", side_effect=[
            {"account": {"organizations": [{"id": "org"}]}},
            {"channels": [{"id": "right", "service": "tiktok", "externalLink": "https://www.tiktok.com/@slnewstwentyfourseven", "metadata": {"defaultToReminders": False}}]}]):
            self.assertEqual(channel_for("key"), ("org", "right"))

    def test_never_upload_unconfirmed_telegram_video(self):
        ident = "a"*24
        state = {"reels": {ident: {"article": {"id": ident, "published": time.time()-10},
            "destinations": {"facebook": "accepted"}}}}
        with patch.dict(os.environ, {"SLNEWS_BUFFER_API_KEY": "key"}), patch("slnews_buffer.channel_for", return_value=("org", "channel")), patch("slnews_buffer.upload") as upload:
            publish_buffer(state, time.time())
            upload.assert_not_called()

    def test_no_replay_after_uncertain_attempt(self):
        ident = "a"*24
        state = {"buffer_tiktok": {ident: {"status": "uncertain"}}, "reels": {ident: {"article": {"id": ident, "published": time.time()-10}, "destinations": {"telegram": "accepted"}}}}
        with patch.dict(os.environ, {"SLNEWS_BUFFER_API_KEY": "key"}), patch("slnews_buffer.channel_for", return_value=("org", "channel")), patch("slnews_buffer.upload") as upload:
            publish_buffer(state, time.time())
            upload.assert_not_called()

    def test_merge_keeps_completed_receipt(self):
        merged = merge_state({"buffer_tiktok": {"a": {"status": "completed", "post_id": "p"}}},
                             {"buffer_tiktok": {"a": {"status": "uncertain"}}})
        self.assertEqual(merged["buffer_tiktok"]["a"]["status"], "completed")
