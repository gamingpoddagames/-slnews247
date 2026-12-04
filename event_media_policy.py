"""Exact-event-only production gate. Historic graphic/context reels cannot leak to a new destination."""
import hashlib
import json
import os
from pathlib import Path

EXACT_KINDS=frozenset(('verified_event_photo','verified_event_video_frame','licensed_article_photo'))
EXACT_FORMATS=frozenset(('approved_exact_event_clip','verified_event_clip','verified_event_photo_reel',
                         'photo_news_reel:verified_event_photo','photo_news_reel:verified_event_video_frame',
                         'photo_news_reel:licensed_article_photo'))

def required():
    return os.getenv('SLNEWS_EXACT_EVENT_ONLY','false').lower()=='true'

def approved_format(name):
    return name in EXACT_FORMATS

def eligible(entry):
    return not required() or approved_format(entry.get('format'))

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as fp:
        for block in iter(lambda: fp.read(65536),b''):
            h.update(block)
    return h.hexdigest()

def write_receipt(path, article_id, format_name, attribution):
    path=Path(path)
    data={'article_id':article_id,'attribution':attribution,'format':format_name}
    if required():
        if not approved_format(format_name):
            raise ValueError('Exact event media missing')
        data.update(exact_event_media=True,sha256=digest(path))
    Path(str(path)+'.attribution.json').write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')

def verified_asset(path, article_id):
    if not required():
        return True
    try:
        path=Path(path)
        receipt=json.loads(Path(str(path)+'.attribution.json').read_text(encoding='utf-8'))
        return (receipt.get('article_id')==article_id and receipt.get('exact_event_media') is True
                and approved_format(receipt.get('format')) and receipt.get('sha256')==digest(path))
    except (OSError,ValueError,TypeError):
        return False
