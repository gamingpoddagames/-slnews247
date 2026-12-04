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
    w,h=(720,1280) if short else (1280,720)
    im=Image.new('RGB',(w,h),'#101b33')
    d=ImageDraw.Draw(im)
    for y in range(h):
        d.line((0,y,w,y),fill=(12+y*10//h,23+y*15//h,45+y*28//h))
    if short:
        region=(24,120,696,770)
    else:
        region=(22,96,550,676)
    x,y,x2,y2=region
    # Preserve existing visual labels and avoid inventing a dramatic event photograph.
    if not short and frame.size==(1280,720):
        frame=frame.crop((36,16,396,656))
    fit=ImageOps.contain(frame,(x2-x,y2-y))
    im.paste(fit,(x+(x2-x-fit.width)//2,y+(y2-y-fit.height)//2))
    d=ImageDraw.Draw(im)
    d.rectangle(region,outline='#748da9',width=2)
    d.rectangle((0,0,w,8),fill='#e7192b')
    d.rectangle((24,26,294,86),fill='#c51b30')
    d.text((38,35),'SL NEWS 24/7',font=latin_font(30,bold=True),fill='white')
    label='DAILY BULLETIN' if daily else 'NEWS UPDATE'
    d.text((320,40),label,font=latin_font(24,bold=True),fill='#ffda55')
    tx,ty,tw,th=(36,820,648,365) if short else (580,200,654,390)
    d.rectangle((tx,ty-30,tx+96,ty-21),fill='#ffcc44')
    clean=title.replace(' | SL NEWS 24/7','').strip()
    size,lines,step=fit_headline(d,clean,width=tw,max_height=th,start_size=54,min_size=20,bold=True)
    for line in lines:
        draw_mixed(d,(tx,ty),line,size,fill='white',bold=True)
        ty+=step
    d.rectangle((0,h-56,w,h),fill='#bd2034')
    d.text((24,h-43),'SRI LANKA & WORLD NEWS',font=latin_font(23,bold=True),fill='white')
    target=Path(target)
    im.save(target,'JPEG',quality=90,optimize=True)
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
