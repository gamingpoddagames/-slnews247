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
    x,y=35+(650-photo.width)//2,210+(485-photo.height)//2
    # Fill the whole studio with matching blue lighting, not a separate signboard.
    for yy in range(210,696):
        q=(yy-210)/486
        c=(int(4+5*q),int(51+23*q),int(128+35*q))
        draw.line((35,yy,685,yy),fill=c)
    for yy in (270,380,490,600):
        draw.line((35,yy,685,yy-18),fill="#1265b6",width=2)
    for xx in (65,655):
        draw.line((xx,210,xx,695),fill="#287bd1",width=3)
    # Keep the original integrated SL NEWS logo; no overlapping floating panel.
    # Replace duplicate lower headline with a source credit.
    from urllib.parse import urlparse
    source=urlparse(article["link"]).netloc.removeprefix("www.")
    draw.rectangle((44,1080,676,1217),fill="#a4192e")
    credit_font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",24)
    draw.text((57,1100),"SOURCE  |  "+source,font=credit_font,fill="white")
    draw.text((57,1150),"SL NEWS 24/7  •  AI PRESENTER",font=credit_font,fill="#ffd78a")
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
            # Original studio branding remains visible inside the portrait.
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
