"""News thumbnails made only from the video's own verified editorial imagery."""
from pathlib import Path
import subprocess
import shutil
import re
from tempfile import TemporaryDirectory
import requests
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageOps
from image import latin_font, fit_headline, draw_mixed

INVITE = 'නවතම පුවත් සඳහා Subscribe කරන්න. ඔබේ අදහස Comment කරන්න. Like සහ Share කරන්න.'
ENDPOINT = 'https://youtube.googleapis.com/upload/youtube/v3/thumbnails/set'

def make_thumbnail(video, title, target, short=False, daily=False):
    target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    ffmpeg=shutil.which('ffmpeg') or imageio_ffmpeg.get_ffmpeg_exe()
    with TemporaryDirectory() as d:
        frame=Path(d)/'frame.png'
        subprocess.run([ffmpeg,'-v','error','-y','-i',str(video),'-frames:v','1',str(frame)],check=True,timeout=30)
        with Image.open(frame) as source:
            im=source.convert('RGB')
    return compose(im,title,target,short,daily)

def compose(frame,title,target,short=False,daily=False):
    # Bright broadcast branding, large legible Sinhala typography and only
    # the original video's imagery. Never substitute an unrelated photo.
    from PIL import ImageFilter
    w,h=(720,1280) if short else (1280,720)
    im=Image.new('RGB',(w,h),'#081c47')
    d=ImageDraw.Draw(im)
    for y in range(h):
        t=y/max(1,h-1)
        d.line((0,y,w,y),fill=(int(8+17*t),int(30+36*t),int(75+40*t)))
    glow=Image.new('RGBA',(w,h))
    gd=ImageDraw.Draw(glow)
    gd.ellipse((-w*.35,-h*.4,w*.8,h*.7),fill=(0,185,255,105))
    gd.ellipse((w*.5,h*.5,w*1.5,h*1.5),fill=(232,26,80,85))
    im=Image.alpha_composite(im.convert('RGBA'),glow.filter(ImageFilter.GaussianBlur(90))).convert('RGB')
    d=ImageDraw.Draw(im)
    d.polygon([(0,0),(w*.76,0),(w*.58,100),(0,100)],fill='#b50929')
    d.rectangle((0,0,w,8),fill='#ffcb38')
    d.rounded_rectangle((24,23,310,83),radius=12,fill='#ff2339',outline='#ffe4a1',width=2)
    d.text((40,36),'SL NEWS 24/7',font=latin_font(31,bold=True),fill='white')
    label='DAILY BULLETIN' if daily else 'NEWS UPDATE'
    d.text((332,43),label,font=latin_font(23,bold=True),fill='#fff16c')
    region=(24,124,696,765) if short else (24,126,603,660)
    x,y,x2,y2=region
    # Preserve the whole relevant scene, including any archive/context label.
    # A landscape export contains the original vertical news panel on the left.
    if not short and frame.size==(1280,720):
        frame=frame.crop((36,16,396,656))
    d.rounded_rectangle((x-5,y-5,x2+5,y2+5),radius=16,fill='#ffcc38')
    d.rectangle(region,fill='#06132d')
    fit=ImageOps.contain(frame.convert('RGB'),(x2-x,y2-y))
    im.paste(fit,(x+(x2-x-fit.width)//2,y+(y2-y-fit.height)//2))
    d=ImageDraw.Draw(im)
    tx,ty,tw,th=(38,842,644,354) if short else (640,213,600,400)
    d.rounded_rectangle((tx-12,ty-65,w-22,ty+th-6),radius=20,fill='#071632')
    d.rectangle((tx,ty-48,tx+112,ty-39),fill='#ffce35')
    clean=title.replace(' | SL NEWS 24/7','').strip()
    size,lines,step=fit_headline(d,clean,width=tw,max_height=th-25,start_size=66,min_size=20,bold=True)
    baseline=ty+max(0,size//4)
    for index,line in enumerate(lines):
        draw_mixed(d,(tx+2,baseline+3),line,size,fill='#000c21',bold=True)
        draw_mixed(d,(tx,baseline),line,size,fill='#fff14f' if index==0 else '#ffffff',bold=True)
        baseline+=step
    d.rectangle((0,h-50,w,h),fill='#be1031')
    d.rectangle((0,h-50,w,h-47),fill='#ffcf38')
    d.text((24,h-39),'SRI LANKA & WORLD NEWS',font=latin_font(22,bold=True),fill='white')
    target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    im.save(target,'JPEG',quality=92,optimize=True)
    return target

def set_thumbnail(headers,video_id,path):
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video_id):
        raise ValueError('Invalid video ID')
    data=Path(path).read_bytes()
    if not 4<len(data)<2*1024*1024:
        raise ValueError('Invalid thumbnail size')
    r=requests.post(ENDPOINT,params={'videoId':video_id,'uploadType':'media'},
        headers={**headers,'Content-Type':'image/jpeg'},data=data,timeout=(8,40))
    return 'set' if r.ok else 'http_'+str(r.status_code)

def apply_thumbnail(headers,video_id,video,title,target,short=False,daily=False):
    try:
        path=make_thumbnail(video,title,target,short,daily)
        return set_thumbnail(headers,video_id,path)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,requests.RequestException) as exc:
        return 'thumbnail_error_'+type(exc).__name__
