import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import requests
import facebook
import fast_news
import slnews_buffer as buffer
import slnews_youtube_direct as youtube
import slnews_tiktok as tiktok
from blogger import mirror
from scripts.check_news_delivery import problems
from scripts.merge_news_checkpoint import merge_state
from scripts.publish_news_hd import status_for


class DeliveryTests(unittest.TestCase):
    @patch.dict(os.environ, {'SLNEWS_BUFFER_API_KEY': 'test'})
    def test_cooldown_survives_merge_and_stops_requests(self):
        state = {}
        reply = Mock(status_code=429, headers={'Retry-After': '7200'})
        with patch.object(requests, 'post', return_value=reply) as call, patch('time.time', return_value=200):
            self.assertEqual(buffer.publish_buffer(state, 200)['status'], 'rate_limited')
            state = merge_state(state, {'buffer_retry_at': 90})
            self.assertEqual(state['buffer_retry_at'], 7400)
            buffer.publish_buffer(state, 500)
            call.assert_called_once()

    @patch.dict(os.environ, {'SLNEWS_BUFFER_API_KEY': 'test'})
    def test_terminal_errors_do_not_poll_again(self):
        state = {'buffer_tiktok': {'a': {'status': 'submitted', 'post_id': '1', 'provider_status': 'error'}}}
        with patch.object(buffer, 'channel_for', return_value=('org', 'ch')), patch.object(buffer, 'status_for') as poll:
            buffer.publish_buffer(state, 1000)
            poll.assert_not_called()
        self.assertEqual(state['buffer_tiktok']['a']['status'], 'failed_review_required')

    def test_buffer_identity(self):
        receipt = {'post_id': 'a', 'caption': 'caption'}
        data = {'post': {'id': 'b', 'channelId': 'ch', 'text': 'caption', 'status': 'sent'}}
        with patch.object(buffer, 'gql', return_value=data):
            with self.assertRaises(buffer.BufferError):
                buffer.status_for('key', 'ch', receipt)

    def test_tiktok_no_stale_or_duplicate(self):
        state = {'tiktok_news': {k: {'status': 'queued', 'article': {'published': ts}}
                                  for k, ts in [('old', 1), ('reserved', 49999), ('new', 49999)]},
                 'buffer_tiktok': {'reserved': {'status': 'uncertain'}}}
        self.assertEqual(tiktok.process_tiktok_queue(state, 50000, preview=True)['queued'], 1)

    def test_youtube_confirms_matching_video_only(self):
        item = {'id': 'other', 'snippet': {'channelId': youtube.TARGET_CHANNEL_ID},
                'status': {'privacyStatus': 'public', 'uploadStatus': 'processed'}}
        with patch.object(requests, 'get') as get:
            get.return_value.json.return_value = {'items': [item]}
            with self.assertRaises(ValueError):
                youtube.check_video({}, {'post_id': 'expected'}, youtube.TARGET_CHANNEL_ID)
            with self.assertRaises(ValueError):
                status_for({}, {'video_id': 'expected'})
            item['id'] = 'expected'
            self.assertTrue(youtube.check_video({}, {'post_id': 'expected'}, youtube.TARGET_CHANNEL_ID))
            item['status']['uploadStatus'] = 'rejected'
            self.assertEqual(status_for({}, {'video_id': 'expected'})['status'], 'failed_review_required')

    def test_facebook_video_id_survives_story_failure(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(facebook, 'PAGE_ID', 'page'), \
                patch.object(facebook, 'PAGE_TOKEN', 'fake'), patch.object(requests, 'post') as post, \
                patch.object(facebook, 'share_video_story', return_value=False):
            path = Path(folder) / 'test.mp4'
            path.write_bytes(b'test')
            post.return_value.status_code = 200
            post.return_value.json.return_value = {'id': '123'}
            self.assertEqual(facebook.upload_video_receipt(path, 'caption'),
                             {'id': '123', 'story_accepted': False})

    def test_blogger_oauth_sanitized(self):
        error = HTTPError('url', 400, '', {}, io.BytesIO(b'{"error":"invalid_grant","error_description":"sensitive"}'))
        with patch.object(mirror, 'urlopen', side_effect=error), self.assertRaises(RuntimeError) as caught:
            mirror.request('https://oauth2.googleapis.com/token')
        self.assertIn('invalid_grant', str(caught.exception))
        self.assertNotIn('sensitive', str(caught.exception))

    def test_blogger_retains_known_receipts(self):
        article = {'id': 'a'*24, 'published': 99, 'title_si': 'පුවත'}
        state = {'stories': {'s': {'article': article, 'receipts': {'facebook': {'id': '1'}}}},
                 'blogger_posts': {article['id']: {'id': '2'}}}
        env = dict(BLOGGER_CLIENT_ID='test', BLOGGER_CLIENT_SECRET='test', BLOGGER_REFRESH_TOKEN='test',
                   SLNEWS_BLOGGER_URL=mirror.HOME, SLNEWS_BLOGGER_PUBLISH_ENABLED='true')
        with patch.dict(os.environ, env), patch('time.time', return_value=100), \
                patch.object(Path, 'read_text', return_value=json.dumps(state)), \
                patch.object(mirror, 'request', side_effect=[{'access_token': 'fake'},
                    {'name': 'SL News', 'url': mirror.HOME, 'id': 'site'}, {}]) as call, \
                patch.object(mirror, 'brief_for') as brief:
            mirror.main()
            self.assertEqual(call.call_count, 3)
            brief.assert_not_called()

    def test_feed_failures_are_isolated(self):
        reply = Mock(status_code=403)
        reply.raise_for_status.side_effect = requests.HTTPError()
        with patch.object(fast_news, 'SOURCES', [('source', 'https://example.org/')]), \
                patch.object(requests, 'get', return_value=reply) as get:
            self.assertEqual(fast_news.collect(100)[1][0]['http'], 403)
            get.assert_called_once()
            get.side_effect = [requests.Timeout(), Mock(status_code=200, content=b'<html/>')]
            with patch('time.sleep'):
                self.assertEqual(fast_news.collect(100)[1][0]['error'], 'empty_or_invalid_feed')

    def test_provider_failure_visible(self):
        self.assertEqual(problems({'tiktok_buffer': {'status': 'rate_limited'}},
                                  {'status': 'ready'}), ['tiktok_buffer'])
        self.assertEqual(problems({'preview': True}, {}), [])

    def test_repeated_warning_title_keeps_recent_delivery(self):
        now = 2000000
        item = {'id': 'same', 'link': 'https://example.org/current.xml',
                'source': fast_news.OFFICIAL_WEATHER_SOURCE, 'published': now - 400}
        record = {'article': dict(item, link='https://example.org/old.xml', published=1),
                  'receipts': {'facebook': {'id': 'fb', 'at': now - 200},
                               'telegram': {'id': 'tg', 'at': now - 200}}}
        state = {'stories': {'same': record}}
        fast_news.reconcile_stories(state, [item], now)
        self.assertEqual(item['id'], 'same')
        with patch.object(fast_news, 'publishable', return_value=True):
            sender = Mock()
            fast_news.deliver(state, [item], now, sender=sender)
            sender.assert_not_called()
        later = dict(item, link='https://example.org/next.xml', published=now)
        fast_news.reconcile_stories(state, [later], now)
        self.assertNotEqual(later['id'], 'same')
        retry = dict(later, id='same')
        fast_news.reconcile_stories(state, [retry], now + 60)
        self.assertEqual(later['id'], retry['id'])
