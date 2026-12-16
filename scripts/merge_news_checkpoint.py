"""Merge scheduled-run delivery receipts with current remote GitHub state.

A different writer can update delivery records while the news job is running.
Never overwrite newer remote receipts or blindly repost unknown deliveries.
"""
import json
import sys
from pathlib import Path


def read(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def merge_state(remote, local):
    result = dict(remote)
    result['last_scan_at'] = max(remote.get('last_scan_at', 0), local.get('last_scan_at', 0))
    stories = dict(remote.get('stories', {}))
    for key, record in local.get('stories', {}).items():
        if key not in stories:
            stories[key] = record
            continue
        old = dict(stories[key])
        receipts = dict(old.get('receipts') or {})
        for platform, receipt in (record.get('receipts') or {}).items():
            if not receipts.get(platform, {}).get('id'):
                receipts[platform] = receipt
            elif receipt.get('id') and receipts[platform]['id'] != receipt['id']:
                old.setdefault('receipt_conflicts', {})[platform] = receipt
        uncertain = dict(old.get('uncertain') or {})
        uncertain.update(record.get('uncertain') or {})
        for destination in receipts:
            uncertain.pop(destination, None)
        old['receipts'] = receipts
        old['uncertain'] = uncertain
        old.setdefault('article', record.get('article'))
        # A rights-review hold must survive merging against the latest main
        # branch; without this, the queue disappears at the end of every scan.
        hold = record.get('photo_review')
        if hold and hold.get('at', 0) >= (old.get('photo_review') or {}).get('at', 0):
            old['photo_review'] = hold
        if 'telegram' in receipts and 'facebook' in receipts:
            old.pop('photo_review', None)
        stories[key] = old
    result['stories'] = stories
    # Existing ownership wins over stale concurrent scans; retain all hashes.
    result['event_photo_owners'] = {**(local.get('event_photo_owners') or {}),
                                    **(remote.get('event_photo_owners') or {})}
    # Preserve all non-headline production journals as well. Formerly only
    # 'stories' survived this merge, silently dropping video cooldowns,
    # official-video-link receipts and editorial history every run.
    for key in ('videos', 'bulletins', 'reels', 'official_video_links', 'editorial_updates', 'blogger_posts'):
        merged = dict(remote.get(key) or {})
        for article_id, local_entry in (local.get(key) or {}).items():
            if article_id not in merged:
                merged[article_id] = local_entry
                continue
            older = merged[article_id]
            if isinstance(older, dict) and isinstance(local_entry, dict):
                if key == 'blogger_posts' and older.get('id'):
                    continue
                updated = {**older, **local_entry}
                if key == 'reels' and older.get('status') in ('delivered', 'delivered_earlier', 'delivery_needs_review') and local_entry.get('status') in ('queued', 'render_failed'):
                    updated = dict(older)
                if 'destinations' in older or 'destinations' in local_entry:
                    destinations = dict(older.get('destinations') or {})
                    for platform, incoming in (local_entry.get('destinations') or {}).items():
                        previous = destinations.get(platform)
                        # A stale worker must never overwrite a confirmed
                        # delivery with an unconfirmed/failed request.
                        successful = lambda value: (
                            value is True or value == 'accepted'
                            or isinstance(value, dict) and bool(value.get('id'))
                        )
                        if successful(previous) and not successful(incoming):
                            continue
                        destinations[platform] = incoming
                    updated['destinations'] = destinations
                merged[article_id] = updated
        result[key] = merged
    # TikTok has its own publish_id journal. A stale queued copy may NOT
    # overwrite a response whose upload was already accepted or submitted.
    ranks = {'queued': 0, 'submission_unconfirmed': 1, 'processing': 2,
             'inbox_ready_for_creator': 3, 'failed_review_required': 3,
             'published': 4}
    external = dict(remote.get('tiktok_news') or {})
    for article_id, incoming in (local.get('tiktok_news') or {}).items():
        old = external.get(article_id)
        if not isinstance(old, dict):
            external[article_id] = incoming
            continue
        if (old.get('publish_id') and incoming.get('publish_id')
                and old['publish_id'] != incoming['publish_id']):
            # Conflicting posting IDs indicate concurrent external requests:
            # retain both records for manual reconciliation, never retry.
            external[article_id] = {**old, 'status': 'failed_review_required',
                                    'merge_conflict': True}
            continue
        if (ranks.get(old.get('status'), 0) > ranks.get(incoming.get('status'), 0)):
            external[article_id] = {**incoming, **old}
        else:
            external[article_id] = {**old, **incoming}
    result['tiktok_news'] = external
    # Direct Public connector receipts have independent post/publication IDs.
    # Confirmed delivery and unknown side effects must survive stale workers.
    ranks_direct = {'media_failed': 0, 'importing': 1, 'creating': 2, 'draft': 3,
                    'submitted': 4, 'inProgress': 5, 'failed': 6, 'uncertain': 7,
                    'reconciliationRequired': 8, 'completed': 9}
    direct = dict(remote.get('vidiq_tiktok') or {})
    for article_id, incoming in (local.get('vidiq_tiktok') or {}).items():
        old = direct.get(article_id, {})
        if old.get('postId') and incoming.get('postId') and old['postId'] != incoming['postId']:
            direct[article_id] = {**old, 'merge_conflict': True,
                'status': 'completed' if old.get('status') == 'completed' else 'reconciliationRequired'}
        elif ranks_direct.get(old.get('status'), -1) > ranks_direct.get(incoming.get('status'), -1):
            direct[article_id] = {**incoming, **old}
        else:
            direct[article_id] = {**old, **incoming}
    result['vidiq_tiktok'] = direct
    buffer = dict(remote.get('buffer_tiktok') or {})
    for ident, incoming in (local.get('buffer_tiktok') or {}).items():
        old = buffer.get(ident, {})
        ranks_buffer = {'uncertain': 1, 'submitted': 2, 'failed_review_required': 3, 'completed': 4}
        if old.get('post_id') and incoming.get('post_id') and old['post_id'] != incoming['post_id']:
            buffer[ident] = {**old, 'merge_conflict': True}
        elif ranks_buffer.get(old.get('status'), 0) > ranks_buffer.get(incoming.get('status'), 0):
            buffer[ident] = {**incoming, **old}
        else:
            buffer[ident] = {**old, **incoming}
    result['buffer_tiktok'] = buffer
    buffer = dict(remote.get('buffer_youtube') or {})
    for ident, incoming in (local.get('buffer_youtube') or {}).items():
        old = buffer.get(ident, {})
        ranks_buffer = {'uncertain': 1, 'submitted': 2, 'failed_review_required': 3, 'completed': 4}
        if old.get('post_id') and incoming.get('post_id') and old['post_id'] != incoming['post_id']:
            buffer[ident] = {**old, 'merge_conflict': True}
        elif ranks_buffer.get(old.get('status'), 0) > ranks_buffer.get(incoming.get('status'), 0):
            buffer[ident] = {**incoming, **old}
        else:
            buffer[ident] = {**old, **incoming}
    result['buffer_youtube'] = buffer
    times = [v for v in (remote.get('tiktok_started_at'),
                         local.get('tiktok_started_at')) if v is not None]
    if times:
        result['tiktok_started_at'] = min(times)
    for key in ('last_video_at', 'last_bulletin_at', 'vidiq_tiktok_limit_at', 'buffer_retry_at'):
        result[key] = max(remote.get(key, 0), local.get(key, 0))
    # Preserve the rollout boundary: queued per-story reels must not be
    # silently lost when a delayed GitHub scan merges its checkpoint.
    starts = [value for value in (remote.get('reels_started_at'),
                                 local.get('reels_started_at')) if value is not None]
    if starts:
        result['reels_started_at'] = min(starts)
    for key in ('video_style', 'facebook_design_sample_v1'):
        if key in local and key not in result:
            result[key] = local[key]
    return result


def main(snapshot_dir):
    folder = Path(snapshot_dir)
    remote = read('data/sri_lanka_delivery.json', {})
    local = read(folder / 'sri_lanka_delivery.json', {})
    write('data/sri_lanka_delivery.json', merge_state(remote, local))

    health_remote = read('data/source_health.json', {})
    health_local = read(folder / 'source_health.json', {})
    if health_local.get('checked_at', 0) >= health_remote.get('checked_at', 0):
        write('data/source_health.json', health_local)

    remote_cache = read('data/translation_cache.json', {})
    local_cache = read(folder / 'translation_cache.json', {})
    if local_cache:
        write('data/translation_cache.json', {**local_cache, **remote_cache})

    remote_used = read('used.json', [])
    local_used = read(folder / 'used.json', [])
    if local_used:
        write('used.json', list(dict.fromkeys(remote_used + local_used))[-1000:])


if __name__ == '__main__':
    main(sys.argv[1])

