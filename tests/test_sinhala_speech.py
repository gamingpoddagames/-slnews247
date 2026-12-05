
import unittest
from sinhala_speech import normalize, integer_words

class SinhalaSpeechTests(unittest.TestCase):
    def test_currency(self):
        self.assertEqual(normalize('රු. 2,500.50'), 'රුපියල් දෙදහස් පන්සියය සහ ශත පනහ')
        self.assertEqual(normalize('LKR 1500'), 'රුපියල් එක් දහස් පන්සියය')
    def test_clock(self):
        self.assertEqual(normalize('06:00'), 'හයට')
        self.assertEqual(normalize('06:30'), 'හය පසු වී විනාඩි තිහට')
    def test_decimal_percent(self):
        self.assertEqual(normalize('5.25%'), 'සියයට පහ දශම දෙක පහ')
    def test_preserve_large_value(self):
        self.assertEqual(normalize('රුපියල් 1,500,000'), 'රුපියල් ලක්ෂ පහළොව')
    def test_date(self):
        self.assertIn('දෙසැම්බර් හතර වැනිදා',normalize('2026-12-04'))
    def test_existing_sinhala(self):
        self.assertEqual(normalize('අද පුවතක් නිකුත් කෙරුණා.'),'අද පුවතක් නිකුත් කෙරුණා.')

    def test_preserve_sinhala_conjuncts(self):
        script = 'ශ්‍රී ජයවර්ධනපුර මහ රෝහලේ විශේෂඥ වෛද්‍ය කුමාර වික්‍රමසිංහ මහතා. සෞඛ්‍ය හා ජනමාධ්‍ය අමාත්‍යාංශයේදී ප්‍රදානය කෙරුණා.'
        self.assertIn('\u200d', script)
        self.assertEqual(normalize(script), script)
        self.assertEqual(normalize(script.replace('\u200d','')), script)
    def test_preserve_explicit_nonjoiner(self):
        self.assertEqual(normalize('ක්\u200cර'), 'ක්\u200cර')
    def test_numbers_preserve_conjuncts(self):
        self.assertEqual(normalize('ශ්‍රී ලංකාවේ රු. 2,500'), 'ශ්‍රී ලංකාවේ රුපියල් දෙදහස් පන්සියය')

    def test_news_ordinals(self):
        for raw, expected in [('50 වන වරට','පනස් වන වරට'),('20 වන','විසි වන'),('30 වැනි','තිස් වන'),('1 වන','පළමු'),('2වන','දෙවන'),('51 වන','පනස් එක වන'),('50%','සියයට පනහ'),('රු. 50','රුපියල් පනහ')]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize(raw), expected)

    def test_mangalya_spelling(self):
        self.assertEqual(normalize('මහා මංගල්යය'), 'මහා මංගල්‍යය')
        self.assertEqual(normalize('මහා මංගල්‍යය'), 'මහා මංගල්‍යය')
