"""Credit-free portrait news review. No publishing or receipt changes."""
import json, time, subprocess, tempfile, math
from pathlib import Path
from array import array
from PIL import Image, ImageDraw, ImageOps, ImageFont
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
    fps=24;levels=speech_levels(samples,fps)
    emphasis=0.0
    # Build the existing branded layout once, without embedding the portrait twice.
    _slide(article,article["title_si"],0,None,out/"layout.png",photo_label="AI NEWS PRESENTER")
    base=Image.open(out/"layout.png").convert("RGB")
    draw=ImageDraw.Draw(base);draw.rectangle((35,210,685,735),fill="#07356d")
    from scripts.presenter_motion import PresenterMotion
    # Preserve the approved portrait's face, suit, hands and studio without stretching.
    photo=ImageOps.contain(Image.open(portrait).convert("RGB"),(650,485),Image.Resampling.LANCZOS)
    motion=PresenterMotion(photo)
    x,y=55,210+(485-photo.height)//2
    # Wide studio monitor on the presenter's left, covering the old small logo.
    screen_x= x+int(photo.width*.68)
    screen=(screen_x,218,676,338)
    screen_font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",36)
    sub_font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",29)
    def studio_screen(frame):
        d=ImageDraw.Draw(frame)
        d.rounded_rectangle(screen,radius=8,fill="#09294e",outline="#68b5ed",width=3)
        cx=(screen[0]+screen[2])//2
        d.text((cx,249),"SL NEWS",font=screen_font,fill="white",anchor="mm")
        d.rounded_rectangle((cx-53,276,cx+53,318),radius=4,fill="#b71e30")
        d.text((cx,297),"24/7",font=sub_font,fill="white",anchor="mm")
    draw.rectangle((35,695,685,735),fill="#102b50")
    draw.text((50,707),"AI NEWS PRESENTER",fill="white")
    dest=out/"news-preview.mp4"
    proc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","720x1280","-r",str(fps),"-i","pipe:0","-i",str(audio),"-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-c:a","aac","-shortest",str(dest)],stdin=subprocess.PIPE)
    from scripts.live_render_monitor import LiveMonitor
    monitor=LiveMonitor()
    try:
        for i,level in enumerate(levels):
            frame=base.copy()
            t=i/fps
            target=max(levels[max(0,i-3):min(len(levels),i+4)])
            emphasis=.85*emphasis+.15*target
            frame.paste(motion.frame(t,level),(x,y))
            studio_screen(frame)
            proc.stdin.write(frame.tobytes())
            monitor.update(frame,i,len(levels),fps)
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError("Video encoding failed")
        monitor.update(frame,len(levels)-1,len(levels),fps,final=True)
    except BaseException:
        proc.kill();proc.wait();dest.unlink(missing_ok=True);raise
    (out/"source.json").write_text(json.dumps({"article":article,"narration":script,"animation":"Approved AI portrait, 24 fps, CPU landmark-based facial animation; stationary hands; approximate audio-amplitude lip motion, not generative video"},ensure_ascii=False,indent=2))
    print(dest)

if __name__=="__main__":main()
