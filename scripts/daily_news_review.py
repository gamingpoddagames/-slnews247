"""Make one dated offline multi-story bulletin from actual recent newsroom reels."""
import json
import re
import subprocess
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo
from tempfile import TemporaryDirectory
from scripts.export_news_previews import landscape, source_info, panel
from vidiq_tiktok_bridge import recover_media

def eligible(state, now, limit=6):
    start=datetime.combine(now.date(),time.min,tzinfo=now.tzinfo).timestamp()
    end=now.timestamp()
    candidates=[]
    for ident,entry in state.get('reels',{}).items():
        from event_media_policy import eligible
        if not eligible(entry):
            continue
        a=entry.get('article',{})
        if not re.fullmatch('[a-f0-9]{24}',ident) or a.get('id')!=ident:
            continue
        if not start<=a.get('published',0)<=end:
            continue
        if entry.get('destinations',{}).get('facebook')!='accepted':
            continue
        if not a.get('title_si') or not a.get('link'):
            continue
        candidates.append((ident,a))
    return sorted(candidates,key=lambda x:x[1]['published'],reverse=True)[:limit]

def concat(clips, target):
    lst=target.parent/'sequence.txt'
    lst.write_text(''.join("file '"+p.resolve().as_posix()+"'\n" for p in clips),encoding='utf-8')
    subprocess.run(['ffmpeg','-y','-v','error','-f','concat','-safe','0','-i',str(lst),
        '-c','copy','-movflags','+faststart',str(target)],check=True,timeout=180)
    lst.unlink(missing_ok=True)

def main():
    now=datetime.now(ZoneInfo('Asia/Colombo'))
    state=json.loads(Path('data/sri_lanka_delivery.json').read_text(encoding='utf-8'))
    output=Path('output/daily_bulletin')
    output.mkdir(parents=True,exist_ok=True)
    items=[]
    with TemporaryDirectory(prefix='daily-news-') as temp:
        folder=Path(temp)
        clips=[]
        # Use only actual recent stories; never fabricate filler to meet length.
        for ident,article in eligible(state,now):
            try:
                source=folder/(ident+'.mp4')
                if not recover_media(ident,'reel',source):
                    continue
                info=source_info(state,source)
                if not info:
                    continue
                target=landscape(source,article['title_si'],folder/(ident+'-wide.mp4'))
                clips.append(target)
                items.append(info)
            except Exception as exc:
                print('Story unavailable for daily review:',ident,type(exc).__name__)
        report={'date':now.date().isoformat(),'status':'insufficient_verified_media','stories':items}
        if len(clips)>=2:
            target=output/(now.date().isoformat()+'-daily-news.mp4')
            concat(clips,target)
            panel('අද දවසේ ප්‍රධාන පුවත්',output/'thumbnail.png','DAILY NEWS BULLETIN')
            report.update(status='offline_preview',video=target.name,title='අද දවසේ ප්‍රධාන පුවත් | '+now.date().isoformat()+' | SL NEWS 24/7')
        (output/'editorial_review.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Daily bulletin:',report['status'],len(items),'stories')
if __name__=='__main__':
    main()
