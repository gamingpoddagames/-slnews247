"""Publish the existing confirmed Telegram news reel through Buffer, not vidIQ.

Requires SLNEWS_BUFFER_API_KEY with account/channel read, posts read/write and
assets write access. Never creates a new video or sends it to a different account.
"""
import base64
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from vidiq_tiktok_bridge import recover_media, caption_for, LEGACY

TARGET = "slnewstwentyfourseven"
REPO = "gamingpoddagames/-slnews247"
FIELDS = "id text channelId status externalLink sentAt"
QUERY = """query($org:OrganizationId!){channels(input:{organizationId:$org}){id name service externalLink isDisconnected isLocked metadata {... on TiktokMetadata {defaultToReminders}}}}"""


class BufferError(Exception):
    pass


class RateLimited(BufferError):
    def __init__(self, response):
        super().__init__("buffer_http_429")
        value = str(response.headers.get("Retry-After", "")).strip()
        try:
            from email.utils import parsedate_to_datetime
            delay = int(value) if value.isdigit() else parsedate_to_datetime(value).timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            delay = 3600
        self.delay = max(300, delay)


def gql(key, query, variables=None):
    reply = requests.post("https://api.buffer.com",
        headers={"Authorization": "Bearer " + key},
        json={"query": query, "variables": variables or {}}, timeout=(8, 45),
        allow_redirects=False)
    if reply.status_code == 429:
        raise RateLimited(reply)
    if reply.status_code != 200:
        raise BufferError("buffer_http_" + str(reply.status_code))
    result = reply.json()
    if result.get("errors") or not isinstance(result.get("data"), dict):
        raise BufferError("buffer_graphql_error")
    return result["data"]


def channel_for(key):
    orgs = gql(key, "query { account { organizations { id } } }")["account"]["organizations"]
    matches = []
    for org in orgs:
        for channel in gql(key, QUERY, {"org": org["id"]})["channels"]:
            if str(channel.get("service", "")).lower() != "tiktok":
                continue
            url = urlsplit(channel.get("externalLink") or "")
            if (url.scheme != "https" or url.hostname not in ("tiktok.com", "www.tiktok.com")
                    or url.path.rstrip("/").lower() != "/@" + TARGET):
                continue
            if channel.get("isDisconnected") or channel.get("isLocked") or (channel.get("metadata") or {}).get("defaultToReminders") is True:
                raise BufferError("news_channel_not_automatic")
            matches.append((org["id"], channel["id"]))
    if len(matches) != 1:
        raise BufferError("exact_news_tiktok_channel_required")
    return matches[0]


def upload(key, org, path):
    size = path.stat().st_size
    if not 0 < size <= 100 * 1024 * 1024:
        raise BufferError("unsupported_video_size")
    encode = lambda s: base64.b64encode(s.encode()).decode()
    metadata = "filename " + encode(path.name) + ",organizationId " + encode(org)
    with path.open("rb") as stream:
        reply = requests.post("https://uploads.buffer.com/uploads", data=stream,
            headers={"Authorization": "Bearer " + key, "Tus-Resumable": "1.0.0",
                     "Content-Type": "application/offset+octet-stream",
                     "Upload-Length": str(size), "Upload-Metadata": metadata},
            timeout=(8, 180), allow_redirects=False)
    if reply.status_code == 429:
        raise RateLimited(reply)
    if reply.status_code != 201:
        raise BufferError("buffer_upload_http_" + str(reply.status_code))
    asset = reply.json()
    if asset.get("type") != "video" or asset.get("status") != "ready" or not asset.get("id"):
        raise BufferError("buffer_asset_not_ready")
    return asset["id"]


def claim(ident):
    # Persist a write-once attempt marker BEFORE any external create mutation.
    # A killed runner cannot retry an ambiguous publication on its next scan.
    token = os.getenv("SLNEWS_ARTIFACT_READ_TOKEN", "")
    if not token:
        raise BufferError("github_checkpoint_token_missing")
    path = "data/buffer_attempts/" + ident + ".json"
    marker = base64.b64encode(json.dumps({"article_id": ident, "route": "buffer"}).encode()).decode()
    response = requests.put("https://api.github.com/repos/" + REPO + "/contents/" + path,
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"},
        json={"message": "Reserve Buffer news delivery " + ident, "content": marker, "branch": "main"},
        timeout=(8, 35), allow_redirects=False)
    if response.status_code != 201:
        raise BufferError("buffer_attempt_not_reserved")


def status_for(key, channel, entry):
    post = gql(key, "query($id:PostId!){post(input:{id:$id}){" + FIELDS + "}}",
               {"id": entry["post_id"]})["post"]
    if not post or post.get("id") != entry["post_id"] or post.get("channelId") != channel or post.get("text") != entry["caption"]:
        raise BufferError("buffer_receipt_identity_mismatch")
    link = urlsplit(post.get("externalLink") or "")
    confirmed = (post.get("status") == "sent" and link.scheme == "https"
                 and link.hostname in ("tiktok.com", "www.tiktok.com")
                 and re.fullmatch(r"/@" + TARGET + r"/video/[0-9]+/?", link.path.lower()))
    entry.update(status="completed" if confirmed else "submitted",
                 provider_status=post.get("status"), checked_at=time.time())
    if post.get("status") in ("error", "failed"):
        entry["status"] = "failed_review_required"
    if confirmed:
        entry["post_url"] = post["externalLink"]
    return bool(confirmed)


def publish_buffer(state, now, preview=False, save=None, max_items=2):
    report = {"mode": "buffer", "status": "setup_required", "sent": 0, "submitted": 0, "errors": []}
    if preview:
        return dict(report, status="preview")
    key = os.getenv("SLNEWS_BUFFER_API_KEY", "").strip()
    if not key:
        return report
    save = save or (lambda _: None)
    # Retire only the known stale deadline from the previous Buffer account.
    # A new rate limit returned by Buffer must still be respected.
    if state.get("buffer_retry_at") == 1798961301.0940065:
        state["buffer_retry_at"] = 0
        save(state)
    if state.get("buffer_retry_at", 0) > now:
        return dict(report, status="rate_limited", retry_at=state["buffer_retry_at"])

    def defer(exc):
        state["buffer_retry_at"] = max(now, time.time()) + exc.delay
        save(state)
        return dict(report, status="rate_limited", retry_at=state["buffer_retry_at"])

    journal = state.setdefault("buffer_tiktok", {})
    for entry in journal.values():
        if entry.get("status") == "submitted" and entry.get("provider_status") in ("error", "failed"):
            entry["status"] = "failed_review_required"
    report["needs_review"] = sum(e.get("status") in ("uncertain", "failed_review_required")
                                 for e in journal.values())
    try:
        org, channel = channel_for(key)
    except RateLimited as exc:
        return defer(exc)
    except (BufferError, requests.RequestException, KeyError, ValueError) as exc:
        return dict(report, status="connection_required",
                    errors=[str(exc) if isinstance(exc, BufferError) else type(exc).__name__])
    report["status"] = "ready"
    pending = sorted(journal.values(), key=lambda e: e.get("checked_at", 0))
    checked = 0
    for entry in pending:
        if checked >= 3:
            break
        if entry.get("status") != "submitted" or not entry.get("post_id"):
            continue
        if now - entry.get("checked_at", 0) < 600:
            continue
        checked += 1
        entry["checked_at"] = now
        try:
            if status_for(key, channel, entry):
                report["sent"] += 1
            elif entry["status"] == "failed_review_required":
                report["errors"].append("provider_delivery_failed")
            save(state)
        except RateLimited as exc:
            return defer(exc)
        except (BufferError, requests.RequestException, KeyError, ValueError) as exc:
            report["errors"].append("receipt:" + type(exc).__name__)
            continue
    attempts = 0
    # Fresh, original videos already accepted by the intended Telegram channel.
    for ident, reel in sorted(state.get("reels", {}).items(),
                             key=lambda item: item[1].get("at", 0), reverse=True):
        from event_media_policy import eligible, verified_asset
        if not eligible(reel):
            continue
        article = reel.get("article", {})
        if not re.fullmatch(r"[a-f0-9]{24}", ident) or article.get("id") != ident:
            continue
        if reel.get("destinations", {}).get("telegram") != "accepted":
            continue
        if not 0 <= now - article.get("published", 0) <= 43200:
            continue
        if ident in LEGACY or ident in journal:
            continue
        legacy = state.get("vidiq_tiktok", {}).get(ident, {})
        official = state.get("tiktok_news", {}).get(ident, {})
        if legacy.get("postId") or legacy.get("status"):
            continue
        if official.get("publish_id") or official.get("status") not in (None, "queued"):
            continue
        if attempts >= max_items:
            break
        path = Path("output/reels/" + ident + ".mp4")
        try:
            if not path.is_file() and not recover_media(ident, "reel", path):
                continue
            if not verified_asset(path,ident):
                continue
            caption = caption_for(article, path)
            attempts += 1
            asset = upload(key, org, path)
            claim(ident)
            entry = journal[ident] = {"status": "uncertain", "caption": caption, "checked_at": now}
            save(state)
            data = gql(key, """mutation($input:CreatePostInput!){createPost(input:$input){__typename ... on PostActionSuccess {post {id text channelId status externalLink sentAt}} ... on MutationError {message}}}""",
                {"input": {"text": caption, "channelId": channel, "schedulingType": "automatic",
                           "mode": "shareNow", "assets": [{"video": {"id": asset}}],
                           "metadata": {"tiktok": {"isAiGenerated": True}}}})["createPost"]
            post = data.get("post") or {}
            if not post.get("id") or post.get("channelId") != channel:
                raise BufferError("buffer_create_unconfirmed")
            entry.update(status="submitted", post_id=post["id"])
            save(state)
            report["submitted"] += 1
            if status_for(key, channel, entry):
                report["sent"] += 1
            elif entry["status"] == "failed_review_required":
                report["errors"].append("provider_delivery_failed")
            save(state)
        except RateLimited as exc:
            return defer(exc)
        except (BufferError, requests.RequestException, OSError, ValueError, KeyError) as exc:
            report["errors"].append(str(exc) if isinstance(exc, BufferError) else type(exc).__name__)
    return report


if __name__ == "__main__":
    key = os.getenv("SLNEWS_BUFFER_API_KEY", "").strip()
    if not key:
        raise SystemExit("SLNEWS_BUFFER_API_KEY missing; no post attempted")
    channel_for(key)
    print("Verified SL NEWS 24/7 TikTok channel in Buffer; no post sent")
