import copy
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
import fast_news as pipeline

class NewsTests(unittest.TestCase):
    def test_native_freshness_and_broken_xml(self):
        now = time.time()
        fresh = datetime.fromtimestamp(now - 60, timezone.utc).isoformat()
        xml = f'''<rss><channel><item><title>ශ්‍රී ලංකාවේ අලුත් පුවතක්</title><link>https://example.com/a</link><pubDate>{fresh}</pubDate><description>පුවත් සාරාංශයකි</description></item><item><title>පැරණි පුවතක්</title><link>https://example.com/old</link><pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate></item><item><title>Undated story</title><link>https://example.com/undated</link></item></channel></rss>'''
        stories, total = pipeline.parse_feed(xml.encode(), 'Test', now)
        self.assertEqual(total, 3)
        self.assertEqual(len(stories), 1)
        self.assertEqual(stories[0]['link'], 'https://example.com/a')
        self.assertEqual(pipeline.fingerprint('ශ්‍රී ලංකා!'), pipeline.fingerprint('ශ්‍රී ලංකා'))

    def test_receipts_and_partial_failure(self):
        story = {'id':'one', 'published':time.time(), 'title_si':'මාතර සිද්ධිය', 'summary_si':'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.', 'source':'Test','link':'https://example.com'}
        state = {}
        calls = []
        def sender(name, article):
            calls.append(name)
            if name == 'facebook' and calls.count(name) == 1:
                return {'error':'api_rejected'}
            return {'id':'123'}
        with tempfile.TemporaryDirectory() as directory, patch.object(pipeline, 'STATE_FILE', Path(directory)/'state.json'):
            result, _ = pipeline.deliver(state, [story], time.time(), sender=sender)
            self.assertEqual(result['facebook']['failed'], 1)
            pipeline.deliver(state, [story], time.time(), sender=sender)
            self.assertEqual(calls, ['telegram','facebook','facebook'])
            saved = Path(directory, 'state.json').read_text()
            pipeline.deliver(state, [dict(story, id='two')], time.time(), preview=True, sender=sender)
            self.assertEqual(Path(directory, 'state.json').read_text(), saved)
            self.assertEqual(len(calls),3)

    def test_missing_approved_event_photo_stays_pending_not_api_failed(self):
        story = {'id': 'one', 'published': time.time(), 'title_si': 'මාතර සිද්ධිය',
                 'summary_si': 'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
                 'source': 'Test', 'link': 'https://example.com/incident'}
        state = {}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(pipeline, 'STATE_FILE', Path(directory) / 'state.json'):
            result, selected = pipeline.deliver(
                state, [story], time.time(),
                sender=lambda platform, item: {'error': 'exact_event_photo_required'})
        self.assertEqual(len(selected), 1)
        self.assertEqual(result['telegram']['awaiting_event_photo'], 1)
        self.assertEqual(result['facebook']['awaiting_event_photo'], 1)
        self.assertEqual(result['telegram']['failed'], 0)
        self.assertEqual(result['facebook']['failed'], 0)
        self.assertEqual(state['stories']['one']['receipts'], {})
        self.assertFalse(state['stories']['one']['uncertain'])

    def test_lost_response_does_not_repeat_or_block_new_story(self):
        story = {'id':'one','published':time.time(),'title_si':'මාතර සිද්ධිය','summary_si':'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.','source':'Test','link':'https://example.com'}
        state = {}
        calls = []
        def sender(name, article):
            calls.append((name,article['id']))
            raise TimeoutError()
        with tempfile.TemporaryDirectory() as directory, patch.object(pipeline, 'STATE_FILE', Path(directory)/'state.json'):
            pipeline.deliver(state, [story], time.time(), sender=sender)
            pipeline.deliver(state, [story, dict(story,id='two')], time.time(), sender=sender)
        self.assertEqual(calls, [('telegram','one'),('facebook','one'),('telegram','two'),('facebook','two')])

if __name__ == '__main__':
    unittest.main()

class PresentationTests(unittest.TestCase):
    def test_caption_has_no_visible_source_or_url(self):
        article = {'title_si':'ශ්‍රී ලංකා පුවත්', 'summary_si':'පුවත් කෙටියෙන්',
                   'source':'Publisher', 'link':'https://example.com/story', 'published':time.time()}
        text = pipeline.caption(article)
        self.assertNotIn('Publisher', text)
        self.assertNotIn(article['link'], text)
        self.assertIn('https://asiafilm.org/4/d3112ec57056454b827d46eab87de1df', text)
        self.assertNotIn('මූලාශ්‍රය', text)
        self.assertIn('SL NEWS 24/7', text)

    def test_photo_post_request_uses_uploaded_image(self):
        from unittest.mock import MagicMock
        article = {'id':'one', 'title_si':'මාතර සිද්ධිය',
                   'summary_si':'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
                   'published':time.time()}
        reply = MagicMock(ok=True)
        reply.json.return_value = {'ok':True,'result':{'message_id':99}}
        with tempfile.TemporaryDirectory() as directory:
            img = Path(directory, 'test.jpg')
            img.write_bytes(b'photo' * 300)
            with patch('real_photo.select_real_photo', return_value=(str(img), 'verified_event_photo', None)), \
                 patch('image.news_card', return_value=str(img)) as card, \
                 patch.dict(os.environ, {'TG_TOKEN':'test','TG_CHAT_ID':'test'}), \
                 patch('requests.post', return_value=reply) as request:
                result = pipeline.send_text('telegram', article)
                self.assertEqual(result['format'], 'verified_event_photo')
                card.assert_called_once_with(article, image_path=str(img), illustrative=False)
                self.assertTrue(request.call_args.args[0].endswith('/sendPhoto'))

    def test_cbsl_news_post_uploads_genuine_named_building_photo(self):
        from unittest.mock import MagicMock
        article = {'id': 'bank', 'title_si': 'මහ බැංකුව පොලී අනුපාතය වැඩි කරයි',
                   'summary_si': 'මහ බැංකුවේ මණ්ඩලය පොලී අනුපාතය ඉහළ දැමීමට තීරණය කර ඇති බව නිවේදනය කර තිබේ.',
                   'published': time.time()}
        credit = {'label_si': 'ශ්‍රී ලංකා මහ බැංකුවේ ගොඩනැගිල්ල',
                  'source': 'https://commons.wikimedia.org/wiki/File:Sri_lanka2024.png',
                  'license': 'CC BY 4.0', 'creator': 'Zsastaba',
                  'license_url': 'https://creativecommons.org/licenses/by/4.0/'}
        response = MagicMock(ok=True)
        response.json.return_value = {'ok': True, 'result': {'message_id': 120}}
        with tempfile.TemporaryDirectory() as directory:
            photo = Path(directory, 'bank.jpg')
            photo.write_bytes(b'jpg-test' * 250)
            with patch('real_photo.select_real_photo',
                       return_value=(str(photo), 'verified_institution_photo', credit)), \
                 patch('image.news_card', return_value=str(photo)) as renderer, \
                 patch.dict(os.environ, {'TG_TOKEN': 'test', 'TG_CHAT_ID': 'test'}), \
                 patch('requests.post', return_value=response) as sender:
                result = pipeline.send_text('telegram', article)
        self.assertEqual(result['format'], 'verified_institution_photo')
        renderer.assert_called_once_with(
            article, image_path=str(photo), illustrative=False,
            photo_label='ශ්‍රී ලංකා මහ බැංකුවේ ගොඩනැගිල්ල')
        self.assertIn('Zsastaba', sender.call_args.kwargs['data']['caption'])
        self.assertNotIn(credit['label_si'], sender.call_args.kwargs['data']['caption'])
        self.assertIn('creativecommons.org/licenses/by/4.0/',
                      sender.call_args.kwargs['data']['caption'])
        self.assertTrue(sender.call_args.args[0].endswith('/sendPhoto'))

    def test_missing_media_publishes_branded_graphic(self):
        from unittest.mock import MagicMock
        article = {'id': 'headline', 'title_si': 'මාතර සිද්ධිය',
                   'summary_si': 'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
                   'published': time.time()}
        reply = MagicMock(ok=True)
        reply.json.return_value = {'ok': True, 'result': {'message_id': 81}}
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory, 'headline.png')
            image.write_bytes(b'news-card' * 200)
            with patch.dict(os.environ, {'ALLOW_HEADLINE_CARD_FALLBACK': 'true',
                                         'ARTICLE_PREVIEW_FALLBACK': 'true',
                                         'TG_TOKEN': 'test', 'TG_CHAT_ID': 'test'}), \
                 patch('real_photo.select_real_photo', return_value=(None, None, None)), \
                 patch('image.news_card', return_value=str(image)) as render, \
                 patch('requests.post', return_value=reply) as sender:
                result = pipeline.send_text('telegram', article)
        self.assertEqual(result['format'], 'branded_news_graphic')
        render.assert_called_once_with(article, graphic_fallback=True)
        self.assertTrue(sender.call_args.args[0].endswith('/sendPhoto'))

    def test_production_requires_real_photo(self):
        article = {'id': 'strict', 'title_si': 'මාතර සිද්ධිය',
                   'summary_si': 'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
                   'published': time.time()}
        with patch.dict(os.environ, {'NEWS_REQUIRE_REAL_MEDIA': 'true'}), \
             patch('real_photo.select_real_photo', return_value=(None, None, None)), \
             patch('image.news_card') as render, \
             patch('requests.post') as sender:
            render.return_value = None
            self.assertEqual(pipeline.send_text('facebook', article)['error'], 'news_card_failed')
        render.assert_called_once_with(article, graphic_fallback=True)
        sender.assert_not_called()

    def test_unrelated_contextual_photo_is_never_published(self):
        article = {'id': 'two', 'title_si': 'මාතර සිද්ධිය',
                   'summary_si': 'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
                   'published': time.time()}
        with patch('real_photo.select_real_photo',
                   return_value=('other-event.jpg', 'licensed_context_photo', {})), \
             patch('image.news_card', return_value=None) as render, \
             patch('requests.post') as request:
            result = pipeline.send_text('telegram', article)
        self.assertEqual(result['error'], 'news_card_failed')
        render.assert_called_once_with(article, graphic_fallback=True)
        request.assert_not_called()

class ExactEventMediaTests(unittest.TestCase):
    def test_missing_fallback_card_never_publishes(self):
        article = {'id':'new', 'title_si':'මාතර සිද්ධිය',
                   'summary_si':'මාතර සිද්ධිය සම්බන්ධයෙන් මේ වනවිට පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
                   'published':time.time(), 'link':'https://example.com/a'}
        with patch('real_photo.select_real_photo', return_value=(None, None, None)), \
             patch('image.news_card', return_value=None) as render, \
             patch('requests.post') as sender:
            result = pipeline.send_text('telegram', article)
        self.assertEqual(result['error'], 'news_card_failed')
        render.assert_called_once_with(article, graphic_fallback=True)
        sender.assert_not_called()

    def test_exact_story_and_nonreuse_guards(self):
        import hashlib, io, json
        import media
        from PIL import Image
        from unittest.mock import MagicMock
        stream=io.BytesIO();Image.new('RGB',(800,800),'blue').save(stream,format='JPEG')
        blob=stream.getvalue();digest=hashlib.sha256(blob).hexdigest()
        a={'id':'one','link':'https://example.com/one'}
        b={'id':'two','link':'https://example.com/two'}
        asset={'article_url':a['link'],'verified_event':True,'rights_verified':True,
               'attribution_required':False,'verification_notes':'Exact event reviewed',
               'rights_evidence':'Owner permission recorded','sha256':digest,'url':'https://example.com/media.jpg'}
        response=MagicMock();response.content=blob
        old=os.getcwd()
        with tempfile.TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                registry=Path('registry.json');usage=Path('usage.json')
                with patch.object(media,'REGISTRY',registry),patch.object(media,'USAGE',usage),patch('requests.get',return_value=response) as request:
                    self.assertIsNone(media.choose_photo(a))
                    request.assert_not_called()
                    registry.write_text(json.dumps({'one':dict(asset,article_url='wrong')}))
                    self.assertIsNone(media.choose_photo(a))
                    registry.write_text(json.dumps({'one':asset,'two':dict(asset,article_url=b['link'])}))
                    self.assertIsNotNone(media.choose_photo(a))
                    self.assertIsNotNone(media.choose_photo(a))
                    self.assertIsNone(media.choose_photo(b))
                    registry.write_text(json.dumps({'one':dict(asset,rights_verified=False)}))
                    self.assertIsNone(media.choose_photo(a))
            finally:
                os.chdir(old)

class GenuineVideoTests(unittest.TestCase):
    def test_photo_and_unverified_video_cannot_enter_video_branch(self):
        import json, media
        article={'id':'one','link':'https://example.com/story'}
        asset={'article_url':article['link'],'verified_event':True,'rights_verified':True,
               'attribution_required':False,'verification_notes':'Reviewed story',
               'rights_evidence':'Permission on file','sha256':'test','url':'https://example.com/clip.mp4'}
        with tempfile.TemporaryDirectory() as directory:
            registry=Path(directory,'registry.json')
            with patch.object(media,'REGISTRY',registry),patch('requests.get') as download:
                registry.write_text(json.dumps({'one':asset}))
                self.assertIsNone(media.choose_video(article))
                registry.write_text(json.dumps({'one':{'video':asset}}))
                self.assertIsNone(media.choose_video(article))
                download.assert_not_called()

class EditorialTests(unittest.TestCase):
    def test_exact_article_review_and_official_video_guards(self):
        import editorial,json
        article={'id':'a','link':'https://example.com/story'}
        brief={'article_url':article['link'],'facts_reviewed':True,'source_refs':['https://example.com/source'],
               'body_si':'කරුණු තහවුරු කළ අපගේම පුවත් සාරාංශයකි.',
               'official_video_url':'https://www.youtube.com/watch?v=test',
               'official_video_verified':True,'official_video_evidence':'Article embeds exact official event clip'}
        with tempfile.TemporaryDirectory() as directory:
            file=Path(directory,'briefs.json')
            with patch.object(editorial,'BRIEFS',file):
                file.write_text(json.dumps({'a':brief}))
                self.assertEqual(editorial.brief_for(article)['body_si'],brief['body_si'])
                self.assertEqual(editorial.official_video_for(article),brief['official_video_url'])
                self.assertEqual(editorial.brief_for(dict(article,link='wrong')), {})
                file.write_text(json.dumps({'a':dict(brief,official_video_verified=False)}))
                self.assertIsNone(editorial.official_video_for(article))

class EditorialDeliveryTests(unittest.TestCase):
    def test_original_brief_is_shared_once_without_resending_headline(self):
        article={'id':'a','title_si':'පුවත','summary_si':'කෙටි පුවත','published':time.time(),'link':'https://example.com/a'}
        state={}
        with patch('editorial.brief_for',return_value={'body_si':'අපේම වචනවලින් ලියූ විස්තරාත්මක සාරාංශය.'}),patch.object(pipeline,'save'),patch.object(pipeline,'send_text',return_value={'id':'10'}) as send:
            pipeline.share_editorial_update(state,[article],time.time(),False)
            pipeline.share_editorial_update(state,[article],time.time(),False)
            self.assertEqual(send.call_count,2)
            self.assertTrue(send.call_args.args[1]['title_si'].startswith('විස්තරාත්මක පුවත'))

class PublisherPlayerTests(unittest.TestCase):
    def test_only_single_exact_article_player_is_selected(self):
        from publisher_videos import extract_video,youtube_watch
        clip='https://www.youtube.com/embed/X5LpOsYyDiU?feature=oembed'
        self.assertEqual(youtube_watch(clip),'https://www.youtube.com/watch?v=X5LpOsYyDiU')
        self.assertIsNone(extract_video('<footer><iframe src="'+clip+'"></iframe></footer>'))
        self.assertEqual(extract_video('<div class="td-post-content"><iframe src="'+clip+'"></iframe></div>'),'https://www.youtube.com/watch?v=X5LpOsYyDiU')
        self.assertIsNone(extract_video('<div class="entry-content"><iframe src="'+clip+'"></iframe><iframe src="https://youtube.com/embed/x3CE2K5CwT8"></iframe></div>'))
        self.assertIsNone(youtube_watch('https://youtube.com/embed/live_stream?channel=wrong'))


class MixedScriptCardTests(unittest.TestCase):
    def test_english_words_are_preserved_in_sinhala_titles(self):
        from image import script_runs
        title = 'LAUGFS ගෑස් 12.5kg Rs. 5,995'
        self.assertEqual(''.join(script_runs(title)), title)
        self.assertIn('LAUGFS', ''.join(script_runs(title)))
        self.assertIn('ගෑස්', ''.join(script_runs(title)))

    def test_mixed_script_card_can_render_without_missing_glyph_substitution(self):
        from PIL import Image, ImageDraw
        from image import mixed_width, draw_mixed
        canvas = Image.new('RGB', (1200, 200), 'black')
        draw = ImageDraw.Draw(canvas)
        title = 'LAUGFS ගෑස් 12.5kg මිල අඩු කරයි'
        self.assertGreater(mixed_width(draw, title, 45), 200)
        self.assertGreater(draw_mixed(draw, (20, 100), title, 45), 200)
        self.assertIsNotNone(canvas.getbbox())



class CompleteStoryTests(unittest.TestCase):
    def test_clipped_excerpt_never_shows_dangling_fragment(self):
        raw = ('මාතර ප්‍රදේශයේ නිවසක් තුළදී පුද්ගලයෙකු ඝාතනය කර තිබේ. '
               'මියගිය පුද්ගලයා වයස අවුරුදු 39ක අයෙකි. අදාළ…')
        self.assertEqual(pipeline.complete_sentences(raw),
                         'මාතර ප්‍රදේශයේ නිවසක් තුළදී පුද්ගලයෙකු ඝාතනය කර තිබේ. '
                         'මියගිය පුද්ගලයා වයස අවුරුදු 39ක අයෙකි.')
        self.assertNotIn('…', pipeline.complete_sentences(raw))

    def test_rss_summary_preserves_full_complete_sentences(self):
        now = time.time()
        pub = datetime.fromtimestamp(now-30, timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
        summary = ('පළමු වැදගත් වාක්‍යය සම්පූර්ණයි. ' +
                   'දෙවන වාක්‍යයේ සවිස්තරාත්මක කරුණු ' * 12 + 'අවසන් වේ. '
                   'තවත් අසම්පූර්ණ')
        xml = f'<rss><channel><item><title>දෙවන වාක්‍යයේ සවිස්තරාත්මක කරුණු පිළිබඳ පුවතක්</title><link>https://example.com/1</link><pubDate>{pub}</pubDate><description>{summary}</description></item></channel></rss>'
        stories, _ = pipeline.parse_feed(xml.encode(), 'Test', now)
        self.assertEqual(stories[0]['summary_si'], pipeline.complete_sentences(summary))
        self.assertTrue(stories[0]['summary_si'].endswith('අවසන් වේ.'))
        self.assertGreater(len(stories[0]['summary_si']), 200)

    def test_caption_omits_partial_sentence(self):
        story={'title_si':'මාතර ප්‍රදේශයේ මනුෂ්‍ය ඝාතනයක්',
               'summary_si':'පළමු වාක්‍යය සම්පූර්ණයි. අදාළ…',
               'published':time.time()}
        caption=pipeline.caption(story)
        self.assertIn('පළමු වාක්‍යය සම්පූර්ණයි.', caption)
        self.assertNotIn('අදාළ…', caption)



class QualityGateTests(unittest.TestCase):
    def test_mismatched_sports_and_veterinary_description_is_rejected(self):
        title = 'ශ්‍රී ලංකා පාපන්දු කණ්ඩායමේ නායක සුජාන් පෙරේරා සමුදෙයි'
        wrong = 'පශු වෛද්‍ය නිලධාරීන්ගේ සංගමය අද වෘත්තීය සමිති ක්‍රියාමාර්ගයක නිරත වීමට තීරණය කර තිබේ.'
        self.assertFalse(pipeline.relevant_summary(title, wrong))
        self.assertFalse(pipeline.publishable({'title_si':title,'summary_si':wrong}))

    def test_complete_matching_body_is_publishable(self):
        story = {'title_si':'මාතර ප්‍රදේශයේ ඝාතනයක්',
                 'summary_si':'මාතර ප්‍රදේශයේ නිවසක් තුළදී පුද්ගලයෙකු ඝාතනය කර ඇති අතර පොලිසිය විමර්ශන ආරම්භ කර තිබේ.'}
        self.assertTrue(pipeline.publishable(story))

    def test_empty_story_is_not_sent_or_checkpointed(self):
        article = {'id':'empty', 'title_si':'පාපන්දු ක්‍රීඩා පුවතක්',
                   'summary_si':'', 'published':time.time()}
        with patch.object(pipeline, 'save'), patch.object(pipeline, 'send_text') as send:
            result, selected = pipeline.deliver({}, [article], time.time())
        self.assertEqual(selected, [])
        self.assertEqual(result['facebook']['sent'], 0)
        send.assert_not_called()



class ReviewedFootageEditsTests(unittest.TestCase):
    def test_ads_require_review_and_valid_intervals(self):
        from unittest.mock import patch
        from video import trim_reviewed_ad_segments
        with patch('video.probe_footage', return_value={'duration':40, 'has_audio':True}):
            with self.assertRaises(ValueError):
                trim_reviewed_ad_segments('in.mp4','out.mp4',[[4,9]],reviewed=False)
            with self.assertRaises(ValueError):
                trim_reviewed_ad_segments('in.mp4','out.mp4',[[10,5]],reviewed=True)
            with self.assertRaises(ValueError):
                trim_reviewed_ad_segments('in.mp4','out.mp4',[[3,14],[12,21]],reviewed=True)
            with patch('video.subprocess.run') as run:
                path=trim_reviewed_ad_segments('in.mp4','out.mp4',[[3,8],[28,33]],reviewed=True)
                self.assertEqual(path,'out.mp4')
                cmd=run.call_args.args[0]
                self.assertIn('-an',cmd)
                self.assertIn('concat=n=3:v=1:a=0[out]',cmd[cmd.index('-filter_complex')+1])



class AutomaticAdCandidateTests(unittest.TestCase):
    def test_black_and_silent_transition_flags_intro_only_for_review(self):
        from ad_detector import candidate_intervals
        candidates = candidate_intervals(120, [(10, 10.5)], [(10, 11)])
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]['status'], 'review_required')
        self.assertEqual((candidates[0]['start'], candidates[0]['end']), (0.0, 10.25))

    def test_no_silence_or_midclip_transition_does_not_infer_ad(self):
        from ad_detector import candidate_intervals
        self.assertEqual(candidate_intervals(120, [(10, 10.5)], []), [])
        self.assertEqual(candidate_intervals(120, [(60, 60.5)], [(60,61)]), [])

    def test_detector_report_never_deletes_footage(self):
        from unittest.mock import MagicMock
        from ad_detector import detect_ad_candidates
        stderr = ('black_start:10 black_end:10.5 black_duration:0.5\n'
                  '[silencedetect] silence_start: 10\n'
                  '[silencedetect] silence_end: 11 | silence_duration: 1')
        process=MagicMock(returncode=0,stderr=stderr)
        with tempfile.TemporaryDirectory() as directory,patch('video.probe_footage',return_value={'duration':120}),patch('ad_detector.subprocess.run',return_value=process):
            result=detect_ad_candidates('video.mp4', str(Path(directory)/'review.json'))
            self.assertFalse(result['automatic_cut'])
            self.assertFalse(result['source_watermark_modified'])
            self.assertTrue(result['candidates'])


class MultiPublisherCoverageTests(unittest.TestCase):
    def test_multiple_independent_sinhala_publishers_and_sections(self):
        sources = pipeline.SOURCES
        self.assertGreaterEqual(len(sources), 20)
        hosts = {__import__('urllib.parse', fromlist=['urlparse']).urlparse(u).hostname for _, u in sources}
        self.assertTrue(any('adaderana' in (h or '') for h in hosts))
        self.assertTrue(any('siyathanews' in (h or '') for h in hosts))
        self.assertTrue(any('lankadeepa' in (h or '') for h in hosts))
        self.assertTrue(any('nethnews' in (h or '') for h in hosts))
        self.assertEqual(len({u for _,u in sources}),len(sources))

    def test_batch_accepts_more_than_ten_valid_stories(self):
        now = time.time()
        stories = [
            {'id':str(i), 'published':now, 'title_si':f'මාතර සිද්ධිය {i}',
             'summary_si':'මාතර සිද්ධිය සම්බන්ධයෙන් පොලිසිය වැඩිදුර විමර්ශන සිදුකරමින් සිටින බව වාර්තා වෙයි.'}
            for i in range(15)
        ]
        with patch.object(pipeline, 'save'), patch.dict(os.environ, {'MAX_NEWS_PER_RUN':'30'}):
            result, selected = pipeline.deliver({}, stories, now, preview=True)
        self.assertEqual(len(selected),15)
        self.assertEqual(result['facebook']['sent'],0)



class NewsCardTextBoundsTests(unittest.TestCase):
    def test_long_sinhala_headline_stays_inside_card(self):
        from PIL import Image, ImageDraw
        from image import fit_headline, mixed_width
        draw = ImageDraw.Draw(Image.new('RGB', (1080, 1080)))
        title = 'ශ්‍රී ලංකාවේ දිස්ත්‍රික්ක ගණනාවකට බලපාන අයහපත් කාලගුණික තත්ත්වය පිළිබඳ නවතම නිවේදනය සහ අදාළ ප්‍රදේශවලට දැනුම්දීමක්'
        size, lines, step = fit_headline(draw, title)
        self.assertEqual(' '.join(lines), title)
        self.assertTrue(all(mixed_width(draw, line, size) <= 950 for line in lines))
        self.assertLessEqual(len(lines) * step, 550)

    def test_oversized_unbroken_word_is_rejected_not_clipped(self):
        from PIL import Image, ImageDraw
        from image import fit_headline
        draw = ImageDraw.Draw(Image.new('RGB', (1080, 1080)))
        with self.assertRaises(ValueError):
            fit_headline(draw, 'EXTRALONGUNBROKEN' * 100)


    def test_published_news_card_has_no_details_below_banner(self):
        from PIL import Image
        from image import news_card
        story = {'id': 'caption-above-test',
                 'title_si': 'අම්බලන්ගොඩ ප්‍රදේශයේ මත්ද්‍රව්‍ය වැටලීමක්'}
        with tempfile.TemporaryDirectory() as root:
            previous = os.getcwd()
            try:
                os.chdir(root)
                Image.new('RGB', (1000, 800), (40, 120, 160)).save('event.png')
                path = news_card(story, image_path='event.png')
                with Image.open(path) as img:
                    # Footer stays crimson, without a yellow CTA banner.
                    footer = img.getpixel((540, 1250))
                    self.assertGreater(footer[0], 150)
                    self.assertLess(footer[1], 50)
            finally:
                os.chdir(previous)

    def test_actual_branded_card_is_saved_at_correct_size(self):
        from PIL import Image
        from image import news_card
        story = {'id': 'bounds-test', 'title_si': 'අම්බලන්ගොඩ ප්‍රදේශයේ වැටලීමකින් විශේෂ හෙළිදරව්වක් සිදු වී තිබෙන බව පොලිසිය පවසයි'}
        with tempfile.TemporaryDirectory() as root:
            previous = os.getcwd()
            try:
                os.chdir(root)
                Image.new('RGB', (1000, 800), (40, 120, 160)).save('event.png')
                path = news_card(story, image_path='event.png')
                with Image.open(path) as rendered:
                    self.assertEqual(rendered.size, (1080, 1350))
            finally:
                os.chdir(previous)


class SinhalaGlyphRegressionTests(unittest.TestCase):
    def test_unicode_range_splits_true_sinhala_from_english(self):
        from image import script_runs, _sinhala_char
        self.assertEqual(script_runs('SL NEWS ගෑස් 24/7'), ['SL NEWS ', 'ගෑස්', ' 24/7'])
        self.assertTrue(_sinhala_char('ග'))
        self.assertFalse(_sinhala_char('S'))
        self.assertTrue(_sinhala_char('\u200D'))

    def test_renderer_uses_noto_for_sinhala_and_latin_for_english(self):
        from PIL import Image, ImageDraw
        from image import draw_mixed, mixed_width
        from unittest.mock import patch
        canvas = Image.new('RGB', (900, 180), 'black')
        draw = ImageDraw.Draw(canvas)
        with patch('image.get_font', wraps=__import__('image').get_font) as sino, \
             patch('image.latin_font', wraps=__import__('image').latin_font) as latin:
            draw_mixed(draw, (10, 100), 'SL NEWS ගෑස් 24/7', 42)
            self.assertTrue(sino.called)
            self.assertTrue(latin.called)
        self.assertGreater(mixed_width(draw, 'ගෑස්', 42), 10)
        self.assertIsNotNone(canvas.getbbox())

    def test_correct_sinhala_font_is_not_latin_missing_glyph(self):
        from PIL import ImageFont
        from image import get_font, latin_font
        sinhala = get_font(45)
        latin = latin_font(45)
        self.assertNotEqual(sinhala.path, latin.path)
        self.assertIsNotNone(sinhala.getmask('සිංහල').getbbox())

class PhotoFirstPosterTests(unittest.TestCase):

    def test_no_photo_rejected_before_infographic_or_file_creation(self):
        from image import news_card
        story = {
            'id':'teachers-visual', 'title_si':'නොවැම්බර් 30 ගුරු විදුහල්පති වර්ජනයක් සැලසුම්',
            'summary_si': 'ගුරු හා විදුහල්පති සංගම් නොවැම්බර් 30 වැනිදා වැඩ වර්ජනයක් කිරීමට සැලසුම් කර තිබේ.',
            'published':1794921000
        }
        with patch('story_visual.draw_story_hero') as fallback:
            with self.assertRaisesRegex(ValueError, 'real photo'):
                news_card(story)
        fallback.assert_not_called()

    def test_crimson_headline_panel_preserves_original_warm_blue_frame(self):
        from PIL import Image
        from image import news_card
        story={'id':'blue-fallback','title_si':'මාතර ප්‍රදේශයේ නව පුවතක්','published':1794921000}
        with tempfile.TemporaryDirectory() as root:
            previous=os.getcwd()
            try:
                os.chdir(root)
                Image.new('RGB', (1000, 800), (42, 91, 142)).save('photo.png')
                with Image.open(news_card(story, image_path='photo.png')) as img:
                    top=img.getpixel((10,150))
                    bottom=img.getpixel((10,1200))
                    centre=img.getpixel((500,870))
                    self.assertGreater(top[0], top[2])  # warm original border
                    self.assertGreater(bottom[2], bottom[0])  # blue border
                    self.assertGreater(centre[0], 150)  # logo-matched crimson
                    self.assertLess(centre[1], 50)
                    self.assertEqual(img.getpixel((500,350)), (42,91,142))
                    self.assertEqual(img.size,(1080,1350))
            finally:
                os.chdir(previous)

    def test_photo_overrides_blue_fallback_without_changing_frame(self):
        from PIL import Image
        from image import news_card
        story={'id':'with-photo','title_si':'මාතර ප්‍රදේශයේ නව පුවතක්','published':1794921000}
        with tempfile.TemporaryDirectory() as root:
            previous=os.getcwd()
            try:
                os.chdir(root)
                Image.new('RGB',(1000,800),(218,43,37)).save('event.png')
                with Image.open(news_card(story,image_path='event.png')) as img:
                    self.assertEqual(img.getpixel((500,350)),(218,43,37))
                    self.assertGreater(img.getpixel((10,1200))[2],img.getpixel((10,1200))[0])
            finally:
                os.chdir(previous)

    def test_verified_photo_is_rendered_with_poster_layout(self):
        from PIL import Image
        from image import news_card
        story={'id':'photo-test','title_si':'ගම්පහ ප්‍රදේශයේ විශේෂ වැඩසටහනක් පැවැත්වේ',
               'published':1794921000}
        with tempfile.TemporaryDirectory() as root:
            previous=os.getcwd()
            try:
                os.chdir(root)
                Image.new('RGB',(900,700),(12,210,32)).save('photo.jpg')
                path=news_card(story,image_path='photo.jpg')
                with Image.open(path) as img:
                    self.assertEqual(img.size,(1080,1350))
                    self.assertTrue(all(abs(a-b) <= 3 for a,b in zip(img.getpixel((500,400)), (12,210,32))))
                    footer = img.getpixel((500,1250))
                    self.assertGreater(footer[0], 150)
                    self.assertLess(footer[1], 50)
            finally:
                os.chdir(previous)

    def test_unverified_photo_is_not_passed_to_poster(self):
        import media
        article={'id':'unverified','title_si':'මාතර පුවතක්'}
        with patch('media.choose_photo',return_value=None),patch('image.news_card') as draw:
            self.assertIsNone(media.post_image(article))
            draw.assert_not_called()


class NewsCheckpointMergeTests(unittest.TestCase):
    def test_merge_preserves_remote_receipts_and_adds_local(self):
        from scripts.merge_news_checkpoint import merge_state
        remote={'last_scan_at':100, 'stories':{'same':{'article':{'id':'same'},'receipts':{'telegram':{'id':'90'}},'uncertain':{'facebook':True}}}}
        local={'last_scan_at':110, 'stories':{'same':{'article':{'id':'same'},'receipts':{'facebook':{'id':'post-1'}},'uncertain':{}},'new':{'article':{'id':'new'},'receipts':{}}}}
        result=merge_state(remote,local)
        self.assertEqual(result['last_scan_at'],110)
        self.assertEqual(result['stories']['same']['receipts']['telegram']['id'],'90')
        self.assertEqual(result['stories']['same']['receipts']['facebook']['id'],'post-1')
        self.assertNotIn('facebook',result['stories']['same']['uncertain'])
        self.assertIn('new',result['stories'])


class PhotoHoldMergeTests(unittest.TestCase):
    def test_photo_hold_survives_checkpoint_merge_and_clears_after_delivery(self):
        from scripts.merge_news_checkpoint import merge_state
        old = {'stories': {'s': {'article': {'id': 's'}, 'receipts': {}, 'uncertain': {}}}}
        hold = {'status': 'awaiting_exact_event_photo', 'at': 111}
        local = {'stories': {'s': {'article': {'id': 's'}, 'receipts': {},
                                    'uncertain': {}, 'photo_review': hold}}}
        merged = merge_state(old, local)
        self.assertEqual(merged['stories']['s']['photo_review'], hold)
        delivered = {'stories': {'s': {'article': {'id': 's'}, 'receipts':
                                      {'telegram': {'id': '1'}, 'facebook': {'id': '2'}},
                                      'uncertain': {}}}}
        confirmed = merge_state(merged, delivered)
        self.assertNotIn('photo_review', confirmed['stories']['s'])


class IllustrativePhotoSafetyTests(unittest.TestCase):
    def test_cc0_photo_is_labelled_and_not_claimed_as_event(self):
        from PIL import Image
        from media import post_image
        article={'id':'expressway-test','title_si':'රුවන්පුර අධිවේගී මාර්ගය සඳහා කැබිනට් අනුමැතිය',
                 'published':1794921000,'illustrative_photo':'sri_lanka_expressway_cc0'}
        def mock_download(url,path):
            Image.new('RGB',(900,700),(42,91,142)).save(path)
            return True
        with tempfile.TemporaryDirectory() as root:
            previous=os.getcwd()
            try:
                os.chdir(root)
                with patch('media.choose_photo',return_value=None),patch('image.download_image',side_effect=mock_download):
                    path=post_image(article)
                with Image.open(path) as img:
                    self.assertEqual(img.size,(1080,1350))
                    self.assertTrue(all(abs(a-b) <= 3 for a,b in zip(img.getpixel((500,350)),(42,91,142))))
            finally:
                os.chdir(previous)
        self.assertIn('සංකේතාත්මක ඡායාරූපයක්',pipeline.caption(article))
        self.assertIn('CC0',pipeline.caption(article))

    def test_unapproved_illustration_cannot_download(self):
        from media import post_image
        article={'id':'bad-image','title_si':'මාතර පුවතක්',
                 'illustrative_photo':'https://untrusted.invalid/a.jpg'}
        with patch('media.choose_photo',return_value=None),patch('image.download_image') as download:
            self.assertIsNone(post_image(article))
            download.assert_not_called()


class VideoSystemRecoveryTests(unittest.TestCase):

    def test_skips_unnarratable_story_and_uses_next_delivered_story(self):
        now=time.time()
        bad={'id':'bad','title_si':'මාතර පුවතක්','summary_si':'', 'published':now}
        good={'id':'good','title_si':'මාතර ප්‍රදේශයේ විශේෂ සිද්ධියක්',
              'summary_si':'මාතර ප්‍රදේශයේ විශේෂ සිද්ධියක් සම්බන්ධයෙන් පොලිසිය විමර්ශන ආරම්භ කර තිබේ.',
              'published':now}
        state={'stories':{'bad':{'receipts':{'telegram':{},'facebook':{}}},
                         'good':{'receipts':{'telegram':{},'facebook':{}}}}}
        with patch('animated_bulletin.render_bulletin',return_value='demo.mp4'), \
             patch.object(pipeline,'save'), \
             patch('telegram.upload_news',return_value=True), \
             patch('facebook.upload_news',return_value=True):
            report=pipeline.maybe_animated_bulletin(state,[bad,good],now,False)
        self.assertEqual(report['article_id'],'good')
        self.assertEqual(report['destinations']['telegram'],'accepted')

    def test_official_video_fallback_is_not_an_unreachable_return(self):
        article={'id':'video-story','title_si':'මාතර ප්‍රදේශයේ විශේෂ වීඩියෝ පුවත',
                 'published':time.time(),'summary_si':'මාතර ප්‍රදේශයේ අද පැවැති විශේෂ වැඩසටහනක් පිළිබඳ නිල වාර්තාවක් නිකුත් කර තිබේ.',
                 'link':'https://www.lankadeepa.lk/latest_news/video/1-123'}
        with patch('editorial.official_video_for',return_value='https://www.youtube.com/watch?v=X5LpOsYyDiU'):
            result=pipeline.share_official_video({},[article],time.time(),True)
        self.assertEqual(result['format'],'official_video_link')

    def test_official_video_link_sends_real_link_not_photo(self):
        from unittest.mock import MagicMock
        article={'id':'a','title_si':'මාතර පුවත්',
                 'summary_si':'මාතර ප්‍රදේශයේ අද නව පුවතක් පිළිබඳ විස්තර ප්‍රකාශ කර තිබේ.',
                 'published':time.time()}
        response=MagicMock(ok=True,status_code=200)
        response.json.return_value={'ok':True,'result':{'message_id':101}}
        with patch.dict(os.environ,{'TG_TOKEN':'dummy','TG_CHAT_ID':'dummy'}),patch('requests.post',return_value=response) as send:
            result=pipeline.send_official_video_link('telegram',article,'https://youtu.be/X5LpOsYyDiU')
        self.assertEqual(result['format'],'official_video_link')
        self.assertIn('youtube.com/watch',send.call_args.kwargs['json']['text'])
        self.assertNotIn('files',send.call_args.kwargs)

    def test_bulletin_throttled_and_only_after_real_news_receipts(self):
        article={'id':'a','title_si':'මාතර ප්‍රදේශයේ විශේෂ පුවතක්',
                 'summary_si':'මාතර ප්‍රදේශයේ අද සිදු වූ සිද්ධිය සම්බන්ධයෙන් නිලධාරීන් වැඩිදුර විමර්ශන ආරම්භ කර තිබේ.',
                 'published':time.time()}
        now=time.time()
        self.assertEqual(pipeline.maybe_animated_bulletin({'last_bulletin_at':now-10},[article],now,False),
                         'waiting_for_15_minute_bulletin_interval')
        with patch('animated_bulletin.render_bulletin') as render:
            self.assertEqual(pipeline.maybe_animated_bulletin({},[article],now,False),
                             'no_renderable_news_bulletin_candidate')
            render.assert_not_called()

    def test_original_bulletin_text_requires_factual_matching_summary(self):
        from animated_bulletin import narration_for
        article={'title_si':'මාතර ප්‍රදේශයේ විශේෂ සිද්ධියක්',
                 'summary_si':'මාතර ප්‍රදේශයේ විශේෂ සිද්ධියක් සම්බන්ධයෙන් පොලිසිය විමර්ශන ආරම්භ කර තිබේ.'}
        self.assertIn('මාතර',narration_for(article))
        with self.assertRaises(ValueError):
            narration_for(dict(article,summary_si=''))


class OwnVoiceNoPublisherLinksTests(unittest.TestCase):
    def test_external_publisher_video_links_disabled_by_default(self):
        story={'id':'test','title_si':'මාතර පුවතක්','published':time.time(),
               'summary_si':'මාතර ප්‍රදේශයේ පුවතක් සම්බන්ධයෙන් තවත් කරුණු අනාවරණය වී තිබේ.'}
        with patch.dict(os.environ, {'SHARE_OFFICIAL_VIDEO_LINKS':'false'}), \
             patch.object(pipeline, 'share_official_video') as links, \
             patch.object(pipeline, 'maybe_animated_bulletin',return_value='video_created') as original:
            result=pipeline.fallback_video({},[story],time.time(),False)
        self.assertEqual(result,'video_created')
        links.assert_not_called()
        original.assert_called_once()

    def test_narration_prefers_reviewed_full_sinhala_brief(self):
        from animated_bulletin import narration_for
        title='මාතර වරායේ ව්‍යාපෘතිය සඳහා නව නිවේදනයක්'
        story={'id':'unique','title_si':title,'link':'https://example.com/story',
               'summary_si':'මාතර වරායේ ව්‍යාපෘතිය සම්බන්ධයෙන් විශේෂ නිවේදනයක් නිකුත් කර තිබේ.'}
        reviewed='මාතර වරායේ ව්‍යාපෘතිය සම්බන්ධයෙන් අදාළ නිලධාරීන් අද සාකච්ඡාවක් පවත්වා තිබේ. ව්‍යාපෘතියේ ඉදිරි වැඩසටහන පිළිබඳ කරුණු ද එහිදී අවධානයට ලක්වී තිබේ.'
        with patch('editorial.brief_for', return_value={'body_si':reviewed}):
            script=narration_for(story)
        self.assertIn('නිලධාරීන් අද සාකච්ඡාවක්',script)
        self.assertIn('ඉදිරි වැඩසටහන',script)

    def test_licensed_footage_excludes_source_audio(self):
        import inspect
        from video import create_footage_video
        source=inspect.getsource(create_footage_video)
        self.assertIn("'2:a:0'",source)
        self.assertNotIn("'-map', '0:a'",source)
        self.assertIn("Sinhala narration is required",source)


class ProductionCheckpointSafetyTests(unittest.TestCase):
    def test_stale_video_result_never_overwrites_accepted_upload(self):
        from scripts.merge_news_checkpoint import merge_state
        remote={'bulletins':{'item':{'at':100,'status':'delivered','destinations':{
            'telegram':'accepted','facebook':'accepted'}}}}
        local={'bulletins':{'item':{'at':90,'status':'attempted','destinations':{
            'telegram':'unconfirmed_or_failed','facebook':'unconfirmed'}}}}
        merged=merge_state(remote,local)
        result=merged['bulletins']['item']
        self.assertEqual(result['destinations'],{'telegram':'accepted','facebook':'accepted'})

    def test_video_delivery_status_reports_partial_failure(self):
        now=time.time()
        article={'id':'video-partial','published':now,'link':'https://example.com/a',
                 'title_si':'මාතර ප්‍රදේශයේ නව සිදුවීමක්',
                 'summary_si':'මාතර ප්‍රදේශයේ සිදුවීමක් පිළිබඳ පොලිසිය වැඩිදුර විමර්ශන සිදුකරමින් සිටින බව වාර්තා වේ.'}
        state={'stories':{article['id']:{'article':article,'receipts':{
            'telegram':{'id':'5'},'facebook':{'id':'9'}}}}}
        with patch('animated_bulletin.render_bulletin',return_value='demo.mp4'), \
             patch('telegram.upload_news',return_value=True), \
             patch('facebook.upload_news',return_value=False), \
             patch.object(pipeline,'save'):
            result=pipeline.maybe_animated_bulletin(state,[article],now,False)
        self.assertEqual(result['status'],'delivery_needs_review')
        self.assertEqual(result['destinations']['telegram'],'accepted')
        self.assertNotEqual(result['destinations']['facebook'],'accepted')


class QueuedRunDuplicateVideoTests(unittest.TestCase):
    def test_remote_state_prevents_reuploading_recent_bulletin(self):
        from unittest.mock import patch
        now = time.time()
        story = {'id':'already-posted-video','title_si':'මාතර නව සිදුවීමක්',
                 'summary_si':'මාතර සිදුවීම පිළිබඳ වැඩිදුර විමර්ශන සිදුකර තිබේ.',
                 'published':now,'link':'https://example.com/story'}
        # Simulates the state reloaded by the queued run after a prior run
        # saved confirmed Facebook and Telegram bulletin receipts.
        latest = {'last_bulletin_at':now-100, 'bulletins':{
            story['id']:{'at':now-100,'status':'delivered','destinations':{
                'telegram':'accepted','facebook':'accepted'}}}}
        with patch('animated_bulletin.render_bulletin') as render, \
             patch('telegram.upload_news') as tg, \
             patch('facebook.upload_news') as fb:
            outcome = pipeline.maybe_animated_bulletin(latest,[story],now,False)
        self.assertEqual(outcome,'waiting_for_15_minute_bulletin_interval')
        render.assert_not_called()
        tg.assert_not_called()
        fb.assert_not_called()

    def test_workflow_fetches_latest_receipts_after_tests_before_publish(self):
        import pathlib
        workflow=pathlib.Path('.github/workflows/news.yml').read_text()
        refresh=workflow.index('name: Refresh remote delivery state immediately before publishing')
        run=workflow.index('name: Run news pipeline')
        self.assertLess(refresh,run)
        self.assertIn('git show origin/main:data/sri_lanka_delivery.json > data/sri_lanka_delivery.json',
                      workflow[refresh:run])


class MediaFailureRecoveryTests(unittest.TestCase):
    def test_photo_discovery_failure_does_not_publish_unverified_image(self):
        article = {'id':'news-media-error', 'title_si':'මාතර ප්‍රදේශයේ වැදගත් පුවතක්',
                   'published':time.time(),'link':'https://example.com/newstory',
                   'summary_si':'මාතර ප්‍රදේශයේ වැදගත් පුවතක් පිළිබඳ නිල වාර්තාවක් නිකුත් කර තිබේ.'}
        with patch('real_photo.select_real_photo', side_effect=ConnectionError('media unavailable')), \
             patch('image.news_card', return_value=None) as render, \
             patch('requests.post') as sender:
            result = pipeline.send_text('telegram', article)
        self.assertEqual(result['error'], 'news_card_failed')
        render.assert_called_once_with(article, graphic_fallback=True)
        sender.assert_not_called()


class FootageCandidateDiscoveryTests(unittest.TestCase):
    def test_embedded_publisher_video_is_not_authorized_for_reupload(self):
        from footage_discovery import discover_candidates
        import json
        article={'id':'story-1','title_si':'මාතර විශේෂ පුවත (VIDEO)','link':'https://example.com/story'}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'candidates.json'
            result=discover_candidates([article], finder=lambda a:'https://www.youtube.com/watch?v=X5LpOsYyDiU',output_path=str(path))
            entries=json.loads(path.read_text())
        self.assertEqual(result['candidates'],1)
        self.assertEqual(result['rights_approved'],0)
        self.assertFalse(entries[0]['may_download_or_publish'])
        self.assertEqual(entries[0]['status'],'rights_verification_required')

    def test_source_discovery_failure_does_not_block_news(self):
        from footage_discovery import discover_candidates
        import json
        article={'id':'story-2','title_si':'විශේෂ වීඩියෝ පුවත','link':'https://example.com/story2'}
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'candidates.json'
            result=discover_candidates([article],finder=lambda a:(_ for _ in ()).throw(TimeoutError()),output_path=str(path))
            entries=json.loads(path.read_text())
        self.assertEqual(result['examined'],1)
        self.assertEqual(entries[0]['status'],'discovery_unavailable')


class RealFootageReliabilityTests(unittest.TestCase):
    def test_video_lookup_timeout_uses_safe_fallback(self):
        article={'id':'timeout-video','link':'https://example.com/s','title_si':'විශේෂ පුවත',
                 'summary_si':'ප්‍රදේශයේ විශේෂ පුවතක් සම්බන්ධයෙන් පරීක්ෂණ පවතී.',
                 'published':time.time()}
        with patch('editorial.brief_for',return_value={'body_si':'Verified article'}), \
             patch('media.choose_video',side_effect=TimeoutError('provider')), \
             patch.object(pipeline,'fallback_video',return_value='original_bulletin') as fallback:
            outcome=pipeline.maybe_video({},[article],time.time(),False)
        self.assertEqual(outcome,'original_bulletin')
        fallback.assert_called_once()

    def test_licensed_video_voice_failure_never_blocks_original_bulletin(self):
        article={'id':'voice-video','link':'https://example.com/s','title_si':'විශේෂ පුවත',
                 'summary_si':'ප්‍රදේශයේ විශේෂ පුවතක් සම්බන්ධයෙන් පරීක්ෂණ පවතී.',
                 'published':time.time()}
        with patch('editorial.brief_for',return_value={'body_si':'Verified article'}), \
             patch('media.choose_video',return_value='reviewed.mp4'), \
             patch('voice.create_voice',return_value=False), \
             patch.object(pipeline,'fallback_video',return_value='original_bulletin'):
            outcome=pipeline.maybe_video({},[article],time.time(),False)
        self.assertEqual(outcome,'original_bulletin')


class HistoricalPublisherLinkBulletinTests(unittest.TestCase):
    def test_old_publisher_link_does_not_block_original_bulletin(self):
        article={'id':'linked-story','published':time.time(),
                 'title_si':'මාතර ප්‍රදේශයේ නව පුවතක්',
                 'summary_si':'මාතර ප්‍රදේශයේ නව පුවතක් සම්බන්ධයෙන් විශේෂ සාකච්ඡාවක් පැවැත්වෙන බව නිලධාරීන් දැනුම් දී තිබේ.',
                 'link':'https://example.com/linked'}
        now=time.time()
        state={'official_video_links':{article['id']:{
            'url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
            'destinations':{'telegram':{'id':'1'},'facebook':{'id':'2'}}}},
            'stories':{article['id']:{'receipts':{
                'telegram':{'id':'3'},'facebook':{'id':'4'}}}}}
        with patch('animated_bulletin.narration_for',return_value='වෙනම සිංහල පුවතකි.'), \
             patch('animated_bulletin.render_bulletin',return_value='original.mp4'), \
             patch('telegram.upload_news',return_value=True), \
             patch('facebook.upload_news',return_value=True), \
             patch.object(pipeline,'save'):
            result=pipeline.maybe_animated_bulletin(state,[article],now,False)
        self.assertEqual(result['status'],'delivered')
        self.assertEqual(result['article_id'],article['id'])
        self.assertEqual(result['destinations']['telegram'],'accepted')
        self.assertEqual(result['destinations']['facebook'],'accepted')


class ThreeSceneBroadcastTests(unittest.TestCase):
    def test_three_distinct_broadcast_scenes_are_generated(self):
        from animated_bulletin import build_scene_images
        article={'id':'scene-story','title_si':'මාතර ප්‍රදේශයේ නවතම පුවතක්',
                 'link':'https://example.com/news','published':time.time()}
        script='මාතර ප්‍රදේශයේ නවතම පුවතක්. මාතර ප්‍රදේශයේ නිලධාරීන් සාකච්ඡාවක් පැවැත්වූහ. ඉන් අනතුරුව කරුණු ප්‍රකාශ කළහ.'
        with tempfile.TemporaryDirectory() as directory, \
             patch('media.choose_photo',return_value=None):
            paths=build_scene_images(article,script,directory)
            self.assertEqual(len(paths),3)
            from PIL import Image,ImageChops
            pics=[Image.open(p).copy() for p in paths]
            self.assertTrue(all(pic.size==(720,1280) for pic in pics))
            self.assertIsNotNone(ImageChops.difference(pics[0],pics[1]).getbbox())
            self.assertIsNotNone(ImageChops.difference(pics[1],pics[2]).getbbox())

    def test_verified_event_photo_is_used_when_available(self):
        from animated_bulletin import build_scene_images
        from PIL import Image
        article={'id':'scene-photo','title_si':'මාතර ප්‍රදේශයේ නවතම පුවතක්',
                 'link':'https://example.com/news','published':time.time()}
        with tempfile.TemporaryDirectory() as directory:
            image=Path(directory)/'verified.jpg'
            Image.new('RGB',(800,800),'red').save(image)
            with patch('real_photo.select_real_photo',
                       return_value=(str(image), 'verified_event_photo', None)):
                paths=build_scene_images(article,'මාතර නව පුවතක්. කරුණු වාර්තා වී තිබේ.',Path(directory)/'slides')
            self.assertEqual(len(paths),3)
            with Image.open(paths[0]) as photo:
                self.assertEqual(photo.getpixel((360,500)),(254,0,0))


class RssVideoEnclosureTests(unittest.TestCase):
    def test_extracts_rss_video_without_authorizing_download(self):
        import json
        from footage_discovery import discover_candidates
        now=time.time()
        from datetime import datetime,timezone
        date=datetime.fromtimestamp(now-60,timezone.utc).strftime('%a, %d %b %Y %H:%M:%S GMT')
        xml=f'''<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">
        <channel><item><title>මාතර ප්‍රදේශයේ විශේෂ පුවතක්</title>
        <link>https://example.com/news</link><pubDate>{date}</pubDate>
        <description>මාතර ප්‍රදේශයේ විශේෂ පුවතක් සම්බන්ධයෙන් නිලධාරීන් විමර්ශන ආරම්භ කර තිබේ.</description>
        <enclosure url="https://cdn.example.com/event-clip.mp4" type="video/mp4" />
        <media:content url="https://cdn.example.com/second.webm" type="video/webm"/>
        </item></channel></rss>'''
        stories,_=pipeline.parse_feed(xml.encode(),'Video feed',now)
        self.assertEqual(len(stories),1)
        self.assertEqual(stories[0]['rss_video_urls'],[
            'https://cdn.example.com/event-clip.mp4',
            'https://cdn.example.com/second.webm'])
        with tempfile.TemporaryDirectory() as directory:
            result=discover_candidates(stories,output_path=str(Path(directory)/'media.json'),
                                       finder=lambda _:None)
            candidates=json.loads(Path(directory,'media.json').read_text())
        self.assertEqual(result['rss_direct_candidates'],2)
        self.assertEqual(result['rights_approved'],0)
        self.assertTrue(all(x['may_download_or_publish'] is False for x in candidates))

    def test_does_not_treat_youtube_or_insecure_url_as_direct_media(self):
        from rss_video import rss_video_urls
        item={'enclosures':[
            {'href':'https://www.youtube.com/watch?v=X5LpOsYyDiU','type':'video/mp4'},
            {'href':'http://example.com/foo.mp4','type':'video/mp4'},
            {'href':'https://example.com/approved.mp4','type':'video/mp4'}]}
        self.assertEqual(rss_video_urls(item),['https://example.com/approved.mp4'])


class AuthorizedPublisherVideoTests(unittest.TestCase):
    def test_unapproved_youtube_video_cannot_download(self):
        from authorized_youtube import approved_youtube_asset, download_approved_youtube
        article={'id':'story','link':'https://siyathanews.lk/story'}
        video={'youtube_url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
               'verified_article_video_url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
               'article_url':article['link'],'verified_event':True,
               'real_footage_verified':True,'verification_notes':'exact story'}
        self.assertFalse(approved_youtube_asset(article,video))
        with patch('subprocess.run') as run:
            self.assertIsNone(download_approved_youtube(article,video))
        run.assert_not_called()

    def test_granted_youtube_video_is_allowed_for_dubbing(self):
        from authorized_youtube import approved_youtube_asset
        article={'id':'story','link':'https://siyathanews.lk/story'}
        video={'youtube_url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
               'verified_article_video_url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
               'article_url':article['link'],'verified_event':True,
               'real_footage_verified':True,'verification_notes':'verified exact footage',
               'rights_verified':True,'audio_replacement_permitted':True,
               'republishing_permitted':True,'attribution_required':False,
               'rights_evidence':'Documented grant from rights holder'}
        self.assertTrue(approved_youtube_asset(article,video))
        self.assertFalse(approved_youtube_asset(article,dict(video,republishing_permitted=False)))

    def test_invalid_player_is_not_treated_as_downloadable_footage(self):
        from authorized_youtube import approved_youtube_asset
        article={'id':'story','link':'https://siyathanews.lk/story'}
        self.assertFalse(approved_youtube_asset(article,{
           'youtube_url':'https://example.com/news.mp4',
           'article_url':article['link'],
           'verified_event':True,'rights_verified':True,
           'audio_replacement_permitted':True,'republishing_permitted':True}))


class LicensedAttributionVideoTests(unittest.TestCase):
    def test_open_license_with_full_attribution_is_eligible(self):
        from authorized_youtube import approved_youtube_asset
        article={'id':'commons-record','link':'https://example.com/news'}
        asset={
            'youtube_url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
            'verified_article_video_url':'https://www.youtube.com/watch?v=X5LpOsYyDiU',
            'article_url':article['link'],'verified_event':True,
            'real_footage_verified':True,'rights_verified':True,
            'audio_replacement_permitted':True,'republishing_permitted':True,
            'attribution_required':True,'verification_notes':'Matched exact event',
            'rights_evidence':'Verified CC license',
            'creator':'Example creator','license':'CC BY 4.0',
            'license_url':'https://creativecommons.org/licenses/by/4.0/',
            'source_page':'https://example.com/video'}
        self.assertTrue(approved_youtube_asset(article,asset))
        self.assertFalse(approved_youtube_asset(article,dict(asset,creator='')))

    def test_real_footage_credit_in_caption(self):
        article={'id':'test-credit','title_si':'මාතර පුවතක්','summary_si':'මාතර පුවතක් සම්බන්ධයෙන් තවත් විස්තරයක් වාර්තා වී තිබේ.',
                 'link':'https://example.com/story','published':time.time(),
                 'licensed_footage':True}
        with patch('media.video_credit',return_value='\\n\\nCC BY: Example Creator') as credits:
            caption=pipeline.caption(article)
        credits.assert_called_once_with(article)
        self.assertIn('CC BY: Example Creator',caption)

