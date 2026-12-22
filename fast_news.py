"""Fast Sri Lankan Sinhala RSS alerts with durable per-destination receipts."""
import hashlib
import json
import os
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests
from bs4 import BeautifulSoup

from news_priority import OFFICIAL_WEATHER_SOURCE, OFFICIAL_WEATHER_FEED, ordered, still_eligible, tier

SOURCES = [
    (OFFICIAL_WEATHER_SOURCE, OFFICIAL_WEATHER_FEED),
    ('Ada Derana Sinhala', 'https://sinhala.adaderana.lk/rss.php'),
    ('Dinamina', 'https://www.dinamina.lk/feed/'),
    ('Divaina', 'https://www.divaina.lk/feed'),
    ('Lankadeepa Latest', 'https://www.lankadeepa.lk/rss/latest_news/1'),
    ('Lankadeepa Business', 'https://www.lankadeepa.lk/rss/business/9'),
    ('Siyatha News', 'https://siyathanews.lk/feed/'),
    ('ITN News', 'https://www.itnnews.lk/feed/'),
    ('Lankasara Sinhala', 'https://lankasara.com/si/feed/'),
    ('Newsfirst Sinhala', 'https://sinhala.newsfirst.lk/feed/'),
    # Publisher-specific subject feeds capture stories missed by front-page RSS.
    ('Lankadeepa Sports', 'https://www.lankadeepa.lk/rss/sport/6'),
    ('Lankadeepa World', 'https://www.lankadeepa.lk/rss/world_news/14'),
    ('Lankadeepa Video News', 'https://www.lankadeepa.lk/rss/videos/12'),
    ('Lankadeepa National', 'https://www.lankadeepa.lk/rss/news/48'),
    ('Neth News', 'https://www.nethnews.lk/feed/'),
    ('Lanka Truth Sinhala', 'https://lankatruth.com/si/?feed=rss2'),
    ('Lankadeepa Politics', 'https://www.lankadeepa.lk/rss/politics/13'),
    ('Neth Sports', 'https://www.nethnews.lk/sports/feed/'),
    ('Neth International', 'https://www.nethnews.lk/international-news/feed/'),
    ('Neth Politics', 'https://www.nethnews.lk/politics/feed/'),
    ('Siyatha Sports', 'https://siyathanews.lk/archives/category/sports-news/feed'),
    ('Siyatha Business', 'https://siyathanews.lk/archives/category/business-news/feed'),
    ('Siyatha World', 'https://siyathanews.lk/archives/category/world-news/feed'),
    ('Lanka Truth World', 'https://lankatruth.com/si/?feed=rss2&cat=3'),
    ('Lanka Truth Economy', 'https://lankatruth.com/si/?feed=rss2&cat=5'),
    ('Lanka Truth Sport', 'https://lankatruth.com/si/?feed=rss2&cat=6'),
]
STATE_FILE = Path('data/sri_lanka_delivery.json')
# Fresh news only; delayed schedules must not reintroduce yesterday's queue.
MAX_AGE = 12 * 3600
BACKLOG_AGE = 48 * 3600


def clean(text):
    text = BeautifulSoup(str(text or ''), 'html.parser').get_text(' ')
    return re.sub(r'\s+', ' ', text.replace('\xad', '')).strip()


def shorten(text, size):
    text = clean(text)
    return text if len(text) <= size else text[:size].rsplit(' ', 1)[0] + '…'


def complete_sentences(text, limit=1800):
    """Preserve complete reported sentences; discard cut-off RSS fragments."""
    text = clean(text)
    text = re.split(r'The post\b|මේ පිළිබඳ තවත් තොරතුරු පහතින්', text, maxsplit=1)[0].strip()
    text = re.sub(r'https?://\S+', '', text).strip()
    text = re.sub(r'(?:\.{3}|…)+\s*$', '', text).strip()
    sentences = []
    for match in re.finditer(r'[^.!?।\n]+[.!?।]+', text):
        sentence = match.group().strip()
        if len(' '.join(sentences + [sentence])) > limit:
            break
        sentences.append(sentence)
    return ' '.join(sentences)


def relevant_summary(title, body):
    """Reject unrelated feed descriptions, not just text truncation."""
    if not body or len(body) < 45:
        return False
    # Match meaningful Sinhala/Latin words; do not translate English names.
    words = lambda value: {
        w.casefold() for w in re.findall(r'[\u0D80-\u0DFF\w]+', value)
        if len(w) >= 5
    }
    excluded = {'ප්‍රදේශයේ', 'සම්බන්ධයෙන්', 'අදාල', 'අදාළ', 'පිළිබඳව',
                'පිළිබඳ', 'සඳහා', 'සිදුවූ', 'තිබෙනවා', 'තිබේ',
                'කරයි', 'කෙරේ', 'ලංකාවේ', 'ලංකා', 'පුවතක්'}
    keywords = words(title) - excluded
    if not keywords:
        return False
    return bool(keywords & words(body))


def publishable(article):
    """Fail closed for empty, unfinished, or mismatched news stories."""
    from editorial import brief_for
    reviewed = brief_for(article) if article.get('id') and article.get('link') else {}
    raw = reviewed.get('body_si', '') if reviewed else article.get('summary_si', '')
    text = complete_sentences(raw, 3500)
    return bool(text and (reviewed or relevant_summary(article['title_si'], text)))


def fingerprint(title):
    normalized = ''.join(c for c in unicodedata.normalize('NFC', title).lower()
                         if unicodedata.category(c)[0] in 'LMN')
    return hashlib.sha256(normalized.encode()).hexdigest()[:24]


def parse_feed(content, source, now):
    feed = feedparser.parse(content)
    articles = []
    for item in feed.entries[:100]:
        title, link = clean(item.get('title')), str(item.get('link') or '').strip()
        if not re.search('[\u0d80-\u0dff]', title) or not link.startswith('https://'):
            continue
        parsed = item.get('published_parsed') or item.get('updated_parsed')
        if parsed:
            import calendar
            try:
                published = calendar.timegm(parsed)
            except (ValueError, TypeError, OverflowError, IndexError):
                continue
        else:
            try:
                published = datetime.fromisoformat(item.get('published', '').replace('Z', '+00:00')).timestamp()
            except (ValueError, TypeError):
                continue
        if not 0 <= now - published <= MAX_AGE:
            continue
        # A short excerpt with attribution, never the full article or publisher photo.
        summary = complete_sentences(item.get('summary', ''), 1800)
        if fingerprint(summary) == fingerprint(title) or not relevant_summary(title, summary):
            summary = ''
        from rss_video import rss_video_urls
        video_urls = rss_video_urls(item)
        article = {'id': fingerprint(title), 'title_si': title,
                   'summary_si': summary, 'link': link, 'source': source,
                   'published': published}
        if video_urls:
            article['rss_video_urls'] = video_urls
        articles.append(article)
    return articles, len(feed.entries)


def collect(now):
    def fetch(pair):
        source, url = pair
        urls = [url]
        if url == 'https://www.nethnews.lk/feed/':
            urls.append('https://nethnews.lk/feed/')
        else:
            urls.append(url)
        for attempt, endpoint in enumerate(urls, 1):
            status = {'source': source, 'feed_url': endpoint, 'attempts': attempt, 'http': None}
            try:
                response = requests.get(endpoint, timeout=(5, 12), headers={
                    'User-Agent': 'SLNews247/1.0 (+https://slnews247live.blogspot.com/)',
                    'Accept': 'application/rss+xml, application/atom+xml, application/xml, text/xml'})
                status['http'] = response.status_code
                response.raise_for_status()
                articles, total = parse_feed(response.content, source, now)
                status.update(entries=total, fresh_sinhala=len(articles))
                if not total:
                    status['error'] = 'empty_or_invalid_feed'
                return articles, status
            except Exception as exc:
                status['error'] = type(exc).__name__
                if attempt == 2 or not (isinstance(exc, (requests.Timeout, requests.ConnectionError))
                                        or status['http'] in (502, 503, 504)):
                    return [], status
                time.sleep(1)
    articles, health = [], []
    with ThreadPoolExecutor(max_workers=10) as pool:
        for items, status in pool.map(fetch, SOURCES):
            articles.extend(items)
            health.append(status)
    # One-off, fact-checked urgent newsroom items (original summaries only).
    # Honor the same 12-hour freshness filter and existing delivery receipts.
    urgent_path = Path('data/urgent_news.json')
    if urgent_path.exists():
        try:
            for urgent in json.loads(urgent_path.read_text(encoding='utf-8')).get('stories', []):
                if (isinstance(urgent, dict) and urgent.get('id')
                        and urgent.get('title_si') and urgent.get('link', '').startswith('https://')
                        and isinstance(urgent.get('published'), (int, float))
                        and 0 <= now - urgent['published'] <= MAX_AGE):
                    articles.append(dict(urgent, urgent_reviewed=True))
        except (ValueError, OSError, TypeError, KeyError) as exc:
            print('Urgent newsroom source invalid:', type(exc).__name__)
    unique = {}
    for article in sorted(articles, key=lambda a: a['published'], reverse=True):
        unique.setdefault(article['id'], article)
    return ordered(unique.values()), health


def save(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE_FILE.with_suffix('.tmp')
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(STATE_FILE)


def caption(article):
    from zoneinfo import ZoneInfo
    stamp = datetime.fromtimestamp(article['published'], ZoneInfo('Asia/Colombo')).strftime('%Y-%m-%d %H:%M')
    title = re.sub(r'\s*\((?:VIDEO|වීඩියෝ)\)', '', article['title_si'], flags=re.I)
    title = title.removeprefix('විස්තරාත්මක පුවත | ')
    from editorial import brief_for
    reviewed = brief_for(article) if article.get('id') and article.get('link') else {}
    body = reviewed.get('body_si', '') if reviewed else article.get('summary_si', '')
    from newsroom_speech import neutral_news_copy
    body = complete_sentences(neutral_news_copy(body), 3500)
    attribution = ('\n\n📷 සංකේතාත්මක ඡායාරූපයක්: Dhanuja Menaka / Wikimedia Commons (CC0). '
                   'මෙය රුවන්පුර අධිවේගී මාර්ගයේ ඉදිකිරීම් ස්ථානය නොවේ.'
                   if article.get('illustrative_photo') == 'sri_lanka_expressway_cc0' else '')
    from media import video_credit
    video_attribution = video_credit(article) if article.get('licensed_footage') else ''
    video_notice = ('\n\n🎬 මෙය Sinhala narration සහ graphic animation සහිත පුවත් සාරාංශයකි. '
                    'සිද්ධියේ සත්‍ය වීඩියෝ දර්ශන නොවේ.'
                    if article.get('animated_bulletin') else '')
    from visual_news import topic_for
    question = {
        'economy': 'මේ වෙනස ඔබේ දෛනික ජීවිතයට බලපාන්නේ කොහොමද?',
        'transport': 'මේ ගැන ඔබේ ප්‍රදේශයේ තත්ත්වය කොහොමද?',
        'education': 'මේ ගැන ඔබේ අදහස මොකක්ද?',
        'sport': 'මේ දක්ෂතාව ගැන ඔබේ අදහස මොකක්ද?',
        'government': 'මේ තීරණය ගැන ඔබේ අදහස මොකක්ද?',
    }.get(topic_for(article), '')
    discussion = '\n\n' + question if question else ''
    return f"🇱🇰 {title}\n\n{body}{discussion}{attribution}{video_notice}{video_attribution}\n\n🕒 {stamp}\n━━━━━━━━━━━━\nSL NEWS 24/7\n\nSponsored: https://asiafilm.org/4/d3112ec57056454b827d46eab87de1df\n@highlight @tag"


def send_article_preview(platform, article):
    """Share the original article player/card; never copy its image bytes."""
    if os.getenv("EXTERNAL_NEWS_LINK_POSTS", "true").lower() != "true":
        return {"error": "external_link_posts_disabled"}
    from urllib.parse import urlsplit
    link = article.get('link', '')
    if urlsplit(link).scheme != 'https' or not urlsplit(link).hostname:
        return {'error': 'invalid_article_url'}
    message = caption(article)
    if platform == 'telegram':
        token, chat = os.getenv('TG_TOKEN'), os.getenv('TG_CHAT_ID')
        if not token or not chat:
            return {'error': 'missing_credentials'}
        # Telegram text messages have a 4096-character limit.
        if len(message + '\n\n' + link) > 4096:
            return {'error': 'article_preview_text_too_long'}
        response = requests.post(
            f'https://api.telegram.org/bot{token}/sendMessage',
            json={'chat_id': chat, 'text': message + '\n\n' + link,
                  'link_preview_options': {'is_disabled': False}},
            timeout=(5, 45))
        data = response.json()
        if response.ok and data.get('ok'):
            return {'id': str(data['result']['message_id']),
                    'format': 'publisher_article_preview'}
    elif platform == 'facebook':
        page, token = os.getenv('FB_PAGE_ID'), os.getenv('FB_PAGE_TOKEN')
        if not page or not token:
            return {'error': 'missing_credentials'}
        from facebook import with_follow_links
        response = requests.post(
            f'https://graph.facebook.com/v22.0/{page}/feed',
            data={'access_token': token, 'message': with_follow_links(message), 'link': link},
            timeout=(5, 60))
        data = response.json()
        if response.ok and data.get('id'):
            return {'id': str(data['id']), 'format': 'publisher_article_preview'}
    else:
        return {'error': 'unsupported_destination'}
    return {'error': 'api_rejected', 'http': response.status_code}


def send_text(platform, article):
    if not article.get('sample') and not publishable(article):
        return {'error': 'missing_or_unrelated_story_details'}
    from pathlib import Path
    if article.get('sample'):
        return {'error': 'sample_posts_disabled'}
    from image import news_card
    try:
        from real_photo import select_real_photo
        photo_path, image_kind, credit = select_real_photo(article)
    except Exception as exc:
        print('Photo lookup unavailable:', type(exc).__name__)
        photo_path, image_kind, credit = None, None, None
    from event_media_policy import required, EXACT_KINDS
    if required() and (not photo_path or image_kind not in EXACT_KINDS):
        return {'error':'exact_event_photo_required'}
    if os.getenv('NEWS_REQUIRE_REAL_MEDIA', 'false').lower() == 'true':
        if not photo_path or image_kind not in ('verified_event_photo', 'verified_event_video_frame', 'licensed_article_photo', 'verified_named_subject_photo'):
            photo_path, image_kind, credit = None, None, None
    try:
        if photo_path and image_kind in ('verified_event_photo', 'licensed_subject_photo',
                                         'verified_event_video_frame'):
            image_path = news_card(article, image_path=photo_path, illustrative=(image_kind == 'licensed_subject_photo'))
        elif photo_path and credit and image_kind in (
                'verified_institution_photo', 'verified_education_context_photo', 'verified_named_subject_photo', 'licensed_article_photo', 'licensed_subject_stock'):
            image_path = news_card(article, image_path=photo_path, illustrative=False,
                                   photo_label=credit['label_si'])
        else:
            image_kind, credit = 'branded_news_graphic', None
            image_path = news_card(article, graphic_fallback=True)
        if not image_path or not Path(image_path).is_file() or Path(image_path).stat().st_size < 1000:
            return {'error': 'news_card_failed'}
    except (OSError, ValueError) as exc:
        print('News card unavailable:', type(exc).__name__)
        return {'error': 'news_card_failed'}
    message = caption(article)
    required_credit = ''
    if image_kind == 'verified_event_photo':
        from story_reels import _approved_asset_attribution
        required_credit = _approved_asset_attribution(article, 'photo')
        message += required_credit
    if image_kind == 'verified_event_video_frame':
        from media import video_credit
        required_credit = video_credit(article)
        message += required_credit
    if image_kind in ('verified_institution_photo', 'verified_education_context_photo', 'verified_named_subject_photo', 'licensed_article_photo', 'licensed_subject_stock') and credit:
        # Legally mandatory CC BY/CC BY-SA credit is part of the post, not
        # news-source boilerplate. Never hide required copyright terms.
        required_credit = ('\n\n📷 ' + credit['creator'] + ' / ' + credit['license']
                           + ' (crop/resize)\n' + credit['source']
                           + '\n' + credit['license_url'])
        if image_kind == 'licensed_subject_stock':
            provider = credit.get('provider', 'Pexels')
            required_credit = required_credit.replace('📷 ', '📷 ' + provider + ' context: ', 1)
        message += required_credit
    # Retain the exact licence text with this original asset for cross-posting.
    if Path(image_path).is_file():
        try:
            Path(str(image_path) + '.attribution.json').write_text(
                json.dumps({'article_id': article['id'], 'attribution': required_credit},
                           ensure_ascii=False), encoding='utf-8')
        except OSError:
            pass
    if platform == 'telegram' and len(message) > 1024:
        # Telegram caps photo captions; keep the full license credit and a
        # factual headline, shortening only ancillary story details.
        short = '🇱🇰 ' + article['title_si'] + '\n\n'
        available = 1024 - len(short + required_credit + '\n\nSL NEWS 24/7')
        from editorial import brief_for
        reviewed = brief_for(article)
        caption_body = reviewed.get('body_si', '') if reviewed else article.get('summary_si', '')
        sentences = __import__('re').split(r'(?<=[.!?।])\s+', complete_sentences(caption_body, 3500))
        facts = []
        for sentence in sentences:
            sentence = sentence.strip()
            if (sentence.endswith(('.', '!', '?', '।'))
                    and len(' '.join(facts + [sentence])) <= available):
                facts.append(sentence)
            else:
                break
        message = short + (' '.join(facts) + '\n\n' if facts else '') + 'SL NEWS 24/7' + required_credit
        if len(message) > 1024:
            return {'error': 'required_media_credit_exceeds_caption_limit'}
    if platform == 'telegram':
        token, chat = os.getenv('TG_TOKEN'), os.getenv('TG_CHAT_ID')
        if not token or not chat:
            return {'error': 'missing_credentials'}
        with open(image_path, 'rb') as photo:
            response = requests.post(f'https://api.telegram.org/bot{token}/sendPhoto',
                                     data={'chat_id': chat, 'caption': message},
                                     files={'photo': photo}, timeout=(5, 45))
        data = response.json()
        if response.ok and data.get('ok'):
            return {'id': str(data['result']['message_id']), 'format': image_kind}
    else:
        page, token = os.getenv('FB_PAGE_ID'), os.getenv('FB_PAGE_TOKEN')
        if not page or not token:
            return {'error': 'missing_credentials'}
        from facebook import with_follow_links
        with open(image_path, 'rb') as photo:
            response = requests.post(f'https://graph.facebook.com/v22.0/{page}/photos',
                                     data={'access_token': token, 'caption': with_follow_links(message)},
                                     files={'source': photo}, timeout=(5, 60))
        data = response.json()
        if response.ok and data.get('id'):
            return {'id': str(data.get('post_id') or data['id']), 'format': image_kind}
    return {'error': 'api_rejected', 'http': response.status_code,
            'code': data.get('error', {}).get('code')}


def deliver(state, articles, now, preview=False, sender=send_text):
    results = {name: {'sent': 0, 'failed': 0, 'uncertain': 0, 'awaiting_event_photo': 0} for name in ('telegram', 'facebook')}
    records = state.setdefault('stories', {})
    limit = max(1, min(60, int(os.getenv('MAX_NEWS_PER_RUN', '30'))))
    selected = []
    strict_media = os.getenv('NEWS_REQUIRE_REAL_MEDIA', 'false').lower() == 'true'
    scan_limit = max(limit, min(12, limit * 4)) if strict_media else limit
    priority = os.getenv('SLNEWS_PRIORITY_NEWS','false').lower() == 'true'
    sequence = ordered(articles) if priority else (sorted(articles, key=lambda a:a.get('published',0)) if os.getenv('NEWS_ALLOW_FACTUAL_GRAPHICS','false').lower()=='true' else articles)
    for article in sequence:
        if not publishable(article):
            continue
        record = records.setdefault(article['id'], {'article': article, 'receipts': {}})
        if all(name in record['receipts'] or record.get('uncertain', {}).get(name) for name in results):
            continue
        selected.append(article)
        if len(selected) >= scan_limit:
            break
    attempted = []
    for article in selected:
        if strict_media and all(results[n]['sent'] >= limit for n in results):
            break
        attempted.append(article)
        record = records[article['id']]
        for name in results:
            if strict_media and results[name]['sent'] >= limit:
                continue
            if name in record['receipts']:
                continue
            if preview:
                continue
            # Persist intent before request. Lost responses require inspection, not blind retry.
            if record.setdefault('uncertain', {}).get(name):
                results[name]['uncertain'] += 1
                continue
            record['uncertain'][name] = True
            save(state)
            try:
                result = sender(name, article)
            except Exception as exc:
                results[name]['uncertain'] += 1
                print(name, 'unconfirmed request:', type(exc).__name__)
                continue
            if result.get('id'):
                record['receipts'][name] = {'id': result['id'], 'at': now, 'format': result.get('format', 'text')}
                record['uncertain'].pop(name, None)
                results[name]['sent'] += 1
            elif result.get('error') == 'exact_event_photo_required':
                # Lack of a licensed photograph is an editorial hold, not an
                # API outage. Keep the story eligible for the next scan.
                record['uncertain'].pop(name, None)
                results[name]['awaiting_event_photo'] += 1
                record['photo_review'] = {'status': 'awaiting_exact_event_photo',
                                          'at': now}
            else:
                record['uncertain'].pop(name, None)
                results[name]['failed'] += 1
                record.setdefault('errors', {})[name] = result
            save(state)
    return results, attempted


def maybe_animated_bulletin(state, articles, now, preview):
    """One clearly labelled, original moving Sinhala bulletin per 15 minutes.

    Source footage is never fabricated. Video delivery is checkpointed before
    external requests, so lost responses do not cause duplicate uploads.
    """
    if os.getenv('VIDEO_BULLETINS_ENABLED', 'true').lower() != 'true':
        return 'animated_bulletins_disabled'
    if not preview and now - state.get('last_bulletin_at', 0) < 900:
        return 'waiting_for_15_minute_bulletin_interval'
    history = state.setdefault('bulletins', {})
    from animated_bulletin import render_bulletin, narration_for
    # Skip a headline whose long/empty excerpt cannot be narrated completely.
    # Try the next eligible story, rather than failing the entire news video scan.
    candidate, path, failed = None, None, 0
    for article in articles:
        if (article['id'] in history
                # An older publisher-link receipt must not prevent a new
                # original Sinhala video for the same news story.
                or not publishable(article)
                or (not preview and not all(
                    dest in state.get('stories', {}).get(article['id'], {}).get('receipts', {})
                    for dest in ('telegram', 'facebook')))):
            continue
        if len(article.get('title_si','')) > 140:
            continue
        try:
            narration_for(article)
        except ValueError:
            continue
        try:
            path = render_bulletin(article)
            candidate = article
            break
        except ValueError as exc:
            failed += 1
            print('Bulletin skipped unsuitable article:', str(exc)[:150])
            if failed >= 12:
                break
        except Exception as exc:
            print('Animated bulletin unavailable:', type(exc).__name__, str(exc)[:150])
            return 'animated_bulletin_failed_' + type(exc).__name__
    if not candidate:
        return 'no_renderable_news_bulletin_candidate'
    if preview:
        return 'preview_animated_bulletin_created'
    # Store intent before an external API upload to avoid blind duplicates.
    history[candidate['id']] = {'at': now, 'status': 'started', 'destinations': {}}
    state['last_bulletin_at'] = now
    save(state)
    from telegram import upload_news as send_telegram
    from facebook import upload_news as send_facebook
    for platform, upload in (('telegram', send_telegram), ('facebook', send_facebook)):
        history[candidate['id']]['destinations'][platform] = 'unconfirmed'
        save(state)
        try:
            ok = upload(path, dict(candidate, animated_bulletin=True))
        except Exception as exc:
            print('Bulletin upload exception:', platform, type(exc).__name__)
            ok = False
        history[candidate['id']]['destinations'][platform] = (
            'accepted' if ok else 'unconfirmed_or_failed')
        save(state)
    destinations = history[candidate['id']]['destinations']
    history[candidate['id']]['status'] = (
        'delivered' if all(value == 'accepted' for value in destinations.values())
        else 'delivery_needs_review')
    save(state)
    return {'format': 'animated_news_bulletin_not_event_footage',
            'article_id': candidate['id'],
            'status': history[candidate['id']]['status'],
            'destinations': destinations}


def fallback_video(state, articles, now, preview):
    # A publisher video link does not count as our own uploaded bulletin.
    # Attempt both distinct formats, on different stories, with checkpoints.
    # Owner preference: deliver self-narrated SL NEWS bulletins, not links
    # promoting other broadcasters. Keep original source references internal.
    # External footage cannot be copied without verified rights.
    linked = ('official_video_links_disabled'
              if os.getenv('SHARE_OFFICIAL_VIDEO_LINKS', 'false').lower() != 'true'
              else share_official_video(state, articles, now, preview))
    bulletin = maybe_animated_bulletin(state, articles, now, preview)
    if isinstance(linked, str) and linked == 'skipped_no_verified_event_video_or_official_link':
        return bulletin
    if linked == 'official_video_links_disabled':
        return bulletin
    if isinstance(bulletin, str) and bulletin in (
            'no_new_verified_story_for_bulletin',
            'waiting_for_15_minute_bulletin_interval',
            'animated_bulletins_disabled'):
        return linked
    return {'official_source_video': linked, 'original_animated_bulletin': bulletin}


def maybe_video(state, articles, now, preview):
    if not articles:
        return 'no_fresh_story'
    if not preview and now - state.get('last_video_at', 0) < 900 and state.get('video_style') == 'real-footage-v1':
        return fallback_video(state, articles, now, preview)
    recent = state.setdefault('videos', {})
    candidate = next((a for a in articles if a['id'] not in recent), None)
    if not candidate:
        return fallback_video(state, articles, now, preview)
    from media import choose_video
    from editorial import brief_for
    candidate = None
    footage = None
    for article in articles:
        if article['id'] in recent:
            continue
        if not brief_for(article):
            continue
        try:
            footage = choose_video(article)
        except Exception as exc:
            print('Licensed footage unavailable for article:', article['id'], type(exc).__name__)
            continue
        if footage:
            candidate = article
            break
    if not candidate:
        return fallback_video(state, articles, now, preview)
    from video import create_footage_video
    video = 'output/news.mp4'
    from voice import create_voice
    brief = brief_for(candidate)
    audio = 'output/news_narration.mp3'
    Path(audio).unlink(missing_ok=True)
    if not create_voice(brief['body_si'], audio):
        print('Licensed-footage voice unavailable; falling back to original bulletin')
        return fallback_video(state, articles, now, preview)
    # Ad intervals are explicit newsroom-reviewed cuts for licensed footage only.
    # Never hide or replace the source watermark/required attribution.
    registry_path = Path('data/verified_event_media.json')
    registry = json.loads(registry_path.read_text(encoding='utf-8')) if registry_path.exists() else {}
    clip_record = registry.get(candidate['id'], {}).get('video', {})
    # Automatically locate potential ad breaks for a newsroom review report.
    # Detection must not silently remove genuine footage.
    try:
        from ad_detector import detect_ad_candidates
        detect_ad_candidates(footage, 'output/ad_review_' + candidate['id'] + '.json')
    except Exception as exc:
        print('Ad analysis unavailable:', type(exc).__name__)
    if (clip_record.get('ad_segments_reviewed') is True
            and clip_record.get('ad_segments')):
        from video import trim_reviewed_ad_segments
        trimmed = 'output/reviewed_event_footage.mp4'
        footage = trim_reviewed_ad_segments(
            footage, trimmed, clip_record['ad_segments'], reviewed=True)
    try:
        create_footage_video(footage, candidate['title_si'], candidate['summary_si'], video, audio_path=audio)
    except Exception as exc:
        print('Licensed-footage editing unavailable; falling back to original bulletin:', type(exc).__name__)
        return fallback_video(state, articles, now, preview)
    if preview:
        return 'preview_created'
    # Prevent duplicate automatic uploads after an ambiguous video request.
    recent[candidate['id']] = {'status': 'started', 'at': now, 'destinations': {}}
    state['video_style'] = 'real-footage-v1'
    state['last_video_at'] = now
    save(state)
    from telegram import upload_news as telegram
    from facebook import upload_news as facebook
    from tiktok import upload_news as tiktok
    publishers = [('telegram', telegram), ('facebook', facebook)]
    if os.getenv('TIKTOK_ENABLED', 'false').lower() == 'true':
        publishers.append(('tiktok', tiktok))
    for name, publish in publishers:
        # Record intent before the request. An ambiguous API response must
        # not cause a blind retry and duplicate real-event footage.
        recent[candidate['id']]['destinations'][name] = 'unconfirmed'
        save(state)
        try:
            ok = publish(video, dict(candidate, licensed_footage=True))
        except Exception as exc:
            print('Licensed video upload unconfirmed:', name, type(exc).__name__)
            ok = False
        recent[candidate['id']]['destinations'][name] = 'accepted' if ok else 'unconfirmed_or_failed'
        save(state)
    receipts = recent[candidate['id']]['destinations']
    recent[candidate['id']]['status'] = (
        'delivered' if all(value == 'accepted' for value in receipts.values())
        else 'delivery_needs_review')
    save(state)
    return {'format': 'licensed_event_footage', **recent[candidate['id']]}


def send_official_video_link(platform, article, url):
    """Send a real publisher video link with preview; never upload its footage."""
    from publisher_videos import youtube_watch
    verified_url = youtube_watch(url)
    if not verified_url:
        return {'error': 'invalid_official_video_url'}
    message = caption(article) + '\n\n🎥 මුල් පුවත් වීඩියෝව: ' + verified_url
    if platform == 'telegram':
        token, chat = os.getenv('TG_TOKEN'), os.getenv('TG_CHAT_ID')
        if not token or not chat:
            return {'error': 'missing_credentials'}
        response = requests.post(
            f'https://api.telegram.org/bot{token}/sendMessage',
            json={'chat_id': chat, 'text': message,
                  'link_preview_options': {'is_disabled': False}}, timeout=(5, 30))
        data = response.json()
        if response.ok and data.get('ok'):
            return {'id': str(data['result']['message_id']), 'format': 'official_video_link'}
    elif platform == 'facebook':
        page, token = os.getenv('FB_PAGE_ID'), os.getenv('FB_PAGE_TOKEN')
        if not page or not token:
            return {'error': 'missing_credentials'}
        from facebook import with_follow_links
        response = requests.post(
            f'https://graph.facebook.com/v22.0/{page}/feed',
            data={'access_token': token, 'message': with_follow_links(message), 'link': verified_url},
            timeout=(5, 45))
        data = response.json()
        if response.ok and data.get('id'):
            return {'id': str(data['id']), 'format': 'official_video_link'}
    else:
        return {'error': 'unsupported_destination'}
    return {'error': 'api_rejected', 'http': response.status_code}


def share_official_video(state, articles, now, preview):
    """Share only a verified exact-article original publisher player URL."""
    if os.getenv("EXTERNAL_NEWS_LINK_POSTS", "true").lower() != "true":
        return "disabled_owner_requires_native_posts"
    from editorial import official_video_for
    history = state.setdefault('official_video_links', {})
    checks = 0
    for article in articles:
        existing = history.get(article['id'], {}).get('destinations', {})
        if all(name in existing for name in ('telegram', 'facebook')):
            continue
        url = official_video_for(article)
        if not url and checks < 3 and re.search(r'video|වීඩියෝ', article['title_si'], re.I):
            from publisher_videos import discover_video
            checks += 1
            url = discover_video(article)
        if not url:
            continue
        record = history.setdefault(article['id'], {'url': url, 'destinations': {}})
        if all(name in record['destinations'] for name in ('telegram', 'facebook')):
            continue
        if preview:
            return {'format': 'official_video_link', 'url': url, 'preview': True}
        linked = dict(article, official_video_url=url)
        for name in ('telegram', 'facebook'):
            if name in record['destinations']:
                continue
            # Persist intent: a lost response must not trigger blind duplicate sharing.
            record['destinations'][name] = {'status': 'unconfirmed'}
            save(state)
            try:
                result = send_official_video_link(name, linked, url)
            except Exception:
                result = {'error': 'unconfirmed_request'}
            record['destinations'][name] = result
            save(state)
        return {'format': 'official_video_link', 'url': url, 'destinations': record['destinations']}
    return 'skipped_no_verified_event_video_or_official_link'


def share_editorial_update(state, articles, now, preview):
    from editorial import brief_for
    history = state.setdefault('editorial_updates', {})
    for article in articles:
        brief = brief_for(article)
        if not brief or article['id'] in history:
            continue
        if preview:
            return 'preview_only'
        report = history.setdefault(article['id'], {})
        detailed = dict(article, title_si='විස්තරාත්මක පුවත | ' + article['title_si'], summary_si=brief['body_si'])
        for name in ('telegram', 'facebook'):
            report[name] = {'status': 'unconfirmed'}
            save(state)
            try:
                report[name] = send_text(name, detailed)
            except Exception:
                report[name] = {'error': 'unconfirmed_request'}
            save(state)
        return report
    return 'no_new_reviewed_brief'


def reconcile_stories(state, articles, now):
    """Keep recent delivery evidence even when an earlier article shares a title."""
    stories = state.setdefault('stories', {})
    for article in articles:
        old = stories.get(article['id'], {})
        prior = old.get('article') or {}
        if (article.get('source') != OFFICIAL_WEATHER_SOURCE or not prior
                or prior.get('link') == article.get('link') or old.get('uncertain')):
            continue
        # CAP warnings reuse their Sinhala headline. An earlier title-only
        # receipt issued after this warning may already cover it. In that
        # case retain the original key and do not replay the alert.
        receipts = [r.get('at', 0) for name in ('receipts', 'receipt_conflicts')
                    for r in (old.get(name) or {}).values() if isinstance(r, dict)]
        if article['published'] > max([prior.get('published', 0)] + receipts):
            article['id'] = fingerprint(OFFICIAL_WEATHER_SOURCE + article['link'])
    active = {a['id'] for a in articles}
    state['stories'] = {
        key: record for key, record in stories.items()
        if key in active or record.get('uncertain')
        or now - record['article']['published'] < 7 * 86400
        or any(now - r.get('at', 0) < 7 * 86400
               for r in (record.get('receipts') or {}).values() if isinstance(r, dict))
    }


def route_tiktok(state, articles, now, preview, report):
    # Native Content Posting API draft mode is handled above by
    # slnews_tiktok.process_tiktok_queue. Do not also send the same story
    # through legacy vidIQ/Buffer integrations.
    native_mode = os.getenv('SLNEWS_TIKTOK_MODE', 'off').lower()
    if native_mode in ('draft', 'direct'):
        report['tiktok_direct'] = {
            'status': 'handled_by_native_tiktok_api',
            'sent': 0, 'submitted': 0, 'pending': 0, 'errors': []
        }
        report['tiktok_buffer'] = {
            'status': 'standby_native_api_mode',
            'sent': 0, 'submitted': 0, 'errors': []
        }
        return
    # The same production run sends the same original media to Public TikTok.
    # This has no separate schedule and never delivers to the creator's inbox.
    use_vidiq = os.getenv('SLNEWS_TIKTOK_PROVIDER', 'buffer') == 'vidiq'
    try:
        from vidiq_tiktok_bridge import publish_tiktok
        tiktok_articles = {a['id']: a for a in articles}
        for item in state.get('reels', {}).values():
            a = item.get('article', {})
            if a.get('id'):
                tiktok_articles.setdefault(a['id'], a)
        if use_vidiq:
            # Only Telegram-confirmed media may enter the mirror.
            tiktok_articles = {
                ident: item['article'] for ident, item in state.get('reels', {}).items()
                if (item.get('article') or {}).get('id') == ident
                and item.get('destinations', {}).get('telegram') == 'accepted'
            }
            for ident, record in state.get('stories', {}).items():
                receipt = record.get('receipts', {}).get('telegram') or {}
                article = record.get('article') or {}
                if (receipt.get('id') and article.get('id') == ident
                        and 0 <= now - receipt.get('at', 0) <= 43200):
                    tiktok_articles.setdefault(ident, article)
        report['tiktok_direct'] = publish_tiktok(
            state, list(tiktok_articles.values()), now, preview=preview, save=save,
            max_items=12 if use_vidiq else 3)
    except Exception as exc:
        report['tiktok_direct'] = {'status': 'integration_error', 'error': type(exc).__name__}
    # Fall back only before any vidIQ submission. Both routes consult each
    # other's delivery journals. Buffer enforces its own retry deadline.
    direct = report['tiktok_direct']
    disconnected = (direct.get('status') == 'connection_required'
                    and not direct.get('sent') and not direct.get('pending'))
    if use_vidiq and not disconnected:
        report['tiktok_buffer'] = dict(status='standby', sent=0, submitted=0, errors=[])
        return
    try:
        from slnews_buffer import publish_buffer
        report['tiktok_buffer'] = publish_buffer(state, time.time(), preview=preview, save=save)
    except Exception as exc:
        report['tiktok_buffer'] = {'status': 'integration_error', 'error': type(exc).__name__}


def main():
    # Real media first, but never hold verified news solely for missing images.
    from event_media_policy import required
    if required():
        os.environ['NEWS_ALLOW_FACTUAL_GRAPHICS']='false'
    else:
        os.environ.setdefault('NEWS_ALLOW_FACTUAL_GRAPHICS', 'true')
    now = time.time()
    preview = os.getenv('PREVIEW_ONLY', 'false').lower() == 'true'
    Path('output').mkdir(exist_ok=True)
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
    from real_photo import bind_photo_history
    bind_photo_history(state)

    # No demo/sample posts: only verified real stories with reviewed photos.
    articles, health = collect(now)
    reconcile_stories(state, articles, now)
    known = {a['id']: a for a in articles}
    for record in state.get('stories', {}).values():
        article = record.get('article') or {}
        if (article.get('id') and still_eligible(article,now,MAX_AGE,BACKLOG_AGE)
                and publishable(article)):
            known.setdefault(article['id'], article)
    articles = list(known.values())
    for article in articles:
        if publishable(article):
            state.setdefault('stories', {}).setdefault(article['id'], {'article': article, 'receipts': {}})
    state['videos'] = {key: val for key, val in state.get('videos', {}).items()
                       if now - val['at'] < 7 * 24 * 3600}
    report = {'preview': preview, 'feeds': health, 'fresh_unique_articles': len(articles),
              'configured_feeds': len(SOURCES),
              'working_feeds': sum(bool(h.get('entries')) for h in health),
              'failed_feeds': [h['source'] for h in health if not h.get('entries')],
              'publishable_articles': sum(publishable(a) for a in articles),
              'tiktok': 'enabled' if os.getenv('TIKTOK_ENABLED', 'false').lower() == 'true' else 'blocked_authorization_required'}
    # Find actual incident video links for permission review, without copying
    # broadcaster footage or treating a public URL as a reuse license.
    try:
        from footage_discovery import discover_candidates
        report['footage_discovery'] = discover_candidates(articles)
    except Exception as exc:
        report['footage_discovery'] = {'status': 'unavailable', 'error': type(exc).__name__}
    delivery, selected = deliver(state, articles, now, preview)
    report['quality_gate_skipped'] = sum(not publishable(article) for article in articles)
    report['delivery'] = delivery
    report['editorial_update'] = share_editorial_update(state, articles, now, preview)
    Path('output/stories.json').write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        # One branded reel per story replaces the old periodic bulletin
        # when the new production feature is enabled. Avoid posting two
        # near-identical videos about the same news on both accounts.
        if os.getenv('STORY_REELS_ENABLED', 'false').lower() == 'true':
            report['video'] = 'per_story_reels_enabled'
        else:
            report['video'] = maybe_video(state, articles, now, preview)
    except Exception as exc:
        report['video'] = 'failed: ' + type(exc).__name__
    # Separate persistent per-story reels. Unlike the periodic bulletin,
    # this queue eventually attempts every already-published verified story.
    try:
        from story_reels import publish_reels
        report['reels'] = publish_reels(state, articles, now, preview)
    except Exception as exc:
        report['reels'] = {'error': type(exc).__name__}
        print('Story reel pipeline:', type(exc).__name__, str(exc)[:120])
    # Publisher players remain available even when original branded reels are enabled.
    # Share only stories with factual details and confirmed primary delivery.
    try:
        link_candidates = [a for a in articles if publishable(a) and
                           (preview or all(p in state.get('stories', {}).get(a['id'], {}).get('receipts', {})
                                           for p in ('telegram', 'facebook')))]
        report['official_video_link'] = share_official_video(
            state, link_candidates, now, preview)
    except Exception as exc:
        report['official_video_link'] = {'status': 'unavailable',
                                         'error': type(exc).__name__}
    # TikTok uses the SAME factual Sinhala video renderer and delivery state.
    # Dedicated SL News account credentials prevent a trading-channel token
    # being mistakenly used. Disabled/unapproved modes do not call TikTok.
    try:
        from slnews_tiktok import process_tiktok_queue
        report['tiktok_delivery'] = process_tiktok_queue(
            state, now, preview=preview, save=save)
    except Exception as exc:
        report['tiktok_delivery'] = {'status': 'integration_error',
                                     'error': type(exc).__name__}
        print('TikTok integration:', type(exc).__name__)
    if not preview and os.getenv('SLNEWS_WEATHER_ENABLED','false') == 'true':
        try:
            from scripts.weather_bulletin import publish_scheduled
            report['weather'] = publish_scheduled(state, now, save)
        except Exception as exc:
            report['weather'] = {'status':'failed','error':type(exc).__name__}
    route_tiktok(state, articles, now, preview, report)
    if os.getenv('SLNEWS_TIKTOK_PROVIDER', 'buffer') == 'vidiq':
        direct = report['tiktok_direct']
        report['tiktok'] = direct.get('status', 'unknown')
    try:
        from slnews_youtube_direct import publish_news_youtube
        report['youtube_shorts'] = publish_news_youtube(state, now, preview=preview, save=save)
    except Exception as exc:
        report['youtube_shorts'] = {'status': 'integration_error', 'error': type(exc).__name__}
    report['unconfirmed_headline_requests'] = sum(len(r.get('uncertain', {})) for r in state.get('stories', {}).values())
    # Report independent video results, not just a green workflow status.
    video_result = report['video']
    animated = (video_result.get('original_animated_bulletin', video_result)
                if isinstance(video_result, dict) else video_result)
    report['original_video_upload_ok'] = (
        isinstance(animated, dict)
        and animated.get('format') == 'animated_news_bulletin_not_event_footage'
        and all(v == 'accepted' for v in animated.get('destinations', {}).values())
        and len(animated.get('destinations', {})) == 2
    )
    report['selected_titles'] = [a['title_si'] for a in selected]
    # Explicit publishing diagnostics, so a green CI badge is not confused
    # with evidence that fresh posts or original video were actually sent.
    report['publishing_status'] = {
        'new_posts': {dest: delivery[dest]['sent'] for dest in ('telegram','facebook')},
        'new_real_photo_posts': {dest: sum(1 for r in state['stories'].values()
            if r.get('receipts', {}).get(dest, {}).get('at') == now
            and r['receipts'][dest].get('format') in ('verified_event_photo', 'licensed_subject_photo', 'verified_event_video_frame', 'verified_institution_photo', 'verified_education_context_photo', 'verified_named_subject_photo', 'licensed_article_photo', 'licensed_subject_stock'))
            for dest in ('telegram', 'facebook')},
        'new_graphic_posts': {dest: sum(1 for r in state['stories'].values()
            if r.get('receipts', {}).get(dest, {}).get('at') == now
            and r['receipts'][dest].get('format') == 'branded_news_graphic') for dest in ('telegram', 'facebook')},
        'awaiting_exact_event_photo': {dest: delivery[dest]['awaiting_event_photo']
                                       for dest in ('telegram', 'facebook')},
        'fresh_publishable_found': report['publishable_articles'],
        'not_new_or_already_delivered': max(0, report['publishable_articles'] - len(selected)),
        'video_result': report['video'],
        'story_reels': report.get('reels'),
        'tiktok_news': report.get('tiktok_delivery'),
        'tiktok_direct': report.get('tiktok_direct'),
        'next_video_minimum_interval_minutes': 15,
        'note': 'Scheduled GitHub Actions are best effort, not a 5-minute SLA.',
    }

    if not preview:
        Path('data/source_health.json').write_text(json.dumps({'checked_at': now, 'configured_feeds': len(SOURCES), 'sources': health}, ensure_ascii=False, indent=2), encoding='utf-8')
        state['last_scan_at'] = now
        save(state)
    Path('output/delivery_report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as handle:
            handle.write('## Sri Lanka news results\n```json\n' + json.dumps(report, ensure_ascii=False, indent=2) + '\n```\n')
    if not any(h.get('entries', 0) for h in health):
        raise RuntimeError('All RSS sources unavailable')
    licensed_video_failed = (
        isinstance(video_result, dict)
        and video_result.get('format') == 'licensed_event_footage'
        and video_result.get('status') != 'delivered'
    )
    video_issue = (
        licensed_video_failed
        or isinstance(animated, str) and animated.startswith(('failed:', 'animated_bulletin_failed_'))
        or isinstance(animated, dict)
        and animated.get('format') == 'animated_news_bulletin_not_event_footage'
        and not report['original_video_upload_ok']
    )
    if (report['unconfirmed_headline_requests']
            or any(v['failed'] or v['uncertain'] for v in delivery.values())
            or video_issue
            or (isinstance(report.get('reels'), dict)
                and (report['reels'].get('error')
                     or report['reels'].get('failed_or_uncertain', 0)))):
        raise RuntimeError('News delivery or original bulletin upload needs inspection')


if __name__ == '__main__':
    main()


