---
type: reference
description: Direct platform publishing and queue reference (tools.posting.shared.transport, post_content.py, post_queue.py, Studio Post now / Schedule, optional background sender).
---

# Direct Posting and Queue Reference

`tools.posting.shared.transport` defaults to **direct platform OAuth/API clients** configured via `cs connect <platform>` (an optional private transport adapter may also be enabled in private checkouts). Manual upload from `exports/master/` plus `releases.yaml` recording always works with zero OAuth apps.

## What each platform accepts

| Platform | Direct client path | Key notes & limits |
|---|---|---|
| **YouTube** | `tools.posting.platforms.youtube` (Data API v3 resumable upload) | Videos and Shorts from a promoted master; title, description, optional `--publish-at`, optional custom thumbnail via `--cover` (PNG/JPEG in `exports/master/`). Uses the creator's own Google Cloud OAuth project (`cs connect youtube`). |
| **TikTok** | `tools.posting.platforms.tiktok` (Content Posting API `FILE_UPLOAD`) | Direct uploads land in **Inbox drafts** (`4 GB` limit) until TikTok approves the developer app for public direct posting. Publish public posts from the TikTok app or a manual upload prompt. |
| **Instagram** | `tools.posting.platforms.instagram.client` (Graph API `v23.0`) | Reels, **Trial Reels** (`--trial manual\|auto`, Meta `trial_params`), and 2–10 slide carousels (`client.create_carousel`). `post_content stage` validates the container without publishing. Reels use a hosted `video_url` (see delivery table below). Requires creator Meta app + `IG_ACCESS_TOKEN`. |
| **LinkedIn** | `tools.posting.platforms.linkedin.client` (REST `/rest/posts`, `202601`) | Text, video from a master (multipart 4 MB parts, 75 KB–500 MB), 2–20 images, or PDF document carousels. `stage` uploads and waits without publishing. Member tokens expire after 60 days on standard apps; re-run login before expiry. |
| **X** | `tools.posting.platforms.x.client` (OAuth 2.0 PKCE / OAuth 1.0a) | Video posts (`--master`, chunked `/2/media/upload`) and optional `--reply-file` self-reply for links/sources. Text-only tiers cannot attach media; never post a video's caption as text alone. |

## LinkedIn public read-back

Standard LinkedIn apps lack `r_member_social`, so `GET /rest/posts` returns 403. `python3 -m tools.posting.platforms.linkedin.client check <url-or-urn>` checks the public post page without cookies and prints one JSON line with state `live`, `gone`, or `unverified` (verifying HTTP status, canonical `/posts/` link, JSON-LD author match, and activity/attributed URN pairing when present). `post_content.py` records `--verified-at` only when state is `live`; `unverified` leaves `verified_at` null without failing or retrying the send.

## Self-replies and first comments

- **Delayed X self-reply:** Queue the video post, then queue its link reply with `--reply-to <post queue id>` (default `--reply-delay` 60 minutes). It posts via `--in-reply-to` only after the parent post is `sent`, once per post, and is marked `refused` if the parent fails or is cancelled.
- **LinkedIn comments on own posts:** `post_content.py --reply-file` posts the first comment (links, sources). Later comments or replies use `python3 -m tools.posting.platforms.linkedin.comment plan|send|delete --on <url-or-release-id> --text-file <draft> [--reply-to <comment-url>] --send-it "<creator words>"`. Refuses posts not owned by the creator in `releases.yaml`, lints captions first, and logs to `<ledgers>/comments.jsonl`.

## Deleting an Instagram post

`python3 -m tools.posting.platforms.instagram.delete plan|send --on <reel-url-or-release-id> [--send-it "<creator words>"]`. Only own live rows in `releases.yaml`. `plan` prints counts and deletes nothing; `send` requires explicit confirmation, deletes via Meta's IG Media Deleting API (requiring `instagram_manage_contents`), confirms removal with `client.find_media`, marks `releases.yaml` `deleted`, and logs to `<ledgers>/deletions.jsonl`.

## Delivery master spec per platform

`promote_master` writes the delivery master (1080×1920 H.264 High, CRF 17 capped at 16 Mb/s, AAC 256k, `faststart`). Never shrink the master for a single platform.

| Platform | Transport path | Limit | File sent |
|---|---|---|---|
| **YouTube** | Resumable raw bytes | 256 GB | Master |
| **LinkedIn** | Videos API multipart (4 MB parts) | 500 MB (5 GB API) | Master |
| **X** | Chunked `/2/media/upload` | 512 MB+ | Master |
| **TikTok** | Chunked `FILE_UPLOAD` to signed URL | 4 GB | Master (Inbox draft) |
| **Instagram** | `video_url` fetched by Instagram | 300 MB, 25 Mb/s, 1920 px, H.264/HEVC, `moov` first | Master when within limits, else full-res `ig_copy` under 290 MB (AAC copied) |

### Short-lived share links for Instagram Reels

When a file needs a public URL for Instagram to fetch, `transport.share_link` uploads it to the creator's private Studio R2 store (`sidart10/content-studio-cloudflare`), issues a short-lived unguessable link on the `share` Worker (3 h expiry), verifies it with `HEAD`, lets Instagram fetch it, and ends the link as soon as the container finishes or fails. `check_same_video` (20%/50%/80% frame-hash check) runs on every derived copy, and `cache_name` hashes source contents so copies are never mis-attributed.

## Error handling before retrying

Check read-only state before retrying a failed send:
- **YouTube 403 `quotaExceeded`:** daily API bucket exhausted until midnight Pacific; use a manual upload prompt or schedule after reset.
- **TikTok 403 on `post/publish/video/init/`:** app lacks public direct-posting audit; keep uploading to Inbox drafts or post manually.
- **Instagram 401 (OAuthException 190):** token invalidated or expired; reconnect via `cs connect instagram` or refresh the token.
- **File size caps:** keep the master untouched; generate a separate derived copy only when a platform explicitly requires it.

After any manual post, queue update, cancel, or delete, refresh Studio if connected (`studio-refresh.md`).

## Scripts

- `python3 -m tools.posting.post_content plan ...` checks one post without sending.
- `python3 -m tools.posting.post_content send ... --send-it "<creator words>"` posts and records an immutable Release tied to its master or draft. Media comes only from `exports/master/` (with `.verify.json`) or `publish/social/`.
- `python3 -m tools.posting.post_queue add|list|cancel|run-due` manages the append-only queue (`<banks>/content-calendar/post-queue.jsonl`).

## Authority & Spend Gate

Nothing posts without explicit creator authorization recorded in `<ledgers>/approvals.jsonl` (`creator_typed` / `creator_tapped`; embedded private checkouts also accept legacy `sid_typed` / `sid_tapped`).

- Chat approvals record an item-scoped typed approval covering that exact post spec.
- Studio app taps (**Post now**, **Schedule**, or approving a week's slate) create a signed-in owner approval entry covering that exact spec hash; edits after the tap require re-approval.
- `post_queue add` exits 3 if no live approval entry covers the post, and `run-due` re-checks before sending.
- When a cloud run cannot accept a tap directly, confirm interactively with `python3 -m tools.planning.calendar.studio_api confirm-post <postqueue-id> --words "<reply>"`.

## Cloud & multi-runner safety

`tools/posting/cloud_posting.py` enforces one runner per queued post (`--runner local|mac|cloud`), media integrity checks against queued SHA-256 + `.verify.json`, and optional Studio R2 media-store fetch (`tools/workspace/media_store.py` or `MEDIA_STORE_MIRROR`). Before sending from a shared repo clone, the runner claims `sending` and pushes state after completion.

## Upload event ingestion

`tools/posting/platform_events.py` polls YouTube's public channel feed (read-only) and verifies relayed webhooks via `ingest` (`X-Hub-Signature` with `YOUTUBE_WEBSUB_SECRET`, `TikTok-Signature` with `TIKTOK_CLIENT_SECRET`). Invalid or unverified deliveries are rejected and duplicates ignored by platform ID in `ledgers/platform-events.jsonl`.

## Optional background queue sender

`tools.posting.queue_sender` (`status`, `check`, `install`, `uninstall`) runs due queued posts without an LLM in the loop: takes a run lock, checks in with Studio if configured, calls `studio_api apply-postqueue` / `apply-slate` / `apply-stops`, runs `post_queue run-due`, sends failure notifications if configured, runs `repo_watch` for DM offers, and refreshes calendar/Studio data. Never edits a live post or retries a failed send automatically.
