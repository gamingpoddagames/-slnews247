"""Private animated illustration prototype; not photorealistic lip sync."""
import os, subprocess, wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from voice import create_voice

OUT=Path("output/storyteller_preview")
STORY="එදා මහ වැසි වැටුණු රාත්‍රියක්. මම ගෙදර තනියම හිටියේ. එකපාරටම කවුරුහරි දොරට තට්ටු කළා. මම හෙමින් දොර ළඟට ගිහින් ඇහුවා, කවුද කියලා. ඒත් කිසිම උත්තරයක් ලැබුණේ නැහැ. මම දොර ඇරියා. එතන හිටපු කෙනා දැක්කම මට මගේ ඇස් අදහාගන්න බැරි වුණා."
def run(args):
    subprocess.run(args,check=True)
def render(voice):
    os.environ["SLNEWS_VOICE"]=voice
    audio=OUT/(voice+".mp3")
    if not create_voice(STORY,audio):
        raise RuntimeError("Required voice failed: "+voice)
    wav=OUT/(voice+".wav")
    run(["ffmpeg","-y","-v","error","-i",str(audio),"-ac","1","-ar","16000",str(wav)])
    with wave.open(str(wav),"rb") as w:
        samples=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(float)/32768
    fps=25
    proc=subprocess.Popen(["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s","540x960","-r",str(fps),"-i","-","-i",str(audio),"-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-shortest","-movflags","+faststart",str(OUT/(voice+".mp4"))],stdin=subprocess.PIPE)
    try:
        for i in range(int(np.ceil(len(samples)/640))):
            seg=samples[i*640:(i+1)*640]
            amp=min(1,float(np.sqrt(np.mean(seg**2)))*9)
            im=Image.new("RGB",(540,960),"#142535")
            d=ImageDraw.Draw(im)
            y=int(3*np.sin(i/20))
            d.ellipse((60,80,480,500),fill="#344b59")
            d.rounded_rectangle((70,570,470,990),80,fill="#426b79" if voice=="m1" else "#984e72")
            d.ellipse((145,175+y,395,540+y),fill="#241d1d")
            d.rounded_rectangle((234,470+y,306,600+y),20,fill="#b77d60")
            d.ellipse((165,205+y,375,520+y),fill="#ce9875")
            d.arc((165,180+y,375,380+y),180,355,fill="#241d1d",width=35)
            for x in (225,315):
                if i%105 in (0,1,2):
                    d.line((x-15,335+y,x+15,335+y),fill="#382522",width=3)
                else:
                    d.ellipse((x-15,326+y,x+15,344+y),fill="#fff3e2")
                    d.ellipse((x-5,326+y,x+5,344+y),fill="#352621")
            d.line((270,350+y,263,390+y,277,391+y),fill="#a76d53",width=3)
            h=3+int(amp*24)
            d.ellipse((245,430+y-h,295,430+y+h),fill="#63343b")
            if amp>.3:d.rectangle((254,422+y,286,427+y),fill="#f6e4d5")
            proc.stdin.write(im.tobytes())
    finally:
        proc.stdin.close()
        code=proc.wait()
    if code:raise RuntimeError("Video encoding failed")
if __name__=="__main__":
    OUT.mkdir(parents=True,exist_ok=True)
    for voice in ("oshadi","m1"):render(voice)
