"""Offline review of a genuine previously reported story with the new visuals.
No upload, no destination credentials, no changes to production receipts.
"""
import json
import os
from pathlib import Path
from real_photo import bind_photo_history,select_real_photo,reel_photo_set
from story_reels import _reel_article,_render_reel,_media_attribution
from youtube_cta import render
from youtube_thumbnail import make_thumbnail
from scripts.export_news_previews import landscape

def main():
    state=json.loads(Path('data/sri_lanka_delivery.json').read_text(encoding='utf-8'))
    bind_photo_history(state)
    folder=Path('output/news_visual_preview')
    folder.mkdir(parents=True,exist_ok=True)
    rows=sorted(state.get('reels',{}).values(),key=lambda row:row.get('at',0),reverse=True)
    report={'status':'no_licensed_photo_found','attempts':[]}
    for row in rows[:20]:
        article=row.get('article',{})
        if not article.get('id') or not article.get('title_si') or not article.get('link'):
            continue
        candidate=_reel_article(article)
        try:
            photo,kind,credit=select_real_photo(candidate)
            report['attempts'].append({'article_id':article['id'],'title':article['title_si'],'media':kind})
            if not photo:
                continue
            base=folder/'original.mp4'
            path,format_name=_render_reel(candidate,str(base))
            render(path,folder/'news-preview-short.mp4')
            wide=landscape(path,article['title_si'],folder/'news-landscape.mp4')
            render(wide,folder/'news-preview-hd.mp4')
            make_thumbnail(path,article['title_si'],folder/'thumbnail-short.jpg',short=True)
            make_thumbnail(wide,article['title_si'],folder/'thumbnail-hd.jpg')
            report.update(status='rendered',title=article['title_si'],source=article['link'],
                          format=format_name,media_kind=kind,credit=_media_attribution(candidate))
            break
        except Exception as exc:
            report['attempts'].append({'article_id':article['id'],'error':type(exc).__name__})
    (folder/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('NEWS VISUAL PREVIEW:',json.dumps(report,ensure_ascii=False))
    if report['status']!='rendered':
        raise SystemExit('No real photo preview available; inspect report')
if __name__=='__main__':
    main()
