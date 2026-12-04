"""Offline smoke test for the actual YouTube overlay and preserved audio."""
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from youtube_cta import panel, render


class YoutubeCTATests(unittest.TestCase):
    def test_panel_dimensions_and_brand(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "panel.png"
            panel(p)
            with Image.open(p) as im:
                self.assertEqual(im.size, (560, 98))
                self.assertEqual(im.mode, "RGBA")
                self.assertEqual(im.getpixel((20, 30))[:3], (231, 25, 43))
                self.assertEqual(im.getpixel((0, 0))[3], 0)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "video tools unavailable")
    def test_render_preserves_original_and_audio(self):
        with tempfile.TemporaryDirectory() as d:
            source, target = Path(d)/"original.mp4", Path(d)/"youtube.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=blue:s=360x640:r=24:d=5",
                "-f","lavfi","-i","sine=frequency=440:duration=5","-c:v","libx264","-pix_fmt","yuv420p",
                "-c:a","aac","-shortest",str(source)],check=True,timeout=60)
            digest=hashlib.sha256(source.read_bytes()).hexdigest()
            render(source,target)
            self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),digest)
            def frame(path,t):
                raw=subprocess.check_output(["ffmpeg","-v","error","-ss",str(t),"-i",str(path),
                    "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","-"],timeout=30)
                return Image.frombytes("RGB",(360,640),raw)
            self.assertLess(frame(target,.2).getpixel((45,455))[0],50)
            self.assertGreater(frame(target,4).getpixel((45,455))[0],100)
            def audio(path):
                return subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-map","0:a:0","-c","copy",
                    "-f","adts","-"],timeout=30)
            self.assertEqual(audio(source), audio(target))
