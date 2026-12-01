"""Read-only Buffer TikTok channel verification. Never publishes or exposes credentials."""
import os
from urllib.parse import urlparse
import requests

ENDPOINT = "https://api.buffer.com"
EXPECTED = os.environ["EXPECTED_TIKTOK_HANDLE"].strip().lstrip("@").lower()

def gql(key, query, variables=None):
    response = requests.post(ENDPOINT, headers={"Authorization": "Bearer " + key}, json={"query": query, "variables": variables or {}}, timeout=35)
    response.raise_for_status()
    data = response.json()
    if data.get("errors") or not isinstance(data.get("data"), dict):
        raise RuntimeError("Buffer rejected channel verification")
    return data["data"]

def main():
    key = os.getenv("BUFFER_API_KEY", "").strip()
    if not key:
        print("NOT CONNECTED: BUFFER_API_KEY secret missing. No upload attempted.")
        return
    matches = []
    orgs = gql(key, "query { account { organizations { id } } }")["account"]["organizations"]
    for org in orgs:
        channels = gql(key, """query($org:OrganizationId!){channels(input:{organizationId:$org}){id name service externalLink isDisconnected isLocked metadata {... on TiktokMetadata {defaultToReminders}}}}""", {"org": org["id"]})["channels"]
        for channel in channels:
            if str(channel.get("service", "")).lower() != "tiktok":
                continue
            link = urlparse(channel.get("externalLink") or "")
            handle = link.path.strip("/").lstrip("@").lower() if link.hostname in ("tiktok.com", "www.tiktok.com") else ""
            name = str(channel.get("name") or "").lstrip("@").lower()
            if name == EXPECTED or handle == EXPECTED:
                if link.hostname and handle != EXPECTED:
                    raise RuntimeError("TikTok profile URL and expected handle mismatch")
                if channel.get("isDisconnected") or channel.get("isLocked"):
                    raise RuntimeError("TikTok channel disconnected or locked")
                if (channel.get("metadata") or {}).get("defaultToReminders") is True:
                    raise RuntimeError("TikTok channel uses reminders, not automatic publishing")
                matches.append(channel)
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one connected TikTok @" + EXPECTED + " channel; found " + str(len(matches)))
    print("READY: Verified TikTok @" + EXPECTED + " in Buffer. No post sent.")

if __name__ == "__main__":
    main()
