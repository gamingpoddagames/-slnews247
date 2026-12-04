import os
import time
import unittest
from unittest.mock import patch
import slnews_youtube_buffer as yt
from scripts.merge_news_checkpoint import merge_state

class YoutubeBufferTests(unittest.TestCase):
    def test_exact_handle(self):
        with patch.object(yt, "gql", side_effect=[{"account":{"organizations":[{"id":"org"}]}},
            {"channels":[{"id":"good","service":"youtube","externalLink":"https://www.youtube.com/@worldnewsinsinhsla"}]}]):
            self.assertEqual(yt.channel_for("key"), ("org","good"))

    def test_exact_buffer_channel_id(self):
        with patch.dict(os.environ, {"SLNEWS_YOUTUBE_CHANNEL_ID":""}), patch.object(yt, "gql", side_effect=[{"account":{"organizations":[{"id":"org"}]}},
            {"channels":[{"id":"good","service":"youtube","externalLink":"https://www.youtube.com/channel/UCTIUUb859X_xoizWSif6YIA"}]}]):
            self.assertEqual(yt.channel_for("key"), ("org","good"))

    def test_other_channel_not_used(self):
        with patch.dict(os.environ, {"SLNEWS_YOUTUBE_CHANNEL_ID":""}), patch.object(yt, "gql", side_effect=[{"account":{"organizations":[{"id":"org"}]}},
            {"channels":[{"id":"bad","service":"youtube","externalLink":"https://www.youtube.com/@punchinanamaga"}]}]):
            with self.assertRaises(yt.BufferError):
                yt.channel_for("key")

    def test_youtube_settings(self):
        payload=yt.post_input({"title_si":"අලුත් පුවත"}, "description", "channel", "asset")
        self.assertEqual(payload["metadata"]["youtube"]["categoryId"], "25")
        self.assertEqual(payload["metadata"]["youtube"]["privacy"], "public")
        self.assertEqual(payload["metadata"]["youtube"]["type"], "short")
        self.assertEqual(payload["assets"], [{"video":{"id":"asset"}}])

    def test_preview_does_not_connect(self):
        with patch.object(yt, "channel_for") as connect:
            self.assertEqual(yt.publish_youtube({},time.time(),preview=True)["status"],"preview")
            connect.assert_not_called()

    def test_facebook_receipts_control_youtube_schedule(self):
        self.assertTrue(yt.facebook_delivered({"destinations":{"facebook":"accepted"}}))
        self.assertTrue(yt.facebook_delivered({"destinations":{"facebook":{"id":"fb-post"}}}))
        self.assertFalse(yt.facebook_delivered({"destinations":{"telegram":"accepted"}}))
        self.assertFalse(yt.facebook_delivered({"destinations":{"facebook":"failed"}}))

    def test_capacity_uses_submission_not_last_poll(self):
        now=time.time()
        state={"buffer_youtube":{"a":{"status":"completed","submitted_at":now-90000,"checked_at":now-10},
                                 "b":{"status":"completed","submitted_at":now-90000,"checked_at":now-5}}}
        with patch.dict(os.environ, {"SLNEWS_BUFFER_API_KEY":"key"}), patch.object(yt,"channel_for",return_value=("org","ch")):
            self.assertEqual(yt.publish_youtube(state,now)["status"],"ready")

    def test_separate_receipts(self):
        result=merge_state({"buffer_tiktok":{"id":{"status":"completed"}},"buffer_youtube":{"id":{"status":"completed","post_id":"yt"}}},
            {"buffer_youtube":{"id":{"status":"uncertain"}}})
        self.assertEqual(result["buffer_tiktok"]["id"]["status"],"completed")
        self.assertEqual(result["buffer_youtube"]["id"]["status"],"completed")
