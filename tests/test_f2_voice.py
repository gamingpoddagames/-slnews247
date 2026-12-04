import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import voice

class OshadiVoiceTests(unittest.TestCase):
    def test_selected_model(self):
        self.assertEqual(voice.VOICE_NAME, 'tharindumihi/tts-si-female-vits-v2')
    def test_model_error_does_not_substitute_voice(self):
        with tempfile.TemporaryDirectory() as tmp, patch('voice._load_oshadi', side_effect=RuntimeError('offline')):
            output = Path(tmp) / 'news.mp3'
            self.assertFalse(voice.create_voice('මෙය පුවතකි.', str(output)))
            self.assertFalse(output.exists())
