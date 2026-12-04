import unittest
from unittest.mock import patch, Mock
import os
import slnews_youtube_direct as yt

class DirectYoutubeTests(unittest.TestCase):
    def test_missing_oauth_stays_disconnected(self):
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_OAUTH_JSON':''}),patch.object(yt,'get_token') as auth:
            self.assertEqual(yt.publish_news_youtube({},0)['status'],'setup_required')
            auth.assert_not_called()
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
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_UPLOAD_PAUSED':'true','SLNEWS_YOUTUBE_OAUTH_JSON':'{}'}), patch.object(yt,'get_token') as auth:
            report=yt.publish_news_youtube({},0)
            self.assertEqual(report['status'],'account_authorization_required')
            self.assertEqual(report['submitted'],0)
            auth.assert_not_called()


    def test_exact_new_channel_only(self):
        response=Mock()
        response.json.return_value={'items':[{'id':yt.TARGET_CHANNEL_ID}]}
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_CHANNEL_ID':yt.TARGET_CHANNEL_ID}),patch.object(yt.requests,'get',return_value=response):
            self.assertEqual(yt.verify_channel({}),yt.TARGET_CHANNEL_ID)
        with patch.dict(os.environ,{'SLNEWS_YOUTUBE_CHANNEL_ID':''}),patch.object(yt.requests,'get',return_value=response):
            with self.assertRaises(ValueError):
                yt.verify_channel({})

    def test_required_scopes_are_checked_before_upload(self):
        import json
        raw=json.dumps({'client_id':'test','client_secret':'test','refresh_token':'test'})
        response=Mock()
        response.json.return_value={'access_token':'fake','scope':yt.SCOPES[1]}
        with patch.object(yt.requests,'post',return_value=response):
            with self.assertRaises(ValueError):
                yt.get_token(raw)
        response.json.return_value={'access_token':'fake','scope':' '.join(yt.SCOPES)}
        with patch.object(yt.requests,'post',return_value=response):
            self.assertEqual(yt.get_token(raw),'fake')
