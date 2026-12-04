"""Offline tests for the four sequential clicks and unchanged narration."""
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from youtube_cta import panel,render,ASSET,buttons,animation_frame,scene_at,ORDER,canvas_size

def count_color(im,index):
    colors=(
        lambda r,g,b:r>100 and r>g*1.5 and r>b*1.5,
        lambda r,g,b:b>90 and b>r*1.4 and b>g*1.2,
        lambda r,g,b:g>75 and b>65 and g>r*1.4 and b>r*1.4 and g>b*.70,
        lambda r,g,b:r>65 and b>90 and r>g*1.4 and b>g*1.4,
    )
    return sum(1 for r,g,b,a in im.convert('RGBA').getdata() if a>140 and colors[index](r,g,b))

class YoutubeCTATests(unittest.TestCase):
    def test_panel_dimensions_and_brand(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'panel.png'
            panel(p)
            with Image.open(p) as im:
                self.assertEqual(im.size,(560,75))
                self.assertEqual(im.mode,'RGBA')
                self.assertLess(im.getchannel('A').getextrema()[0],255)
            self.assertTrue(ASSET.is_file())

    def test_sequential_buttons_and_clicks(self):
        self.assertEqual(ORDER,('subscribe','like','comment','share'))
        sprites=buttons()
        size=canvas_size(720,1280)
        for i in range(4):
            idx,p=scene_at((i+.52)/4)
            self.assertEqual(idx,i)
            held=animation_frame(sprites,size,i,.38)
            pressed=animation_frame(sprites,size,i,.54)
            self.assertGreater(count_color(held,i),150)
            self.assertNotEqual(held.tobytes(),pressed.tobytes())
            self.assertIsNone(animation_frame(sprites,size,i,0).getbbox())
            self.assertIsNone(animation_frame(sprites,size,i,1).getbbox())

    @unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg unavailable')
    def test_render_preserves_original_and_audio(self):
        for width,height in [(360,640),(640,360)]:
            with self.subTest(size=(width,height)), tempfile.TemporaryDirectory() as d:
                source,target=Path(d)/'original.mp4',Path(d)/'youtube.mp4'
                subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',
                    f'color=c=0x171717:s={width}x{height}:r=24:d=6','-f','lavfi','-i',
                    'sine=frequency=440:duration=6','-c:v','libx264','-pix_fmt','yuv420p',
                    '-c:a','aac','-shortest',str(source)],check=True,timeout=60)
                digest=hashlib.sha256(source.read_bytes()).hexdigest()
                render(source,target)
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)
                def frame(t):
                    raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',str(target),
                        '-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-'],timeout=30)
                    return Image.frombytes('RGB',(width,height),raw)
                self.assertLess(count_color(frame(.1),0),10)
                for i,t in enumerate((1.0,2.4,3.8,5.2)):
                    self.assertGreater(count_color(frame(t),i),50)
                self.assertLess(count_color(frame(5.2),0),count_color(frame(1.0),0))
                def audio(path):
                    return subprocess.check_output(['ffmpeg','-v','error','-i',str(path),
                        '-map','0:a:0','-c','copy','-f','adts','-'],timeout=30)
                self.assertEqual(audio(source),audio(target))
