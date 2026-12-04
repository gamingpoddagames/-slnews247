"""Mirror confirmed Facebook news reels on the same production scan through Buffer."""
import os
import re
import time
import tempfile
import subprocess
import base64
import json
from pathlib import Path
from urllib.parse import urlsplit

import requests
from slnews_buffer import gql, upload, BufferError, FIELDS, REPO
from vidiq_tiktok_bridge import recover_media, caption_for
from youtube_cta import render as render_youtube_cta

TARGET = "worldnewsinsinhsla"
# The sole WORLD NEWS YouTube channel returned by the owner-authorized Buffer
# account after the owner confirmed connecting the requested channel.
TARGET_CHANNEL_ID = "UCTIUUb859X_xoizWSif6YIA"
CHANNEL_QUERY = """query($org:OrganizationId!){channels(input:{organizationId:$org}){id name service externalLink isDisconnected isLocked metadata {... on YoutubeMetadata {defaultToReminders}}}}"""
CREATE = """mutation($input:CreatePostInput!){createPost(input:$input){__typename ... on PostActionSuccess {post {id text channelId status externalLink sentAt}} ... on MutationError {message}}}"""


def channel_for(key):
    orgs = gql(key, "query { account { organizations { id } } }")["account"]["organizations"]
    matches = []
    for org in orgs:
        for channel in gql(key, CHANNEL_QUERY, {"org": org["id"]})["channels"]:
            if str(channel.get("service", "")).lower() != "youtube":
                continue
            link = urlsplit(channel.get("externalLink") or "")
            expected_id = (os.getenv("SLNEWS_YOUTUBE_CHANNEL_ID", "").strip() or TARGET_CHANNEL_ID)
            if link.scheme != "https" or link.hostname not in ("youtube.com", "www.youtube.com"):
                continue
            path = link.path.rstrip("/")
            exact = path.lower() == "/@" + TARGET
            if re.fullmatch(r"UC[A-Za-z0-9_-]{22}", expected_id):
                exact = exact or path == "/channel/" + expected_id
            if not exact:
                continue
            if channel.get("isDisconnected") or channel.get("isLocked") or (channel.get("metadata") or {}).get("defaultToReminders") is True:
                raise BufferError("youtube_channel_disconnected_or_locked")
            matches.append((org["id"], channel["id"]))
    if len(matches) != 1:
        raise BufferError("exact_news_youtube_channel_required")
    return matches[0]


def claim(ident):
    token = os.getenv("SLNEWS_ARTIFACT_READ_TOKEN", "")
    if not token:
        raise BufferError("github_checkpoint_token_missing")
    marker = base64.b64encode(json.dumps({"article_id": ident, "route": "buffer_youtube"}).encode()).decode()
    response = requests.put("https://api.github.com/repos/" + REPO + "/contents/data/youtube_attempts/" + ident + ".json",
        headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"},
        json={"message": "Reserve YouTube news delivery " + ident, "content": marker, "branch": "main"},
        timeout=(8, 35), allow_redirects=False)
    if response.status_code != 201:
        raise BufferError("youtube_attempt_not_reserved")


def post_input(article, caption, channel, asset):
    clean = lambda text: text.replace("<", "").replace(">", "")
    return {"text": clean(caption) + "\n\n#Shorts #SLNEWS247", "channelId": channel,
        "schedulingType": "automatic", "mode": "shareNow", "assets": [{"video": {"id": asset}}],
        "metadata": {"youtube": {"title": clean(article["title_si"])[:100], "categoryId": "25",
            "madeForKids": False, "privacy": "public", "type": "short", "isAiGenerated": True}}}


def status_for(key, channel, entry):
    post = gql(key, "query($id:PostId!){post(input:{id:$id}){" + FIELDS + "}}",
               {"id": entry["post_id"]})["post"]
    if post.get("channelId") != channel or post.get("text") != entry["caption"]:
        raise BufferError("youtube_receipt_identity_mismatch")
    link = urlsplit(post.get("externalLink") or "")
    confirmed = (post.get("status") == "sent" and link.scheme == "https"
        and ((link.hostname in ("youtube.com", "www.youtube.com") and (link.path == "/watch" or link.path.startswith("/shorts/")))
             or (link.hostname == "youtu.be" and bool(link.path.strip("/")))))
    entry.update(status="completed" if confirmed else "submitted", provider_status=post.get("status"), checked_at=time.time())
    if confirmed:
        entry["post_url"] = post["externalLink"]
    return confirmed


def facebook_delivered(reel):
    receipt = reel.get("destinations", {}).get("facebook")
    return receipt == "accepted" or receipt is True or (isinstance(receipt, dict) and bool(receipt.get("id")))


def publish_youtube(state, now, preview=False, save=None, max_items=2):
    report = {"mode": "buffer_youtube", "status": "setup_required", "sent": 0, "submitted": 0, "errors": []}
    if preview:
        return dict(report, status="preview")
    key = os.getenv("SLNEWS_BUFFER_API_KEY", "").strip()
    if not key:
        return report
    save = save or (lambda _: None)
    try:
        org, channel = channel_for(key)
    except (BufferError, requests.RequestException, KeyError, ValueError) as exc:
        return dict(report, status="connection_required", errors=[str(exc) if isinstance(exc, BufferError) else type(exc).__name__])
    report["status"] = "ready"
    journal = state.setdefault("buffer_youtube", {})
    for entry in journal.values():
        if entry.get("status") == "submitted" and entry.get("post_id") and entry.get("route") != "youtube_direct":
            try:
                if status_for(key, channel, entry):
                    report["sent"] += 1
                save(state)
            except (BufferError, requests.RequestException, KeyError, ValueError):
                continue
    # Buffer Free currently allows two YouTube Shorts per rolling 24 hours.
    # Keep receipts and respect provider capacity before rendering or claiming.
    recent = sum(1 for entry in journal.values() if entry.get("status") in ("completed", "submitted")
                 and 0 <= now - entry.get("submitted_at", entry.get("checked_at", 0)) < 86400)
    capacity = max(0, 2 - recent)
    if not capacity:
        return dict(report, status="daily_limit", recent_posts=recent)
    max_items = min(max_items, capacity)
    attempts = 0
    for ident, reel in sorted(state.get("reels", {}).items(), key=lambda item: item[1].get("at", 0), reverse=True):
        from event_media_policy import eligible, verified_asset
        if not eligible(reel):
            continue
        article = reel.get("article", {})
        if not re.fullmatch(r"[a-f0-9]{24}", ident) or article.get("id") != ident or ident in journal:
            continue
        if not facebook_delivered(reel) or not 0 <= now-article.get("published", 0) <= 43200:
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
            # Render a separate YouTube version; never modify FB/TG/TikTok media.
            with tempfile.TemporaryDirectory(prefix='youtube-cta-') as directory:
                decorated = render_youtube_cta(path, Path(directory) / path.name)
                asset = upload(key, org, decorated)
            payload = post_input(article, caption, channel, asset)
            claim(ident)
            entry = journal[ident] = {"status": "uncertain", "caption": payload["text"], "checked_at": now}
            save(state)
            data = gql(key, CREATE, {"input": payload})["createPost"]
            post = data.get("post") or {}
            if not post.get("id") or post.get("channelId") != channel:
                kind = re.sub(r"[^A-Za-z0-9_]", "", str(data.get("__typename", "Unknown")))[:80]
                message = str(data.get("message", "")).lower()
                category = next((tag for tag, terms in [("limit", ("limit","quota","too many")), ("media", ("video","asset","media")), ("title", ("title",)), ("permission", ("permission","authoriz")), ("duplicate", ("duplicate","already"))] if any(t in message for t in terms)), "other")
                entry["provider_error_type"] = kind
                entry["provider_error_category"] = category
                save(state)
                if category == "limit":
                    report["status"] = "daily_limit"
                    report["errors"].append("youtube_provider_limit")
                    break
                raise BufferError("youtube_create_unconfirmed:" + kind + ":" + category)
            entry.update(status="submitted", post_id=post["id"], submitted_at=time.time())
            save(state)
            report["submitted"] += 1
            if status_for(key, channel, entry):
                report["sent"] += 1
            save(state)
        except (BufferError, requests.RequestException, OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
            report["errors"].append(str(exc) if isinstance(exc, BufferError) else type(exc).__name__)
    return report
