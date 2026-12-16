"""Mirror Facebook reels via the official YouTube Data API after owner OAuth."""
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from slnews_youtube_buffer import facebook_delivered, claim, BufferError

TARGET_CHANNEL_ID = 'UCixl1iZWPK-o8EWxwAz_xJg'
from vidiq_tiktok_bridge import recover_media, caption_for
from youtube_cta import render as render_youtube_cta
from youtube_thumbnail import apply_thumbnail, INVITE

API = 'https://www.googleapis.com/youtube/v3/'
UPLOAD = 'https://www.googleapis.com/upload/youtube/v3/videos'
TOKEN = 'https://oauth2.googleapis.com/token'
SCOPES = ('https://www.googleapis.com/auth/youtube.upload',
          'https://www.googleapis.com/auth/youtube.readonly')

def get_token(raw):
    info = json.loads(raw)
    response = requests.post(TOKEN, data={
        'client_id': info['client_id'], 'client_secret': info['client_secret'],
        'refresh_token': info['refresh_token'], 'grant_type': 'refresh_token'
    }, timeout=(8, 30))
    response.raise_for_status()
    auth = response.json()
    if not set(SCOPES).issubset(set(auth.get('scope', '').split())):
        raise ValueError('Required YouTube permissions not confirmed')
    return auth['access_token']

def verify_channel(headers):
    response = requests.get(API+'channels', headers=headers,
                            params={'part':'id','mine':'true','maxResults':50}, timeout=(8,30))
    response.raise_for_status()
    ids = {c['id'] for c in response.json().get('items', [])}
    expected = os.getenv('SLNEWS_YOUTUBE_CHANNEL_ID','').strip()
    if ids != {expected} or expected != TARGET_CHANNEL_ID:
        raise ValueError('Wrong or ambiguous YouTube channel')
    return expected

def metadata(article, caption):
    clean = lambda s: str(s).replace('<','').replace('>','')
    return {'snippet': {'title': clean(article['title_si'])[:100],
                        'description': clean(caption)[:4650]+'\n\n'+INVITE+'\n\n#Shorts #SLNEWS247',
                        'categoryId':'25','defaultLanguage':'si'},
            'status': {'privacyStatus':'public','selfDeclaredMadeForKids':False,
                       'containsSyntheticMedia':True}}

def check_video(headers, entry, channel):
    response = requests.get(API+'videos', headers=headers, params={
        'part':'status,snippet,processingDetails','id':entry['post_id']}, timeout=(8,30))
    response.raise_for_status()
    items = response.json().get('items', [])
    if not items:
        return False
    item = items[0]
    if item.get('id') != entry['post_id'] or item.get('snippet',{}).get('channelId') != channel:
        raise ValueError('YouTube video channel mismatch')
    status = item.get('status',{})
    entry['provider_status'] = status.get('uploadStatus')
    entry['privacy'] = status.get('privacyStatus')
    entry['processing_status'] = item.get('processingDetails',{}).get('processingStatus')
    entry['checked_at'] = time.time()
    if status.get('uploadStatus') in ('failed', 'rejected', 'deleted') or entry['processing_status'] == 'failed':
        entry['status'] = 'failed_review_required'
        return False
    if status.get('uploadStatus') == 'processed' and status.get('privacyStatus') == 'public':
        entry['status'] = 'completed'
        entry['post_url'] = 'https://www.youtube.com/shorts/'+entry['post_id']
        return True
    return False

def publish_news_youtube(state, now, preview=False, save=None):
    # Explicit pause is fail-closed; no alternative publishing route.
    if os.getenv('SLNEWS_YOUTUBE_UPLOAD_PAUSED', '').lower() == 'true':
        return {'mode':'preview_only','status':'account_authorization_required','sent':0,'submitted':0,'errors':[]}
    raw = os.getenv('SLNEWS_YOUTUBE_OAUTH_JSON','').strip()
    # Never use the old account or an alternate publishing route.
    if not raw:
        return {'mode':'youtube_direct','status':'setup_required','sent':0,'submitted':0,'errors':[]}
    report = {'mode':'youtube_direct','status':'ready','sent':0,'submitted':0,'errors':[]}
    if preview:
        return dict(report,status='preview')
    save = save or (lambda _:None)
    try:
        headers = {'Authorization':'Bearer '+get_token(raw)}
        channel = verify_channel(headers)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return dict(report,status='connection_required',errors=['youtube_oauth_or_channel_check_failed'])
    journal = state.setdefault('buffer_youtube',{})
    thumbnail_checks = 0
    for ident, entry in sorted(journal.items(), key=lambda pair: pair[1].get('checked_at', 0)):
        if entry.get('status') == 'completed' and not entry.get('thumbnail'):
            if thumbnail_checks >= 2 or now - entry.get('checked_at', 0) < 3600:
                continue
            if entry.get('channel_id') == channel and entry.get('route') == 'youtube_direct':
                thumbnail_checks += 1
        if entry.get('channel_id')==channel and entry.get('route')=='youtube_direct' and (entry.get('status')=='submitted' or (entry.get('status')=='completed' and not entry.get('thumbnail'))) and entry.get('post_id'):
            try:
                was_pending = entry['status'] == 'submitted'
                confirmed = check_video(headers,entry,channel)
                report['sent'] += int(was_pending and confirmed)
                save(state)
                if entry.get('status') == 'failed_review_required':
                    report['errors'].append('youtube_processing_failed')
                if confirmed and entry.get('processing_status')=='succeeded' and not entry.get('thumbnail'):
                    article=state.get('reels',{}).get(ident,{}).get('article',{})
                    if re.fullmatch(r'[a-f0-9]{24}',ident) and article.get('id')==ident:
                        media=Path('output/reels')/(ident+'.mp4')
                        if media.is_file() or recover_media(ident,'reel',media):
                            entry['thumbnail']=apply_thumbnail(headers,entry['post_id'],media,article['title_si'],Path('output/youtube_thumbnails')/(ident+'.jpg'),short=True)
                save(state)
            except (requests.RequestException,ValueError,KeyError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
                report['errors'].append('receipt_or_thumbnail:' + type(exc).__name__)
                continue
    max_items = max(1,min(3,int(os.getenv('MAX_REELS_PER_RUN','2'))))
    attempts = 0
    rebuilt = 0
    report.update(eligible_candidates=0, rebuilt=0, media_unavailable=0)
    # Newest eligible news first, independent of prior Facebook delivery time.
    for ident,reel in sorted(state.get('reels',{}).items(),key=lambda item:item[1].get('article',{}).get('published',0),reverse=True):
        from event_media_policy import eligible, verified_asset
        if not eligible(reel):
            continue
        article = reel.get('article',{})
        if ident in journal or not re.fullmatch(r'[a-f0-9]{24}',ident) or article.get('id')!=ident:
            continue
        if not facebook_delivered(reel) or not 0<=now-article.get('published',0)<=43200:
            continue
        if attempts>=max_items:
            break
        path = Path('output/reels')/(ident+'.mp4')
        report['eligible_candidates'] += 1
        stage = 'prepare_media'
        try:
            # Old Facebook receipts often outlive their downloadable artifacts.
            # Rebuild a bounded number of fresh, already verified stories using
            # today's renderer, without sending them to Facebook again.
            manifest = Path(str(path)+'.attribution.json')
            if not path.is_file() or not manifest.is_file() or not verified_asset(path, ident):
                if rebuilt >= max_items:
                    report['media_unavailable'] += 1
                    continue
                rebuilt += 1
                from story_reels import _render_reel, _media_attribution, _approved_asset_attribution
                from event_media_policy import write_receipt, required, approved_format
                path.parent.mkdir(parents=True, exist_ok=True)
                rendered, fmt = _render_reel(article, str(path))
                path = Path(rendered)
                if required() and not approved_format(fmt):
                    report['media_unavailable'] += 1
                    continue
                credit = (_approved_asset_attribution(article, 'video') if fmt == 'approved_exact_event_clip' else _media_attribution(article))
                write_receipt(path, ident, fmt, credit)
                report['rebuilt'] += 1
                print('YouTube fresh reel rebuilt:', ident, fmt)
            if not verified_asset(path, ident):
                report['media_unavailable'] += 1
                continue
            stage = 'caption'
            caption = caption_for(article,path)
            with tempfile.TemporaryDirectory(prefix='youtube-direct-') as tmp:
                stage = 'cta_render'
                try:
                    decorated = Path(render_youtube_cta(path,Path(tmp)/path.name))
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                    # A cosmetic overlay must not block the verified original news video.
                    decorated = path
                    report['cta_fallbacks'] = report.get('cta_fallbacks', 0) + 1
                    print('YouTube Shorts CTA fallback:', type(exc).__name__)
                size = decorated.stat().st_size
                if size<=0:
                    raise ValueError('Empty video')
                attempts += 1
                # Initialize a resumable upload, then reserve the shared story
                # marker before sending video bytes. No blind retries on ambiguity.
                stage = 'upload_initialize'
                response = requests.post(UPLOAD,headers={**headers,
                    'X-Upload-Content-Length':str(size),'X-Upload-Content-Type':'video/mp4'},
                    params={'uploadType':'resumable','part':'snippet,status'},
                    json=metadata(article,caption),timeout=(10,45))
                if response.status_code in (403,429):
                    report['status']='provider_limit_or_permission'
                    break
                response.raise_for_status()
                location = response.headers['Location']
                parsed = urlsplit(location)
                if parsed.scheme!='https' or parsed.hostname not in ('www.googleapis.com','youtube.googleapis.com'):
                    raise ValueError('Unexpected upload host')
                stage = 'reserve'
                claim(ident)
                entry = journal[ident] = {'status':'uncertain','route':'youtube_direct',
                                           'checked_at':now,'channel_id':channel}
                save(state)
                stage = 'upload_transfer'
                with decorated.open('rb') as video:
                    uploaded = requests.put(location,headers={**headers,'Content-Type':'video/mp4',
                        'Content-Length':str(size)},data=video,timeout=(15,180))
                uploaded.raise_for_status()
                item = uploaded.json()
                video_id = item.get('id','')
                if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video_id):
                    raise ValueError('Upload not confirmed')
                stage = 'save_receipt'
                entry.update(status='submitted',post_id=video_id,submitted_at=time.time())
                save(state)
                report['submitted'] += 1
                stage = 'verify_receipt'
                report['sent'] += int(check_video(headers,entry,channel))
                if entry.get('status') == 'failed_review_required':
                    report['errors'].append('youtube_processing_failed')
                save(state)
        except (BufferError, requests.RequestException, OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
            # Never log credentials, upload session URLs or raw provider messages.
            detail = stage + ':' + type(exc).__name__
            response = getattr(exc, 'response', None)
            if response is not None:
                detail += ':http_' + str(response.status_code)
                try:
                    reason = response.json().get('error', {}).get('errors', [{}])[0].get('reason', '')
                    if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,60}', reason):
                        detail += ':' + reason
                except (ValueError, TypeError, KeyError, AttributeError, IndexError):
                    pass
            report['errors'].append(detail)
            print('YouTube Shorts upload issue:', detail)
            # Uncertain reservations are retained to prevent duplicate uploads.
    return report
