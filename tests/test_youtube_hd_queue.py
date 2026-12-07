import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from scripts import publish_news_hd as hd

class HDQueueTests(unittest.TestCase):
    def test_candidates_fresh_and_confirmed(self):
        now = datetime.fromtimestamp(100000, timezone.utc)
        def entry(ident, stamp, receipt=True):
            return {'article': {'id':ident, 'title_si':'News', 'published':stamp,
                                'link':'https://example.org/news'},
                    'destinations': {'facebook': 'accepted' if receipt else False}}
        a,b,c,d = ('a'*24,'b'*24,'c'*24,'d'*24)
        state={'reels':{a:entry(a,99999), b:entry(b,99998),
                        c:entry(c,10000), d:entry(d,99997,False)}}
        with patch.dict(os.environ, {'SLNEWS_EXACT_EVENT_ONLY':'false'}):
            self.assertEqual([x[0] for x in hd.hd_candidates(state,now)],[a,b])

    def test_per_story_keys_and_bounded_queue(self):
        now=datetime.fromtimestamp(100000,timezone.utc)
        candidates=[(x*24, {'title_si':'News '+x}) for x in 'abcd']
        self.assertNotEqual(hd.delivery_id('hd_story', candidates[0][0]),
                            hd.delivery_id('hd_story', candidates[1][0]))
        self.assertNotEqual(hd.delivery_id('hd_story', candidates[0][0]), candidates[0][0])
        with patch.dict(os.environ, {'SLNEWS_YOUTUBE_HD_PER_RUN':'2'}), \
             patch.object(Path,'read_text',return_value='{}'), \
             patch.object(hd,'existing_legacy_title',return_value=None), \
             patch.object(hd,'hd_candidates',return_value=iter(candidates)), \
             patch.object(hd,'read_marker',side_effect=lambda key: ('sha', {'status':'completed'}) if key==hd.delivery_id('hd_story',candidates[0][0]) else None), \
             patch.object(hd,'hd_story_source',return_value=(Path('video.mp4'),'News','Description')), \
             patch.object(hd,'publish_once',return_value={'status':'completed'}) as upload:
            result=hd.publish_hd_queue({},now)
        self.assertEqual(upload.call_count,2)
        self.assertEqual(result['completed'],2)
        self.assertEqual(result['pending'],1)
        self.assertEqual(upload.call_args_list[0].args[1],hd.delivery_id('hd_story',candidates[1][0]))
