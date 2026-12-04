"""Offline smoke test for the glossy animation and unchanged audio."""
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from youtube_cta import panel, render, ASSET

class YoutubeCTATests(unittest.TestCase):
    def test_panel_dimensions_and_brand(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'panel.png'
            panel(p)
            with Image.open(p) as im:
                self.assertEqual(im.size,(560,75))
                self.assertEqual(im.mode,'RGBA')
                self.assertLess(im.getchannel('A').getextrema()[0],255)
                for pos,color in [((45,37),'red'),((320,37),'teal'),((470,37),'purple')]:
                    r,g,b,a=im.getpixel(pos)
                    self.assertGreater(a,200)
                    if color=='red': self.assertGreater(r,max(g,b))
                    if color=='teal': self.assertGreater(g,r)
                    if color=='purple': self.assertGreater(b,g)
            self.assertTrue(ASSET.is_file())

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg unavailable')
    def test_render_preserves_original_and_audio(self):
        for width,height in [(360,640),(640,360)]:
            with self.subTest(size=(width,height)), tempfile.TemporaryDirectory() as d:
                source,target=Path(d)/'original.mp4',Path(d)/'youtube.mp4'
                subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',
                    f'color=c=blue:s={width}x{height}:r=24:d=6','-f','lavfi','-i',
                    'sine=frequency=440:duration=6','-c:v','libx264','-pix_fmt','yuv420p',
                    '-c:a','aac','-shortest',str(source)],check=True,timeout=60)
                digest=hashlib.sha256(source.read_bytes()).hexdigest()
                render(source,target)
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)
                def frame(t):
                    raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',str(target),
                        '-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'],timeout=30)
                    return Image.frombytes('RGB',(width,height),raw)
                def reds(im):
                    return sum(1 for r,g,b in im.getdata() if r>100 and r>g*1.5 and r>b*1.5)
                self.assertLess(reds(frame(.2)),10)
                self.assertGreater(reds(frame(4)),50)
                self.assertLess(reds(frame(5.95)),reds(frame(4)))
                def audio(path):
                    return subprocess.check_output(['ffmpeg','-v','error','-i',str(path),
                        '-map','0:a:0','-c','copy','-f','adts','-'],timeout=30)
                self.assertEqual(audio(source),audio(target))
