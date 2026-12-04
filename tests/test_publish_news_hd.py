import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from scripts import publish_news_hd as hd

class LongFormTests(unittest.TestCase):
    def test_ids_separate_by_format_and_date(self):
        self.assertNotEqual(hd.delivery_id('hd','2026-12-05'),hd.delivery_id('daily','2026-12-05'))
        self.assertNotEqual(hd.delivery_id('hd','2026-12-05'),hd.delivery_id('hd','2026-12-06'))
        self.assertEqual(len(hd.delivery_id('hd','2026-12-05')),24)
    def test_landscape_metadata_not_shorts(self):
        m=hd.build_metadata('News','News description')
        self.assertEqual(m['status']['privacyStatus'],'public')
        self.assertNotIn('#Shorts',m['snippet']['description'])
    def test_reserved_never_reuploads(self):
        with patch.object(hd,'read_marker',return_value=('sha',{'route':'reserved'})),patch.object(hd.requests,'post') as post:
            r=hd.publish_once({},'a'*24,Path('not-needed'),'News','Description','hd','2026-12-05')
            self.assertEqual(r['status'],'reserved_or_uncertain')
            post.assert_not_called()
    def test_source_credit_retained(self):
        d=hd.description_for([{'title':'News','source':'https://example.com/news','attribution':'CC BY credit'}])
        self.assertIn('CC BY credit',d)
        self.assertIn('https://example.com/news',d)
