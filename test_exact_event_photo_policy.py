"""Regression coverage for strict event-media ownership across scans."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import real_photo


class ExactEventPhotoPolicyTests(unittest.TestCase):
    def test_no_stock_and_no_cross_run_reuse(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {'NEWS_REQUIRE_REAL_MEDIA': 'true'}):
            p = Path(tmp) / 'photo.jpg'
            p.write_bytes(b'same image')
            state = {}
            real_photo.bind_photo_history(state)
            try:
                first = ('first', 'https://example.test/1', 'first', '')
                second = ('second', 'https://example.test/2', 'second', '')
                self.assertFalse(real_photo._claim_photo((str(p), 'licensed_subject_stock', {}), first))
                self.assertTrue(real_photo._claim_photo((str(p), 'verified_event_photo', None), first))
                real_photo.bind_photo_history(state)
                self.assertFalse(real_photo._claim_photo((str(p), 'verified_event_photo', None), second))
                self.assertTrue(real_photo._claim_photo((str(p), 'verified_event_photo', None), first))
            finally:
                real_photo.bind_photo_history({})


if __name__ == '__main__':
    unittest.main()
