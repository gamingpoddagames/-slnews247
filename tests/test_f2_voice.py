import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import voice

class F2VoiceTests(unittest.TestCase):
    def test_selected_model(self):
        self.assertEqual(voice.VOICE_NAME, 'dialoglk/SinhalaVITS-TTS-F2')
    def test_model_error_does_not_substitute_voice(self):
        with tempfile.TemporaryDirectory() as tmp, patch('voice._load_f2', side_effect=RuntimeError('offline')):
            output = Path(tmp) / 'news.mp3'
            self.assertFalse(voice.create_voice('මෙය පුවතකි.', str(output)))
            self.assertFalse(output.exists())
