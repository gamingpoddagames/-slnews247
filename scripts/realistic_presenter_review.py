"""Credit-free portrait news review. No publishing or receipt changes."""
import json, time, subprocess, tempfile, math
from pathlib import Path
from array import array
from PIL import Image, ImageDraw, ImageOps
from news_presenter_preview import speech_levels
from animated_bulletin import _slide, narration_for
from voice import create_voice

def main():
    portrait=Path("assets/news_presenter.webp")
    if not portrait.exists():
        raise SystemExit("Upload approved portrait as assets/news_presenter.webp")
    state=json.loads(Path("data/sri_lanka_delivery.json").read_text())
    candidates=sorted((x.get("article",{}) for x in state.get("reels",{}).values()),key=lambda x:x.get("published",0),reverse=True)
    for article in candidates:
        if not article.get("link") or not 0<=time.time()-article.get("published",0)<=86400:
            continue
        try:
            script=narration_for(article)
            break
        except ValueError:
            continue
    else:
        raise SystemExit("No recent sourced news in delivery records")
    out=Path("output/realistic_presenter_review");out.mkdir(parents=True,exist_ok=True)
    audio=out/"voice.mp3"
    if not create_voice(script,str(audio)):
        raise RuntimeError("Sinhala narration failed")
    pcm=subprocess.check_output(["ffmpeg","-v","error","-i",str(audio),"-ac","1","-ar","16000","-f","s16le","pipe:1"])
    samples=array("h");samples.frombytes(pcm)
    fps=15;levels=speech_levels(samples,fps)
    # Build the existing branded layout once, without embedding the portrait twice.
    _slide(article,article["title_si"],0,None,out/"layout.png",photo_label="AI NEWS PRESENTER")
    base=Image.open(out/"layout.png").convert("RGB")
    draw=ImageDraw.Draw(base);draw.rectangle((35,210,685,735),fill="#07356d")
    photo=ImageOps.fit(Image.open(portrait).convert("RGB"),(650,485),centering=(.5,.42))
    from scripts.presenter_motion import PresenterMotion
    motion=PresenterMotion(photo)
    x,y=35,210
    draw.rectangle((35,695,685,735),fill="#102b50")
    draw.text((50,707),"AI NEWS PRESENTER",fill="white")
    dest=out/"news-preview.mp4"
    proc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","720x1280","-r",str(fps),"-i","pipe:0","-i",str(audio),"-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-c:a","aac","-shortest",str(dest)],stdin=subprocess.PIPE)
    try:
        for i,level in enumerate(levels):
            frame=base.copy()
            frame.paste(motion.frame(i/fps,level),(x,y))
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError("Video encoding failed")
    except BaseException:
        proc.kill();proc.wait();dest.unlink(missing_ok=True);raise
    (out/"source.json").write_text(json.dumps({"article":article,"narration":script,"animation":"landmark-driven face, blink, head and detected hand deformation; amplitude sync, not phoneme-level or generative motion"},ensure_ascii=False,indent=2))
    print(dest)

if __name__=="__main__":main()
