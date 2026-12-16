import unittest
from xml.etree import ElementTree
from news_presenter_preview import speech_levels, presenter_svg

class PresenterTests(unittest.TestCase):
    def test_silent_audio_rejected(self):
        with self.assertRaises(ValueError):
            speech_levels([0]*16000)
    def test_speech_and_pause(self):
        levels=speech_levels([1000]*8000+[0]*8000,fps=10)
        self.assertEqual(len(levels),10)
        self.assertEqual(levels[0],1.)
        self.assertEqual(levels[-1],0.)
    def test_valid_svg_and_motion(self):
        for gender in ("man","woman"):
            for topic in ("general","sports","weather","breaking"):
                a=presenter_svg(0,0,gender,topic)
                b=presenter_svg(.7,1,gender,topic)
                ElementTree.fromstring(a)
                ElementTree.fromstring(b)
                self.assertNotEqual(a,b)
                self.assertIn("AI NEWS PRESENTER",a)
if __name__=="__main__":
    unittest.main()
