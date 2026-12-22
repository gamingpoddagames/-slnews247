"""Credit-free portrait news review. No publishing or receipt changes."""
import json, time, subprocess, tempfile, math
from pathlib import Path
from array import array
from PIL import Image, ImageDraw, ImageOps, ImageFont
def speech_levels(samples,fps=24,rate=16000):
    levels=[]
    for i in range(math.ceil(len(samples)*fps/rate)):
        chunk=samples[i*rate//fps:(i+1)*rate//fps]
        levels.append(math.sqrt(sum(x*x for x in chunk)/max(1,len(chunk))))
    peak=max(levels,default=0)
    if peak<100: raise ValueError("No audible narration")
    return [min(1.,max(0.,(v/peak-.06)*1.8)) for v in levels]
from animated_bulletin import _slide, narration_for
from voice import create_voice

def render_presenter(article, output_path, review=False, narration_override=None, weather_cards=None):
    """Reusable studio renderer; never publishes or modifies delivery receipts."""
    portrait=Path("assets/news_presenter.webp")
    if not portrait.exists():
        portrait=Path("assets/c0cfe436-f96c-4623-86f5-cc17975fdef4.png")
    if not portrait.is_file():
        raise RuntimeError("Approved presenter asset missing")
    script=narration_override if narration_override is not None else narration_for(article)
    dest=Path(output_path)
    out=dest.parent/(dest.stem+"_presenter") if not review else dest.parent
    out.mkdir(parents=True,exist_ok=True)
    audio=out/"voice.mp3"
    timing=out/"phrase-timing.json"
    if not create_voice(script,str(audio),timing_path=timing):
        raise RuntimeError("Sinhala narration failed")
    pcm=subprocess.check_output(["ffmpeg","-v","error","-i",str(audio),"-ac","1","-ar","16000","-f","s16le","pipe:1"])
    samples=array("h");samples.frombytes(pcm)
    fps=24;levels=speech_levels(samples,fps)
    from scripts.sinhala_visemes import timeline
    shapes=timeline(json.loads(timing.read_text()),levels,fps)
    emphasis=0.0
    # A single full-width original studio shot, with no artificial side panels.
    from image import draw_mixed, fit_headline, latin_font
    from urllib.parse import urlparse
    from scripts.presenter_motion import PresenterMotion
    base=Image.new("RGB",(720,1280),"#071b36")
    draw=ImageDraw.Draw(base)
    draw.rectangle((0,0,720,132),fill="#a71930")
    draw.text((30,27),"SL NEWS 24/7",font=latin_font(46,bold=True),fill="white")
    draw_mixed(draw,(32,112),"පැය විසිහතර පුරාම",22,fill="#ffe1a2",bold=True)
    photo=ImageOps.contain(Image.open(portrait).convert("RGB"),(720,790),Image.Resampling.LANCZOS)
    motion=PresenterMotion(photo)
    x,y=(720-photo.width)//2,132
    end_y=y+photo.height
    draw.rectangle((0,end_y,720,end_y+34),fill="#102c50")
    draw.text((22,end_y+7),"SL NEWS 24/7",font=latin_font(17,bold=True),fill="white")
    draw.rectangle((0,end_y+34,720,1280),fill="#a71930")
    headline=article["title_si"]
    size,lines,step=fit_headline(draw,headline,width=650,max_height=1200-(end_y+65),start_size=34,min_size=18,bold=True)
    baseline=end_y+66
    for j,line in enumerate(lines):
        draw_mixed(draw,(32,baseline),line,size,bold=True,fill="#ffe1a2" if j==0 else "white")
        baseline+=step
    source=urlparse(article["link"]).netloc.removeprefix("www.")
    draw.line((30,1210,690,1210),fill="#e3a765",width=2)
    draw.text((30,1225),"SL NEWS 24/7",font=latin_font(21,bold=True),fill="white")
    weather_panels=[]
    if weather_cards:
        for city,value,label in weather_cards:
            panel=base.copy()
            pd=ImageDraw.Draw(panel)
            pd.rectangle((0,end_y+34,720,1208),fill="#102c50")
            draw_mixed(pd,(32,end_y+52),label,27,bold=True,fill="#b9e8ff")
            draw_mixed(pd,(32,end_y+95),city,30,bold=True,fill="white")
            pd.text((32,end_y+(145 if city or label else 65)),value,font=latin_font(48,bold=True),fill="#ffe1a2")
            weather_panels.append(panel)
    proc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","720x1280","-r",str(fps),"-i","pipe:0","-i",str(audio),"-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-c:a","aac","-shortest",str(dest)],stdin=subprocess.PIPE)
    monitor=None
    if review:
        from scripts.live_render_monitor import LiveMonitor
        monitor=LiveMonitor()
    try:
        for i,level in enumerate(levels):
            frame=(weather_panels[min(len(weather_panels)-1,i*len(weather_panels)//max(1,len(levels)))] if weather_panels else base).copy()
            t=i/fps
            target=max(levels[max(0,i-3):min(len(levels),i+4)])
            emphasis=.94*emphasis+.06*target
            frame.paste(motion.frame(t,*shapes[i],emphasis=emphasis),(x,y))
            # Original studio branding remains visible inside the portrait.
            proc.stdin.write(frame.tobytes())
            if monitor: monitor.update(frame,i,len(levels),fps)
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError("Video encoding failed")
        if monitor: monitor.update(frame,len(levels)-1,len(levels),fps,final=True)
    except BaseException:
        proc.kill();proc.wait();dest.unlink(missing_ok=True);raise
    (out/"source.json").write_text(json.dumps({"article":article,"narration":script,"animation":"Approved AI portrait, 24 fps, CPU landmark-based facial animation; stationary hands; Sinhala text-guided visemes with measured phrase durations and approximate within-phrase timing, not generative video"},ensure_ascii=False,indent=2))
    return str(dest)

def main():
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
    print(render_presenter(article,"output/realistic_presenter_review/news-preview.mp4",review=True))

if __name__=="__main__":main()
