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

    def test_cta_failure_preserves_original_and_upload_diagnostics(self):
        import tempfile
        from pathlib import Path
        ident = 'a' * 24
        state = {'reels': {ident: {'article': {'id': ident, 'title_si': 'News', 'published': 100},
                                  'destinations': {'facebook': 'accepted'}}}}
        with tempfile.TemporaryDirectory() as folder:
            old = os.getcwd()
            try:
                os.chdir(folder)
                path = Path('output/reels') / (ident + '.mp4')
                path.parent.mkdir(parents=True)
                path.write_bytes(b'original news video')
                Path(str(path) + '.attribution.json').write_text('{}')
                response = Mock()
                response.status_code = 400
                response.json.return_value = {'error': {'errors': [{'reason': 'invalidTitle'}]}}
                response.raise_for_status.side_effect = yt.requests.HTTPError(response=response)
                with patch.dict(os.environ, {'SLNEWS_YOUTUBE_OAUTH_JSON': '{}',
                                             'SLNEWS_YOUTUBE_UPLOAD_PAUSED': 'false',
                                             'SLNEWS_EXACT_EVENT_ONLY': 'false'}), \
                     patch.object(yt, 'get_token', return_value='fake'), \
                     patch.object(yt, 'verify_channel', return_value=yt.TARGET_CHANNEL_ID), \
                     patch.object(yt, 'caption_for', return_value='News'), \
                     patch.object(yt, 'render_youtube_cta', side_effect=RuntimeError('render failed')), \
                     patch.object(yt.requests, 'post', return_value=response) as upload, \
                     patch.object(yt, 'claim') as claim:
                    report = yt.publish_news_youtube(state, 100)
                self.assertEqual(report['cta_fallbacks'], 1)
                self.assertEqual(report['errors'], ['upload_initialize:HTTPError:http_400:invalidTitle'])
                self.assertEqual(upload.call_args.kwargs['headers']['X-Upload-Content-Length'],
                                 str(path.stat().st_size))
                claim.assert_not_called()
                self.assertEqual(state['buffer_youtube'], {})
            finally:
                os.chdir(old)
