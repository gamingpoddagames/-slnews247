"""Offline preview overlay. Never publishes or changes production settings.
Requires ffmpeg, ffprobe, cairosvg. Input must be a local voiced news preview.
Amplitude-driven mouth motion is approximate, not phoneme-level lip sync.
"""
import argparse
import json
import math
import subprocess
import sys
from array import array
from pathlib import Path
from presenter_character import person

def speech_levels(samples, fps=15, rate=16000):
    levels = []
    for i in range(math.ceil(len(samples)*fps/rate)):
        chunk = samples[i*rate//fps:(i+1)*rate//fps]
        rms = math.sqrt(sum(x*x for x in chunk)/max(1,len(chunk)))
        levels.append(rms)
    peak = max(levels, default=0)
    if peak < 100:
        raise ValueError("No audible narration; refusing talking presenter")
    return [min(1., max(0., (v/peak-.06)*1.8)) for v in levels]

def presenter_svg(t, level, gender, topic):
    motion = {"general":.65, "sports":1.1, "weather":.55, "breaking":.4}[topic]
    wave = math.sin(t*1.3)*motion
    rig = person(145, 435, 1.43, kind=gender, talk=level, wave=wave, seed=t*.75)
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="290" height="470" viewBox="0 0 290 470">'
            + rig + '<rect x="65" y="439" width="160" height="25" rx="6" fill="#18324e"/>'
            '<text x="145" y="456" font-family="sans-serif" font-size="13" text-anchor="middle" fill="white">AI NEWS PRESENTER</text></svg>')

def render(source, destination, gender="woman", topic="general"):
    import cairosvg
    from PIL import Image
    from io import BytesIO
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve() or destination.exists():
        raise ValueError("Choose a new output path")
    probe = json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams","-of","json",str(source)]))
    video = next(s for s in probe["streams"] if s["codec_type"]=="video")
    if (video["width"],video["height"]) != (720,1280):
        raise ValueError("Preview expects existing 720x1280 news bulletin layout")
    pcm = subprocess.check_output(["ffmpeg","-v","error","-i",str(source),"-map","0:a:0","-ac","1","-ar","16000","-f","s16le","pipe:1"])
    samples = array("h"); samples.frombytes(pcm)
    if sys.byteorder != "little": samples.byteswap()
    fps = 15
    levels = speech_levels(samples,fps)
    destination.parent.mkdir(parents=True,exist_ok=True)
    args = ["ffmpeg","-n","-v","error","-filter_complex_threads","1","-i",str(source),"-f","rawvideo","-pix_fmt","rgba","-s","290x470","-r",str(fps),"-i","pipe:0",
            "-filter_complex","[0:v][1:v]overlay=215:240:shortest=1[v]","-map","[v]","-map","0:a:0","-c:v","libx264","-preset","veryfast","-crf","23","-c:a","aac","-movflags","+faststart","-shortest",str(destination)]
    proc = subprocess.Popen(args,stdin=subprocess.PIPE)
    try:
        for i,level in enumerate(levels):
            png = cairosvg.svg2png(bytestring=presenter_svg(i/fps,level,gender,topic).encode())
            with Image.open(BytesIO(png)) as im:
                proc.stdin.write(im.convert("RGBA").tobytes())
        proc.stdin.close()
        if proc.wait(timeout=180): raise RuntimeError("Presenter encoding failed")
    except BaseException:
        proc.kill(); proc.wait()
        destination.unlink(missing_ok=True)
        raise
    return destination

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source"); p.add_argument("destination")
    p.add_argument("--gender",choices=["man","woman"],default="woman")
    p.add_argument("--topic",choices=["general","sports","weather","breaking"],default="general")
    a=p.parse_args()
    print(render(a.source,a.destination,a.gender,a.topic))
