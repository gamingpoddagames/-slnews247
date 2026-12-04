import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from event_media_policy import required,eligible,write_receipt,verified_asset
from real_photo import _claim_photo

class ExactMediaTests(unittest.TestCase):
    def test_reject_graphic_stock_and_historic_video_without_receipt(self):
        with patch.dict(os.environ,{'SLNEWS_EXACT_EVENT_ONLY':'true'}), tempfile.TemporaryDirectory() as d:
            p=Path(d)/'story.mp4'
            p.write_bytes(b'original video')
            for name in ('original_news_reel','branded_graphic_reel','photo_news_reel:licensed_subject_stock','photo_news_reel:verified_named_subject_photo'):
                self.assertFalse(eligible({'format':name}))
                with self.assertRaises(ValueError):
                    write_receipt(p,'story',name,'')
            self.assertFalse(verified_asset(p,'story'))
            self.assertTrue(eligible({'format':'photo_news_reel:licensed_article_photo'}))
            write_receipt(p,'story','photo_news_reel:licensed_article_photo','credit')
            self.assertTrue(verified_asset(p,'story'))
            self.assertFalse(verified_asset(p,'different'))
            p.write_bytes(b'other video')
            self.assertFalse(verified_asset(p,'story'))
    def test_context_cannot_override_exact_mode(self):
        with patch.dict(os.environ,{'SLNEWS_EXACT_EVENT_ONLY':'true','NEWS_ALLOW_FACTUAL_GRAPHICS':'true','REELS_ALLOW_LABELED_CONTEXT':'true'}):
            self.assertFalse(_claim_photo(('fake.jpg','licensed_subject_stock',{}),('a','','','',True)))
