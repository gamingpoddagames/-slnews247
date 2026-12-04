"""Create local editorial review copies of current news in multiple formats.
No platform calls, credential access, or upload code.
"""
from pathlib import Path
import json
import subprocess
from PIL import Image, ImageDraw
from image import draw_mixed, fit_headline, latin_font
from youtube_cta import render

def panel(title, output, label='NEWS UPDATE'):
    canvas=Image.new('RGB',(1280,720),'#101b33')
    draw=ImageDraw.Draw(canvas)
    draw.rectangle((0,0,1280,8),fill='#c52235')
    draw.rectangle((0,656,1280,720),fill='#b51e32')
    draw.rectangle((438,96,1250,640),fill='#162943')
    draw.text((468,116),'SL NEWS 24/7',font=latin_font(44,bold=True),fill='white')
    draw.text((470,186),label,font=latin_font(25,bold=True),fill='#ffca55')
    draw.line((470,230,1210,230),fill='#b51e32',width=5)
    size,lines,step=fit_headline(draw,title,width=722,max_height=320,start_size=48,min_size=20,bold=True)
    y=285
    for line in lines:
        draw_mixed(draw,(470,y),line,size,fill='white',bold=True)
        y+=step
    draw.text((470,675),'SRI LANKA & WORLD NEWS IN SINHALA',font=latin_font(20,bold=True),fill='white')
    output.parent.mkdir(parents=True,exist_ok=True)
    canvas.save(output)
    return output

def landscape(source, title, target):
    """Keep original news imagery, labels and audio intact; no crop or stretch."""
    target.parent.mkdir(parents=True,exist_ok=True)
    background=panel(title,target.with_suffix('.png'))
    graph="[0:v]scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2,setsar=1[news];[1:v][news]overlay=36:16:shortest=1,format=yuv420p[v]"
    subprocess.run(['ffmpeg','-y','-v','error','-i',str(source),'-loop','1','-framerate','30','-i',str(background),
        '-filter_complex',graph,'-map','[v]','-map','0:a:0','-c:v','libx264','-preset','veryfast','-crf','24',
        '-r','30','-c:a','aac','-ar','44100','-ac','2','-b:a','128k','-shortest','-movflags','+faststart',str(target)],
        check=True,timeout=180)
    if target.stat().st_size<20000:
        raise ValueError('Incomplete landscape export')
    return target

def source_info(state, video):
    from event_media_policy import eligible, verified_asset
    entry=state.get('reels',{}).get(video.stem) or {}
    if not eligible(entry) or not verified_asset(video,video.stem):
        return None
    article=entry.get('article',{})
    if article.get('id')!=video.stem or not article.get('title_si'):
        return None
    sidecar=Path(str(video)+'.attribution.json')
    if not sidecar.is_file():
        return None
    credit=json.loads(sidecar.read_text(encoding='utf-8'))
    if credit.get('article_id')!=video.stem:
        return None
    return {'id':video.stem,'title':article['title_si'],'summary':article.get('summary_si',''),
        'source':article.get('link',''),'attribution':credit.get('attribution',''),
        'published':article.get('published',0),'exact_event_media':credit.get('exact_event_media') is True}

def main():
    source=Path('output/reels')
    output=Path('output/shorts_previews')
    if not source.is_dir():
        return
    state=json.loads(Path('data/sri_lanka_delivery.json').read_text(encoding='utf-8'))
    results=[]
    for video in sorted(source.glob('*.mp4'))[:3]:
        try:
            info=source_info(state,video)
            if not info:
                continue
            short=render(video,output/video.name)
            wide=landscape(video,info['title'],Path('output/news_landscape')/video.name)
            info.update({'short':str(short),'landscape':str(wide),'status':'offline_preview'})
            Path('output/news_landscape',video.stem+'.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
            results.append(info)
        except Exception as exc:
            results.append({'file':video.name,'status':'error','reason':type(exc).__name__})
    if results:
        output.mkdir(parents=True,exist_ok=True)
        (output/'review.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Offline content packages:',sum(r['status']=='offline_preview' for r in results))
if __name__=='__main__':
    main()
