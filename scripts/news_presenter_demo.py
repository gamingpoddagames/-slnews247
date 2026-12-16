"""Generate a local, explicitly labelled Sinhala presenter demo; no publishing."""
import argparse
import asyncio
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw
from news_presenter_preview import render

SCRIPT = "ආයුබෝවන්. ඔබ මේ නරඹන්නේ එස් එල් නිවුස් විසි හතරයි හත පුවත් ඉදිරිපත් කිරීමේ අත්හදා බැලීමකි. නවතම තොරතුරු සඳහා අප සමඟ රැඳී සිටින්න."

def make_voice(path, gender, engine):
    if engine == "existing":
        import os
        os.environ["SLNEWS_VOICE"] = "m1" if gender == "man" else "oshadi"
        from voice import create_voice
        if not create_voice(SCRIPT, str(path)):
            raise RuntimeError("Existing Sinhala voice unavailable")
    else:
        import edge_tts
        # Same synthetic Sinhala voices as Real-Cartoon-Cloud voice_pipeline.
        name = "si-LK-SameeraNeural" if gender == "man" else "si-LK-ThiliniNeural"
        asyncio.run(edge_tts.Communicate(SCRIPT, voice=name, rate="+2%").save(str(path)))
    if not path.is_file() or path.stat().st_size < 1000:
        raise RuntimeError("No valid narration generated")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--gender", choices=["man","woman"], default="man")
    p.add_argument("--engine", choices=["existing","cartoon"], default="existing")
    p.add_argument("--folder", default="output/presenter_review")
    a = p.parse_args()
    folder = Path(a.folder); folder.mkdir(parents=True, exist_ok=True)
    audio = folder / "voice.mp3"
    make_voice(audio, a.gender, a.engine)
    # Use the existing branded slide builder, with a demo (not a real news claim).
    from animated_bulletin import _slide
    article = {"title_si":"පුවත් ඉදිරිපත් කිරීමේ අත්හදා බැලීම", "summary_si":SCRIPT}
    slide = folder / "base.png"
    _slide(article, SCRIPT, 0, None, slide, photo_label="AI presenter demo")
    # Reserve the blue hero area for the anchor; headline and lower-third stay intact.
    with Image.open(slide) as original:
        canvas = original.convert("RGB")
    draw = ImageDraw.Draw(canvas)
    for y in range(210,735):
        t=(y-210)/525
        draw.line((35,y,685,y),fill=(int(7+8*t),int(27+24*t),int(53+25*t)))
    canvas.save(slide)
    base = folder / "base.mp4"
    subprocess.run(["ffmpeg","-y","-v","error","-loop","1","-framerate","30","-i",str(slide),"-i",str(audio),"-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest",str(base)],check=True,timeout=120)
    print(render(base,folder/"presenter-preview.mp4",a.gender,"general"))

if __name__ == "__main__":
    main()
