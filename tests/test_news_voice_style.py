import unittest
from voice import sentence_units, spoken_text
from animated_bulletin import narration_for

class NewsVoiceStyleTests(unittest.TestCase):
    def test_percentage_and_pauses(self):
        self.assertIn('සියයට පහ දශම පහ', spoken_text('5.5%'))
        self.assertEqual(len(sentence_units('අද මිල ඉහළ ගොස් තිබේ. ඒ පිළිබඳ විස්තර නිකුත් කර තිබේ.')), 2)
    def test_no_headline_repetition(self):
        article = {'title_si': 'මාතර වරායේ පුවතක්',
                   'summary_si': 'මාතර වරායේ පුවතක් සම්බන්ධයෙන් නිලධාරීන් අද විස්තර නිකුත් කර තිබේ.'}
        self.assertEqual(narration_for(article), article['summary_si'])
