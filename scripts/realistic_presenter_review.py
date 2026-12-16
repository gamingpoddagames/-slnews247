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
    _slide(article,article["title_si"],0,portrait,out/"layout.png",photo_label="AI NEWS PRESENTER")
    base=Image.open(out/"layout.png").convert("RGB")
    # Fit whole approved portrait without cropping the face or hands.
    photo=ImageOps.contain(Image.open(portrait).convert("RGB"),(650,485))
    x=35+(650-photo.width)//2;y=210
    draw=ImageDraw.Draw(base);draw.rectangle((35,210,685,699),fill="#07356d")
    # Mouth movement is a localized image warp, not a phoneme model.
    mx,my=int(photo.width*.48),int(photo.height*.302)
    rx,ry=max(8,int(photo.width*.065)),max(5,int(photo.height*.026))
    box=(mx-rx,my-ry,mx+rx,my+ry)
    mouth=photo.crop(box)
    mask=Image.new("L",mouth.size);ImageDraw.Draw(mask).ellipse((0,0,mouth.width-1,mouth.height-1),fill=255)
    from PIL import ImageFilter
    mask=mask.filter(ImageFilter.GaussianBlur(3))
    dest=out/"news-preview.mp4"
    proc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","720x1280","-r",str(fps),"-i","pipe:0","-i",str(audio),"-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-c:a","aac","-shortest",str(dest)],stdin=subprocess.PIPE)
    try:
        for level in levels:
            frame=base.copy();p=photo.copy()
            h=max(2,round(mouth.height*(.72+.45*level)))
            patch=mouth.resize((mouth.width,h),Image.Resampling.BICUBIC)
            alpha=mask.resize(patch.size,Image.Resampling.BICUBIC)
            p.paste(patch,(mx-rx,my-h//2),alpha)
            frame.paste(p,(x,y))
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait(timeout=120):raise RuntimeError("Video encoding failed")
    except BaseException:
        proc.kill();proc.wait();dest.unlink(missing_ok=True);raise
    (out/"source.json").write_text(json.dumps({"article":article,"narration":script,"animation":"approximate amplitude mouth warp; no true lip sync or hand motion"},ensure_ascii=False,indent=2))
    print(dest)

if __name__=="__main__":main()
