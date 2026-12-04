
import unittest
from sinhala_speech import normalize, integer_words

class SinhalaSpeechTests(unittest.TestCase):
    def test_currency(self):
        self.assertEqual(normalize('රු. 2,500.50'), 'රුපියල් දෙදහස් පන්සියයයි ශත පනහ')
        self.assertEqual(normalize('LKR 1500'), 'රුපියල් එක් දහස් පන්සියය')
    def test_decimal_percent(self):
        self.assertEqual(normalize('5.25%'), 'සියයට පහ දශම දෙක පහ')
    def test_preserve_large_value(self):
        self.assertEqual(normalize('රුපියල් 1,500,000'), 'රුපියල් ලක්ෂ පහළොව')
    def test_date(self):
        self.assertIn('දෙසැම්බර් හතර වැනිදා',normalize('2026-12-04'))
    def test_existing_sinhala(self):
        self.assertEqual(normalize('අද පුවතක් නිකුත් කෙරුණා.'),'අද පුවතක් නිකුත් කෙරුණා.')
