import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import voice

class OshadiVoiceTests(unittest.TestCase):
    def test_selected_model(self):
        self.assertEqual(voice.VOICE_NAME, 'tharindumihi/tts-si-female-vits-v2')
    def test_model_error_does_not_substitute_voice(self):
        for selected, loader, other in [('m1', '_load_m1', '_load_oshadi'), ('oshadi', '_load_oshadi', '_load_m1')]:
            with self.subTest(voice=selected), tempfile.TemporaryDirectory() as tmp, patch.dict('os.environ', {'SLNEWS_VOICE': selected}), patch('voice.' + loader, side_effect=RuntimeError('offline')) as selected_loader, patch('voice.' + other) as alternative:
                output = Path(tmp) / 'news.mp3'
                self.assertFalse(voice.create_voice('මෙය පුවතකි.', str(output)))
                self.assertFalse(output.exists())
                selected_loader.assert_called_once()
                alternative.assert_not_called()
