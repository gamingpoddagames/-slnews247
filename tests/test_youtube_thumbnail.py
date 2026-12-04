import unittest
from unittest.mock import patch, Mock
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image
from youtube_thumbnail import compose, set_thumbnail, INVITE

class ThumbnailTests(unittest.TestCase):
    def test_sizes_and_jpeg(self):
        with TemporaryDirectory() as d:
            for short, size in ((False,(1280,720)),(True,(720,1280))):
                p=Path(d)/'thumb.jpg'
                compose(Image.new('RGB',(720,1280),'#336699'),'News update',p,short=short)
                with Image.open(p) as im:
                    self.assertEqual(im.size,size)
                    self.assertEqual(im.format,'JPEG')
                self.assertLess(p.stat().st_size,2*1024*1024)
    def test_api_uses_exact_video(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'thumb.jpg'
            p.write_bytes(b'test image')
            with patch('youtube_thumbnail.requests.post',return_value=Mock(ok=True)) as post:
                self.assertEqual(set_thumbnail({},'abcdefghijk',p),'set')
                self.assertEqual(post.call_args.kwargs['params']['videoId'],'abcdefghijk')
    def test_invite_is_not_fake_engagement(self):
        for word in ('Subscribe','Like','Comment','Share'):
            self.assertIn(word,INVITE)
