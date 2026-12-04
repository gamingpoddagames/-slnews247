
import unittest
from newsroom_speech import conversational, phrasing
from sinhala_speech import normalize

class NewsroomTests(unittest.TestCase):
    def test_appointment_rewrite(self):
        s = 'ශ්‍රී ජයවර්ධනපුර මහ රෝහලේ නව සභාපතිවරයා ලෙස පත් කරනු ලැබූ විශේෂඥ වෛද්‍ය කුමාර වික්‍රමසිංහ මහතා වෙත ඊට අදාළ පත්වීම් ලිපිය ප්‍රදානය කිරීම අද (04) පස්වරුවේ සෞඛ්‍ය හා ජනමාධ්‍ය අමාත්‍යාංශයේදී සිදු කෙරිණි.'
        result = conversational(s)
        self.assertEqual(len(phrasing(result)), 2)
        self.assertIn('කුමාර වික්‍රමසිංහ මහතා පත් කර තිබෙනවා.',result)
        self.assertIn('සෞඛ්‍ය හා ජනමාධ්‍ය අමාත්‍යාංශයේදී',result)
        self.assertIn('හතර වැනිදා', normalize(result))
    def test_lakh(self):
        self.assertEqual(normalize('රුපියල් 150,000'), 'රුපියල් එක් ලක්ෂ පනස් දහස')
    def test_percentage(self):
        self.assertEqual(normalize('සියයට 5.25%'), 'සියයට පහ දශම දෙක පහ')
