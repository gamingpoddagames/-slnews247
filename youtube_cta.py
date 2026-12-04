"""YouTube-only call-to-action overlay: preserve news video/audio, animate final seconds."""
import json
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def panel(path):
    image = Image.new("RGBA", (560, 98), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((0, 0, 559, 97), radius=21, fill="#111827")
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 14)
    except OSError:
        font = ImageFont.load_default()
    for x, w, label, color in [(8,170,"SUBSCRIBE","#e7192b"),(186,116,"LIKE","#263449"),
                                (310,116,"COMMENT","#263449"),(434,118,"SHARE","#263449")]:
        d.rounded_rectangle((x,9,x+w-1,88),radius=13,fill=color)
        d.text((x+w/2,69),label,font=font,fill="white",anchor="mm")
    d.rounded_rectangle((70,22,116,51),radius=7,fill="white")
    d.polygon([(87,28),(87,45),(101,36)],fill="#e7192b")
    d.polygon([(231,49),(231,34),(240,24),(244,21),(247,26),(247,33),(257,33),(261,36),(256,48)],fill="white")
    d.rectangle((222,34,227,50),fill="white")
    d.rounded_rectangle((348,25,389,48),radius=5,fill="white")
    d.polygon([(357,44),(357,55),(370,45)],fill="white")
    d.polygon([(468,50),(471,40),(479,33),(491,31),(491,22),(514,39),(491,55),(491,45),(479,46)],fill="white")
    image.save(path)


def render(source, output):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError("CTA output must not overwrite original")
    ffprobe = shutil.which("ffprobe")
    ffmpeg = shutil.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        raise RuntimeError("video tools missing")
    probe = subprocess.run([ffprobe,"-v","error","-show_streams","-show_format","-of","json",str(source)],
                           capture_output=True,text=True,check=True,timeout=30)
    meta = json.loads(probe.stdout)
    video = next(s for s in meta["streams"] if s["codec_type"] == "video")
    width, height = int(video["width"]), int(video["height"])
    duration = float(meta["format"]["duration"])
    if duration <= 0 or width < 200 or height < 200:
        raise ValueError("invalid video")
    output.parent.mkdir(parents=True,exist_ok=True)
    badge = output.with_suffix(".cta.png")
    panel(badge)
    # Keep away from the right-hand Shorts controls and lower description area.
    overlay_width = int(width * .76) // 2 * 2
    y = int(height * .69)
    x = int(width * .045)
    start = max(0.0,duration-3.8)
    # Slide in smoothly over 0.45 seconds and remain for the final moments.
    graph = (f"[1:v]scale={overlay_width}:-1[cta];[0:v][cta]overlay="
             f"x='{x}-(1-min(1,max(0,(t-{start:.3f})/0.45)))*{overlay_width+x}':"
             f"y={y}:enable='gte(t,{start:.3f})':eof_action=repeat[v]")
    try:
        subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y","-i",str(source),"-i",str(badge),
                        "-filter_complex",graph,"-map","[v]","-map","0:a?","-c:v","libx264","-preset","fast",
                        "-crf","23","-pix_fmt","yuv420p","-c:a","copy","-movflags","+faststart",
                        str(output)],check=True,timeout=180)
        if output.stat().st_size < 1000:
            raise RuntimeError("CTA video output incomplete")
    finally:
        badge.unlink(missing_ok=True)
    return output
