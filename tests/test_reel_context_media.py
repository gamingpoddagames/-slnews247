import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import real_photo
from subject_photos import rule_for
from animated_bulletin import build_scene_images

class ReelContextTests(unittest.TestCase):
    def test_context_is_video_only_and_no_reuse(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {
                'NEWS_REQUIRE_REAL_MEDIA':'true','REELS_ALLOW_LABELED_CONTEXT':'true',
                'NEWS_ALLOW_FACTUAL_GRAPHICS':'false'}):
            path=Path(d)/'real.jpg'
            Image.new('RGB',(900,600),'white').save(path)
            credit={'creator':'Example','source':'https://example.org/photo/1','license':'CC BY 4.0',
                    'license_url':'https://creativecommons.org/licenses/by/4.0/','label_si':'Archive photo'}
            candidate=(str(path),'licensed_subject_stock',credit)
            a={'id':'a','title_si':'තේ මිල','reel_context_media':True}
            b=dict(a,id='b')
            state={}
            real_photo.bind_photo_history(state)
            try:
                self.assertFalse(real_photo._claim_photo(candidate,real_photo._story_key(dict(a,reel_context_media=False))))
                self.assertFalse(real_photo._claim_photo(candidate,real_photo._story_key(dict(a,require_event_media=True))))
                self.assertTrue(real_photo._claim_photo(candidate,real_photo._story_key(a)))
                real_photo.bind_photo_history(state)
                self.assertFalse(real_photo._claim_photo(candidate,real_photo._story_key(b)))
                self.assertTrue(real_photo._claim_photo(candidate,real_photo._story_key(a)))
                with patch('real_photo.select_real_photo',return_value=candidate), patch('real_photo.reel_photo_set',return_value=[candidate]), patch('animated_bulletin._slide',return_value='scene.png') as slide:
                    self.assertEqual(len(build_scene_images(a,'script',d)),3)
                    self.assertEqual(slide.call_args.args[3],str(path))
                    self.assertIn('ඡායාරූපයක්',slide.call_args.kwargs['photo_label'])
            finally:
                real_photo.bind_photo_history({})
    def test_new_explicit_topics_and_sensitive_exclusions(self):
        for title in ('කැරම් ලෝක ශූරතාවලිය','උඩරට දුම්රිය බදුල්ලට','තේ අලෙවි මිල','ණයකර නිකුතුව','කොළඹ වරායේ නිරීක්ෂණ චාරිකාව'):
            self.assertIsNotNone(rule_for(title),title)
        self.assertIsNone(rule_for('ක්‍රිකට් ක්‍රීඩකයා රිමාන්ඩ්'))
        self.assertIsNone(rule_for('පාසල් නිවාඩු','අනතුරකින් තුවාල'))
