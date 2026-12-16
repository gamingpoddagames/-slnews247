# SL NEWS 24/7 direct Public TikTok delivery

The main news workflow selects vidIQ for confirmed Telegram reels only, up to two fresh videos per scan. Buffer is on standby and its receipts and cooldown remain intact. The Blogger mirror does not submit TikTok posts. Every vidIQ submission requires the existing owner connection and a matching publishable TikTok account.

The dedicated encrypted publishing connection is hosted at:

https://everydaykit.gamingpoddagames.workers.dev/slnews247/vidiq/connect

The owner connects the existing vidIQ account that already owns TikTok
`@slnewstwentyfourseven`. The callback verifies the exact account and publishing
eligibility. GitHub authenticates using short-lived OIDC restricted to this
repository's main-branch news and Blogger workflows. The runner receives no
vidIQ refresh token. Existing TikTok sandbox and FreeSignal connections remain
independent.

The owner must authorize the existing account using the connection page. The next eligible news scan checks the connection automatically. A disconnected account reports connection_required. No API token should be placed in this repository. Read the independent `vidiq_tiktok` journal and its
confirmed public URL; a successful Actions job alone does not prove publication.
The older native `SLNEWS_TIKTOK_MODE` may remain off while this connection is used.
Never reset delivery journals or blindly retry an unknown publication outcome.
GitHub scheduling remains best-effort and the existing recovery check remains in
place. The owner's PC can be off while GitHub and Cloudflare run.
