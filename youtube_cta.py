"""Animate the owner-approved glossy CTA artwork without changing news narration."""
import math
import imageio_ffmpeg
import shutil
import subprocess
from pathlib import Path
from PIL import Image

ASSET=Path(__file__).resolve().parent/'assets'/'youtube_cta_glossy.webp'

def panel(path):
    # Original approved artwork, trimmed and compressed for fast rendering.
    with Image.open(ASSET) as src:
        artwork=src.convert('RGBA')
        artwork.save(path,'PNG')
    return Path(path)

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
    badge=output.with_suffix('.cta.png')
    panel(badge)
    vertical=height>width
    overlay_width=int(width*(.78 if vertical else .58))//2*2
    x=int(width*(.045 if vertical else .21))
    y=int(height*(.69 if vertical else .80))
    start=max(0.0,duration-4.8)
    span=duration-start
    enter=min(.55,span*.22)
    fade=min(.42,span*.18)
    end=max(start+enter,duration-fade)
    # Ease-out slide, tiny settling bounce, gentle alpha reveal and exit.
    progress=f'min(1,max(0,(t-{start:.6f})/{enter:.6f}))'
    delta=f'max(0,t-{start+enter:.6f})'
    shift=max(3,int(height*.012))
    xpos=f'{x}-({overlay_width+x})*pow(1-{progress},3)'
    ypos=f'{y}-{shift}*exp(-7*{delta})*sin(16*{delta})'
    graph=(f'[1:v]scale={overlay_width}:-1,format=rgba,'
           f'fade=t=in:st={start:.6f}:d={enter:.6f}:alpha=1,'
           f'fade=t=out:st={end:.6f}:d={fade:.6f}:alpha=1[cta];'
           f"[0:v][cta]overlay=x='{xpos}':y='{ypos}':"
           f"enable='gte(t,{start:.6f})':shortest=1[v]")
    try:
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-y',
            '-i',str(source),'-loop','1','-framerate','30','-i',str(badge),
            '-filter_complex_threads','1','-filter_complex',graph,
            '-map','[v]','-map','0:a?','-c:v','libx264','-preset','fast',
            '-crf','23','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',
            str(output)],check=True,timeout=240)
        if output.stat().st_size<1000:
            raise RuntimeError('CTA video output incomplete')
    finally:
        badge.unlink(missing_ok=True)
    return output
