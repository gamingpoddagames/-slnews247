"""Run locally to authorize the exact news channel; keep the JSON private."""
import json
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow
from slnews_youtube_direct import SCOPES, verify_channel

def main():
    flow = InstalledAppFlow.from_client_secrets_file('client_secret.json', list(SCOPES))
    creds = flow.run_local_server(port=0, access_type='offline', prompt='consent')
    verify_channel({'Authorization':'Bearer '+creds.token})
    if not creds.refresh_token:
        raise RuntimeError('Refresh token missing')
    output = Path('news_youtube_oauth.private.json')
    output.write_text(json.dumps({'client_id':creds.client_id,'client_secret':creds.client_secret,
        'refresh_token':creds.refresh_token}),encoding='utf-8')
    print('Verified news channel. Copy the JSON into GitHub Actions secret SLNEWS_YOUTUBE_OAUTH_JSON. Never commit it.')
if __name__=='__main__':
    main()
