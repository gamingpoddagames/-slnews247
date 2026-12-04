"""Sequential owner-approved glossy CTA: appear, click, ripple, disappear.
The cursor and clicks are visual invitations only. The original audio is copied.
"""
import math
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw
import imageio_ffmpeg

ASSET = Path(__file__).resolve().parent/'assets'/'youtube_cta_glossy.webp'
ORDER = ('subscribe', 'like', 'comment', 'share')
# Crop boundaries of the approved four-button artwork.
BOUNDARIES = (0, .297, .497, .759, 1)
FPS = 30
SECONDS = 5.6

def panel(path):
    with Image.open(ASSET) as src:
        src.convert('RGBA').save(path, 'PNG')
    return Path(path)

def buttons():
    with Image.open(ASSET) as src:
        artwork = src.convert('RGBA')
    w,h = artwork.size
    return [artwork.crop((round(w*BOUNDARIES[i]),0,
                          round(w*BOUNDARIES[i+1]),h))
            for i in range(4)]

def clamp(value):
    return max(0.0, min(1.0, value))

def ease(value):
    return 1-(1-clamp(value))**3

def scene_at(progress):
    """Return one active button and its local phase, never multiple buttons."""
    value = clamp(progress)*4
    index = min(3,int(value))
    return index, value-index

def canvas_size(width,height):
    vertical = height > width
    w = max(100, int(width*(.72 if vertical else .43)))//2*2
    h = max(80, int(w*.64))//2*2
    return w,h

def animation_frame(sprites, size, index, phase):
    """Single animated button; cursor approaches, presses, ripple and fade."""
    w,h = size
    out = Image.new('RGBA',size,(0,0,0,0))
    p = clamp(phase)
    alpha = min(ease(p/.16), clamp((1-p)/.16))
    if alpha<=0:
        return out
    # All four buttons keep their original aspect ratio and common scale.
    longest=max(im.width for im in sprites)
    tallest=max(im.height for im in sprites)
    factor=min(w*.86/longest,h*.63/tallest)
    appear=.84+.16*ease(p/.18)
    press=1-.105*max(0,1-abs(p-.53)/.10)
    scale=factor*appear*press
    sprite=sprites[index]
    sprite=sprite.resize((max(1,round(sprite.width*scale)),max(1,round(sprite.height*scale))),Image.Resampling.LANCZOS)
    if alpha<1:
        sprite.putalpha(sprite.getchannel('A').point(lambda a:round(a*alpha)))
    cx=w*.5
    cy=h*.40+(1-ease(p/.20))*h*.12-ease((p-.84)/.16)*h*.08
    out.alpha_composite(sprite,(round(cx-sprite.width/2),round(cy-sprite.height/2)))
    # Pointer moves toward the button, makes contact, and retreats.
    if .19<=p<=.90:
        cursor=Image.new('RGBA',size,(0,0,0,0))
        draw=ImageDraw.Draw(cursor)
        travel=ease((p-.19)/.29)
        retreat=ease((p-.73)/.17)
        px=cx+(.24*(1-travel)+.10*retreat)*w
        py=cy+(.34*(1-travel)+.22*retreat)*h
        click=clamp((p-.50)/.23)
        if .50<=p<.73:
            radius=max(2,round(w*(.025+.095*click)))
            opacity=round(235*(1-click)*alpha)
            draw.ellipse((px-radius,py-radius,px+radius,py+radius),
                         outline=(255,245,190,opacity),width=max(2,round(w*.008)))
        unit=max(10,w*.075)
        shape=[(0,0),(0,.96),(.24,.72),(.49,1.12),(.68,1.02),(.43,.62),(.78,.60)]
        points=[(round(px+x*unit),round(py+y*unit)) for x,y in shape]
        shadow=[(x+2,y+3) for x,y in points]
        draw.polygon(shadow,fill=(0,0,0,round(120*alpha)))
        draw.polygon(points,fill=(255,255,255,round(255*alpha)))
        draw.line(points+[points[0]],fill=(18,28,48,round(255*alpha)),width=max(1,round(w*.005)))
        out.alpha_composite(cursor)
    return out

def render(source, output):
    source,output=Path(source),Path(output)
    if source.resolve()==output.resolve():
        raise ValueError('CTA output must not overwrite original')
    ffmpeg=shutil.which('ffmpeg') or imageio_ffmpeg.get_ffmpeg_exe()
    reader=imageio_ffmpeg.read_frames(str(source))
    try:
        meta=next(reader)
    finally:
        reader.close()
    width,height=meta['size']
    duration=float(meta['duration'])
    if duration<=0 or width<200 or height<200:
        raise ValueError('invalid video')
    output.parent.mkdir(parents=True,exist_ok=True)
    span=min(SECONDS,duration)
    start=max(0,duration-span)
    n=max(2,math.ceil(span*FPS))
    size=canvas_size(width,height)
    sprites=buttons()
    vertical=height>width
    x=int(width*.035) if vertical else (width-size[0])//2
    y=min(height-size[1]-2, int(height*(.61 if vertical else .72)))
    with TemporaryDirectory(prefix='news-cta-') as folder:
        folder=Path(folder)
        for i in range(n):
            idx,phase=scene_at(i/(n-1))
            animation_frame(sprites,size,idx,phase).save(folder/f'{i:04d}.png')
        graph=(f'[1:v]format=rgba,setpts=PTS-STARTPTS+{start:.6f}/TB[cta];'
               f"[0:v][cta]overlay=x={x}:y={y}:enable='gte(t,{start:.6f})':"
               'eof_action=pass:repeatlast=0[v]')
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y',
            '-i',str(source),'-framerate',str(FPS),'-i',str(folder/'%04d.png'),
            '-filter_complex_threads','1','-filter_complex',graph,
            '-map','[v]','-map','0:a?','-c:v','libx264','-preset','fast',
            '-crf','23','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',
            str(output)],check=True,timeout=240)
    if output.stat().st_size<1000:
        raise RuntimeError('CTA video output incomplete')
    return output
