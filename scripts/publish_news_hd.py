"""Publish one HD report per local day and one distinct daily roundup.
Uses the same verified OAuth account as Shorts, with persistent upload reservations.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import time
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from slnews_youtube_direct import get_token, verify_channel, API, UPLOAD, TARGET_CHANNEL_ID
from slnews_youtube_buffer import claim, facebook_delivered
from slnews_buffer import REPO, BufferError
from scripts.export_news_previews import landscape, source_info
from vidiq_tiktok_bridge import recover_media
from youtube_cta import render as render_cta
from youtube_thumbnail import make_thumbnail, set_thumbnail, INVITE

def delivery_id(kind, date):
    return hashlib.sha256((TARGET_CHANNEL_ID+':'+kind+':'+date).encode()).hexdigest()[:24]

def marker_url(key):
    return 'https://api.github.com/repos/'+REPO+'/contents/data/youtube_attempts/'+key+'.json'

def github_headers():
    token=os.getenv('SLNEWS_ARTIFACT_READ_TOKEN','').strip()
    if not token:
        raise ValueError('GitHub checkpoint credential missing')
    return {'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json'}

def read_marker(key):
    r=requests.get(marker_url(key),headers=github_headers(),params={'ref':'main'},timeout=(8,30))
    if r.status_code==404:
        return None
    r.raise_for_status()
    blob=r.json()
    return blob['sha'], json.loads(base64.b64decode(blob['content']))

def store_receipt(key, entry):
    current=read_marker(key)
    if not current:
        raise ValueError('Missing upload reservation')
    response=requests.put(marker_url(key),headers=github_headers(),json={
        'message':'Record HD news receipt '+key,
        'content':base64.b64encode(json.dumps(entry,ensure_ascii=False).encode()).decode(),
        'sha':current[0],'branch':'main'},timeout=(8,35),allow_redirects=False)
    response.raise_for_status()

def build_metadata(title, description):
    def clean(s):
        return str(s).replace('<','').replace('>','')
    return {'snippet':{'title':clean(title)[:100],
        'description':clean(description)[:4650]+'\n\n'+INVITE+'\n\n#SLNEWS247 #SinhalaNews',
        'categoryId':'25','defaultLanguage':'si'},
        'status':{'privacyStatus':'public','selfDeclaredMadeForKids':False,'containsSyntheticMedia':True}}

def status_for(headers, entry):
    r=requests.get(API+'videos',headers=headers,params={'part':'status,snippet','id':entry['video_id']},timeout=(8,30))
    r.raise_for_status()
    items=r.json().get('items',[])
    if not items:
        return dict(entry,status='submitted')
    item=items[0]
    if item.get('snippet',{}).get('channelId')!=TARGET_CHANNEL_ID:
        raise ValueError('Video identity mismatch')
    status=item.get('status',{})
    return dict(entry,privacy=status.get('privacyStatus'),provider_status=status.get('uploadStatus'),
        status='completed' if status.get('privacyStatus')=='public' and status.get('uploadStatus')=='processed' else 'submitted',
        url='https://www.youtube.com/watch?v='+entry['video_id'])

def publish_once(headers, key, path, title, description, kind, date):
    prior=read_marker(key)
    if prior:
        receipt=prior[1]
        if receipt.get('video_id') and receipt.get('channel_id')==TARGET_CHANNEL_ID:
            current=status_for(headers,receipt)
            if current!=receipt:
                store_receipt(key,current)
            return current
        # Do not retry an uncertain transfer or a reserved upload.
        return {'status':'reserved_or_uncertain','kind':kind}
    branded=path.with_name(path.stem+'-youtube.mp4')
    try:
        render_cta(path,branded)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        branded=path
    thumbnail=Path('output/youtube_thumbnails')/(key+'.jpg')
    try:
        make_thumbnail(path,title,thumbnail,daily=kind=='daily')
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        thumbnail=None
    path=branded
    size=path.stat().st_size
    if size<20000:
        raise ValueError('Video incomplete')
    r=requests.post(UPLOAD,headers={**headers,'X-Upload-Content-Length':str(size),
        'X-Upload-Content-Type':'video/mp4'},params={'uploadType':'resumable','part':'snippet,status'},
        json=build_metadata(title,description),timeout=(10,45))
    if r.status_code in (403,429):
        return {'status':'provider_limit_or_permission','http':r.status_code,'kind':kind}
    r.raise_for_status()
    url=r.headers['Location']
    p=urlsplit(url)
    if p.scheme!='https' or p.hostname not in ('www.googleapis.com','youtube.googleapis.com'):
        raise ValueError('Unexpected upload URL')
    claim(key)
    with path.open('rb') as media:
        r=requests.put(url,headers={**headers,'Content-Type':'video/mp4','Content-Length':str(size)},
            data=media,timeout=(15,240))
    r.raise_for_status()
    video_id=r.json().get('id','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video_id):
        raise ValueError('Upload confirmation missing')
    receipt={'kind':kind,'date':date,'channel_id':TARGET_CHANNEL_ID,'video_id':video_id,
             'status':'submitted','url':'https://www.youtube.com/watch?v='+video_id}
    store_receipt(key,receipt)
    if thumbnail:
        try:
            receipt['thumbnail']=set_thumbnail(headers,video_id,thumbnail)
        except (OSError,ValueError,requests.RequestException) as exc:
            receipt['thumbnail']='thumbnail_error_'+type(exc).__name__
        store_receipt(key,receipt)
    try:
        receipt=status_for(headers,receipt)
        store_receipt(key,receipt)
    except (requests.RequestException,ValueError,KeyError):
        pass
    return receipt

def hd_source(now):
    state=json.loads(Path('data/sri_lanka_delivery.json').read_text(encoding='utf-8'))
    folder=Path('output/news_landscape')
    # Select just one fresh, source-attributed story. Never use arbitrary media.
    for ident,entry in sorted(state.get('reels',{}).items(),key=lambda kv:kv[1].get('article',{}).get('published',0),reverse=True)[:8]:
        from event_media_policy import eligible
        if not eligible(entry):
            continue
        article=entry.get('article',{})
        if not re.fullmatch(r'[a-f0-9]{24}',ident) or article.get('id')!=ident or not facebook_delivered(entry):
            continue
        if not 0<=now.timestamp()-article.get('published',0)<=21600 or not article.get('link'):
            continue
        source=Path('output/reels')/(ident+'.mp4')
        if not source.is_file() and not recover_media(ident,'reel',source):
            continue
        info=source_info(state,source)
        if not info:
            continue
        target=folder/(ident+'.mp4')
        if not target.is_file():
            landscape(source,info['title'],target)
        return target,info['title']+' | SL NEWS 24/7',description_for([info])
    return None

def description_for(items):
    # Keep the original publisher link and any required media licence credit.
    result=[]
    for i,item in enumerate(items,1):
        result.append(f"{i}. {item['title']}\n{item.get('summary','')}\n{item.get('source','')}\n{item.get('attribution','')}".strip())
    return '\n\n'.join(result)

def bulletin_source(date):
    folder=Path('output/daily_bulletin')
    report=folder/'editorial_review.json'
    if not report.is_file():
        return None
    data=json.loads(report.read_text(encoding='utf-8'))
    if data.get('status')!='offline_preview' or data.get('date')!=date:
        return None
    items=data.get('stories',[])
    from event_media_policy import required
    if required() and not all(x.get('exact_event_media') is True for x in items):
        return None
    if len({x.get('id') for x in items})<2:
        return None
    path=folder/(date+'-daily-news.mp4')
    if not path.is_file():
        return None
    return path,data['title'],description_for(items)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('kind',choices=['hd','daily'])
    kind=parser.parse_args().kind
    now=datetime.now(ZoneInfo('Asia/Colombo'))
    date=now.date().isoformat()
    key=delivery_id(kind,date)
    out=Path('output/youtube_'+kind+'_delivery.json')
    out.parent.mkdir(parents=True,exist_ok=True)
    result={'status':'setup_required','kind':kind}
    try:
        if os.getenv('SLNEWS_YOUTUBE_UPLOAD_PAUSED','').lower()=='true':
            result['status']='paused'
        else:
            raw=os.getenv('SLNEWS_YOUTUBE_OAUTH_JSON','').strip()
            if raw:
                headers={'Authorization':'Bearer '+get_token(raw)}
                verify_channel(headers)
                prior=read_marker(key)
                if prior:
                    receipt=prior[1]
                    result=status_for(headers,receipt) if receipt.get('video_id') and receipt.get('channel_id')==TARGET_CHANNEL_ID else {'status':'reserved_or_uncertain','kind':kind}
                    if result!=receipt and result.get('video_id'):
                        store_receipt(key,result)
                else:
                    source=hd_source(now) if kind=='hd' else bulletin_source(date)
                    result=publish_once(headers,key,*source,kind,date) if source else {'status':'no_eligible_video','kind':kind}
    except (requests.RequestException,ValueError,KeyError,OSError,RuntimeError,BufferError) as exc:
        result={'status':'delivery_error','kind':kind,'error':type(exc).__name__}
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('YOUTUBE LONG FORM:',json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    main()
