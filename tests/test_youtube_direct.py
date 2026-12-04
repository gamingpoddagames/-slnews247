import unittest
from unittest.mock import patch, Mock
import os
import slnews_youtube_direct as yt

class DirectYoutubeTests(unittest.TestCase):
    def test_missing_oauth_keeps_buffer(self):
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_OAUTH_JSON':''}),patch.object(yt,'publish_youtube',return_value={'status':'daily_limit'}) as buf:
            self.assertEqual(yt.publish_news_youtube({},0)['status'],'daily_limit')
            buf.assert_called_once()
    def test_preview_no_auth(self):
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_OAUTH_JSON':'{}'}),patch.object(yt,'get_token') as auth:
            self.assertEqual(yt.publish_news_youtube({},0,preview=True)['status'],'preview')
            auth.assert_not_called()
    def test_wrong_channel_refused(self):
        response=Mock()
        response.json.return_value={'items':[{'id':'wrong'}]}
        with patch.object(yt.requests,'get',return_value=response):
            with self.assertRaises(ValueError):
                yt.verify_channel({})
    def test_public_news(self):
        body=yt.metadata({'title_si':'පුවත'},'විස්තර')
        self.assertEqual(body['status']['privacyStatus'],'public')
        self.assertEqual(body['snippet']['categoryId'],'25')

    def test_suspension_pause_prevents_all_upload_routes(self):
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_UPLOAD_PAUSED':'true','SLNEWS_YOUTUBE_OAUTH_JSON':'{}'}), patch.object(yt,'get_token') as auth, patch.object(yt,'publish_youtube') as buf:
            report=yt.publish_news_youtube({},0)
            self.assertEqual(report['status'],'account_authorization_required')
            self.assertEqual(report['submitted'],0)
            auth.assert_not_called()
            buf.assert_not_called()
