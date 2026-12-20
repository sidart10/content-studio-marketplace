# Connectors, Tools & Accounts Guide

**Local tools handle planning, scripting, editing, motion rendering, and review; bring your own API keys (BYOK) for AI generation, voice clones, talking avatars, direct social publishing, and analytics.**
Run `cs setup` for a 60-second workspace walkthrough. Core editorial workflows (`content-studio`) run offline and draft-first right away: plan a content calendar, research angles, write Shorts and long-form scripts, draft and humanize social posts, browse local assets with Crate, and review scripts/cuts locally.

Whenever you want to connect an optional platform, AI provider, or self-hosted companion app, run the single guided command:
```sh
cs connect --list
cs connect <provider>
cs connect <provider> --check-only
```
Lower-level commands (`cs keys set <provider>`, `cs keys list`, `cs auth <platform>`) remain available for scripting or renewing individual keys.

Every integration falls into one of **four clear buckets** so you never waste time installing something your harness already provides natively.

---

## 0. Connector Map — What Is Already Native vs. What You Install

### A. Native Harness Connectors (Zero Install — Toggle On in Harness Settings)
Most modern AI harnesses (Claude, Cursor, Antigravity, Codex, Gemini CLI) already ship official OAuth connectors or built-in capabilities for these. **Do not install a separate Content Studio CLI for them** — simply toggle them on in your harness if you want your agent to read/write there:

| Connector | What It Helps With in Content Studio | How to Connect |
|---|---|---|
| **Google Drive / Docs / Sheets** | Reading research docs, reviewing scripts in Docs, pulling tracking sheets | Native OAuth connector in Claude / harness settings |
| **Notion** | Pulling ideas, briefs, and content notes from your existing wiki | Native OAuth connector in Claude / Cursor / Antigravity |
| **Figma & Canva** | Inspecting brand kits, thumbnail layouts, and carousel templates | Native OAuth connector in Claude / harness MCP directory |
| **GitHub** | Reading repos, releases, and PRs for technical/repo-episode videos | Native OAuth connector or local `gh` CLI (`cs connect github` optional) |
| **Cloudflare & Vercel** | Inspecting or debugging your optional self-hosted companion apps | Native OAuth connector or `wrangler` / `vercel` CLI |
| **Browser Automation** | Reading live product announcements, docs, and public creator pages | Built into Claude, Antigravity, Cursor, and T3 Code |

### B. Free Local Open-Source Tools (Install Once via Homebrew / `uv` / `winget`)
Run `cs setup` or `cs doctor` to see exactly which of these are already installed on your machine and get a single copy-pasteable install command for any missing tools:

| Tool | Required For | Unlocks | macOS (`brew`) / Universal Install |
|---|---|---|---|
| **Python 3.11+ & `uv`** | Core CLI (`cs`) | Everything (`cs setup`, `init`, `doctor`, `connect`, `keys`, `crate serve`, `review page`, `status`, `recall`) | `brew install uv` |
| **FFmpeg & `ffprobe`** | Tier 1 Motion & Tier 2 Media | Video/audio probing, silence cutting, loudness mixing (`-14 LUFS`), timed `.srt` generation & caption burn-in (`cs media caption`, `cs media burn-captions`), vertical Shorts (`cs media *`) | `brew install ffmpeg` |
| **Node.js 22+ & `npx`** | Tier 1 Motion | Deterministic HTML/CSS/Canvas rendering via `npx --yes hyperframes` (`cs motion render\|preview`) | `brew install node@22` |
| **`whisper-cli` (`whisper.cpp`)** | Optional free local transcription | Offline audio/video transcription & script-aligned word captions via `cs media transcribe` and `cs media caption --audio <file>` (download a `ggml-*.bin` model or set `WHISPER_MODEL`) | `brew install whisper-cpp` |
| **`yt-dlp`** | Optional research / official B-roll | Downloading official launch/demo clips and reference videos (`gather-broll`, `study-reference-video`) | `brew install yt-dlp` |
| **ImageMagick (`magick`)** | Optional thumbnails / compositing | Image resizing, strips, and visual diffs (`design-video-thumbnail`) | `brew install imagemagick` |
| **ripgrep (`rg`)** | Optional fast search | Fast body search across large workspaces (`cs recall`) | `brew install ripgrep` |
| **Blender 5.2+** *(GNU GPL external CLI)* | Optional 3D shots | Headless Python 3D renders (`make-3d-shots`) | `brew install --cask blender` |
| **Manim Community** | Optional math animations | 3Blue1Brown-style formula/graph animations (`make-math-animation`) | `uv tool install manim` |

### C. Optional External Creator Skills & App MCPs (BYO Software)
Install only if you use these specific tools:
- **HyperFrames official skills** (recommended for motion graphics): `npx skills add heygen-com/hyperframes`
- **DaVinci Resolve Studio** (for `edit-vlog` / `grade-video`): uses Blackmagic's official built-in Resolve MCP shipped inside DaVinci Resolve Studio — no third-party Resolve wrapper required.
- **HeyGen CLI** (optional alongside `HEYGEN_API_KEY`): official `heygen` CLI for managing digital-twin looks and avatars.

### D. BYO API Keys, Social OAuth & Self-Hosted Companion Apps (Managed by `cs connect`)
> **Security Rule:** NEVER paste API keys, passwords, or OAuth tokens into agent chat.
> Always run `cs connect <provider>` (or the lower-level `cs keys set <provider>` / `cs auth <platform>`) directly in your own terminal.
> By default, `cs` saves values into a workspace-scoped `.env` file (`chmod 600`) and automatically adds `.env` and `.state/` to `.gitignore`. You can also opt into `--backend keychain` (OS Keychain / Credential Manager) or `--backend 1password` (`op` CLI).

---

## 1. Social & Video Platforms (Tier 3 — Optional)

Every platform supports a **manual upload fallback**: Content Studio prepares verified masters in `exports/master/` and platform-ready copy in `publish/social/` for you to upload yourself.

When you want direct API publishing or owned-channel analytics, run `cs connect <platform>` for the 3-step guided setup, OAuth handshake, and read-only verification:

| Platform | Account / Developer App Needed | Cost | App Review Needed? | Primary Command (Low-Level Equivalent) |
|---|---|---|---|---|
| **YouTube** | Free Google Cloud project + *YouTube Data API v3* & *YouTube Analytics API* + OAuth 2.0 **Desktop** client | Free (10k units/day quota) | No for own channel (add yourself as Test User; unverified apps upload private until verified) | `cs connect youtube` (`cs keys set youtube` + `cs auth youtube`) |
| **Instagram** | Switch IG to **Professional (Creator or Business)** + free **Meta Developer App** with *Instagram API with Instagram Login* (`IG...` token) or Business System User token (`EAA...`) | Free | **No** for your own account — keep app in *Development mode* and add your account as an Instagram Tester | `cs connect instagram` (`cs keys set instagram` + `cs auth check instagram`) |
| **LinkedIn** | Free **LinkedIn Developer App** with *Share on LinkedIn* (`w_member_social`) and *Sign In with LinkedIn using OpenID Connect* (`openid`, `profile`) | Free | No for member posting (member tokens last 60 days; re-run `cs connect linkedin` to renew) | `cs connect linkedin` (`cs keys set linkedin` + `cs auth linkedin`) |
| **X (Twitter)** | **X Developer Portal** app with **OAuth 2.0 PKCE** (`tweet.read`, `tweet.write`, `users.read`, `offline.access`, `media.write`) or optional legacy **OAuth 1.0a** Read & Write | Pay-per-use (~$0.015/post; place links in a self-reply) | No | `cs connect x` (or `cs connect x --oauth1`; low-level `cs keys set x` + `cs auth x`) |
| **TikTok** | **TikTok for Developers** app with *Content Posting API* (`video.upload`, `video.list`, `user.info.basic`) | Free | **No** for Inbox drafts (`FILE_UPLOAD` via `cs publish tiktok`); Direct Post audit only needed for auto-publish | `cs connect tiktok` (`cs keys set tiktok` + `cs auth tiktok`) |

### Platform-by-Platform Setup Notes

- **YouTube (`youtube`):**
  1. Open Google Cloud Console -> create a project -> enable **YouTube Data API v3** and **YouTube Analytics API**.
  2. Under *APIs & Services -> Credentials*, create an **OAuth client ID** of type **Desktop app**, and add your Google account under *OAuth consent screen -> Test users*.
  3. Run `cs connect youtube` (prompts `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET`, runs OAuth with `youtube.readonly`, `yt-analytics.readonly`, `youtube.upload`, and `youtube.force-ssl` to save `YOUTUBE_REFRESH_TOKEN`, and verifies your channel).
  4. `cs publish youtube` supports `--category-id`, `--made-for-kids`, `--synthetic-media`, `--short`, resumable 308 resume, and automatic PNG-to-JPEG thumbnail compression when over 2 MB.

- **Instagram (`instagram`):**
  1. Make sure your Instagram account is a **Professional** (Creator or Business) account.
  2. Open Meta for Developers -> create an app -> add **Instagram API with Instagram Login** (issues an `IG...` token routed to `graph.instagram.com/v23.0`) OR generate a Business Manager System User token (issues an `EAA...` token routed to `graph.facebook.com/v23.0`).
  3. Add your Instagram account as an **Instagram Tester** under App Roles and accept the invite in Instagram Settings.
  4. Run `cs connect instagram` to save `IG_ACCESS_TOKEN` and `IG_USER_ID` (numeric `IG_USER_ID` is **required** for `EAA...` tokens and optional for `IG...` tokens) and verify against Meta Graph API `v23.0`.
  5. Uploading media with `cs publish instagram`:
     - **Local video (`--media <file>`):** automatically uses Studio R2 store+share when configured (`STUDIO_URL` + `STUDIO_ACCESS_CLIENT_ID` + `STUDIO_ACCESS_CLIENT_SECRET`), or `IG_MEDIA_UPLOAD_URL`, or Instagram's native resumable upload (`rupload.facebook.com`) with zero extra hosting!
     - **Single image or Carousel (`--media-type CAROUSEL`):** pass `--media-url <https-url>` or repeatable/comma-separated `--media-urls <url1,url2,...>` (or Studio R2 / `IG_MEDIA_UPLOAD_URL`). Use `--no-share-to-feed` for Reels you want off the main grid.
     - Insights (`cs analytics instagram`) read `views`, `reach`, `likes`, `comments`, `shares`, `saved`, `total_interactions`, and `ig_reels_avg_watch_time` (with automatic media-object fallback when `likes`/`comments` are omitted).

- **LinkedIn (`linkedin`):**
  1. Open LinkedIn Developers -> create an app -> add **Share on LinkedIn** and **Sign In with LinkedIn using OpenID Connect**.
  2. Under *Auth -> Authorized redirect URLs*, add the HTTP loopback callback URL on `127.0.0.1` port `8080` at path `/callback` (default port for both `cs connect linkedin` and `cs auth linkedin`).
  3. Run `cs connect linkedin` (re-run every ~60 days when the member token expires).
  4. Uses LinkedIn REST API version `202601` by default (`LINKEDIN_API_VERSION=202601` in `.env` to override) and supports text, images, PDF documents, multi-part videos, and first comments.

- **X (`x`):**
  1. Open the X Developer Portal -> create a project & app -> enable **OAuth 2.0** (Native / Confidential App with PKCE) with **Read and Write** permissions and register the HTTP loopback callback URI on `127.0.0.1` port `8765` at path `/callback` (default port for both `cs connect x` and `cs auth x`).
  2. Run `cs connect x` to save `X_CLIENT_ID` (and optional `X_CLIENT_SECRET`), authorize `tweet.read tweet.write users.read offline.access media.write`, store `X_ACCESS_TOKEN` + `X_REFRESH_TOKEN`, and verify your account. Expired OAuth 2.0 access tokens auto-refresh automatically on HTTP 401.
  3. **Optional legacy OAuth 1.0a:** if you prefer OAuth 1.0a Read & Write keys, run `cs connect x --oauth1` to store `X_API_KEY`, `X_API_SECRET`, `X_ACCESS_TOKEN`, and `X_ACCESS_SECRET` — `cs publish x` and `cs analytics x` automatically sign requests with HMAC-SHA1 when the 4-tuple is present without `X_CLIENT_ID`.

- **TikTok (`tiktok`):**
  1. Register in TikTok for Developers, enable **Content Posting API** + **Login Kit** (`user.info.basic`, `video.list`, `video.upload`), and register the HTTP loopback callback URI on `127.0.0.1` port `8899` at path `/callback` (default port for both `cs connect tiktok` and `cs auth tiktok`).
  2. Run `cs connect tiktok` to store `TIKTOK_ACCESS_TOKEN` and `TIKTOK_REFRESH_TOKEN` (expired tokens auto-refresh on HTTP 401).
  3. `cs publish tiktok` uploads local MP4 files directly to your TikTok Inbox (`FILE_UPLOAD`) as a draft — automatically splitting files larger than 64 MB into 10 MB chunks — so you can review and post from the TikTok app immediately with no Direct Post audit required.

---

## 2. Optional AI, Voice & Media Providers (Tier 1 / 2)

Add only the providers you want; every paid `cs` command runs in **dry-run preview mode by default** and requires explicit `--yes` confirmation before sending a paid request.

| Provider | Env Key(s) | Pricing Model | Unlocks | Primary Command |
|---|---|---|---|---|
| **ElevenLabs** | `ELEVENLABS_API_KEY` + optional `ELEVENLABS_VOICE_ID` (or `--voice-id`) | BYO subscription / credits | Voiceover narration (`mp3_44100_192`, `pcm_*` WAV), AI music (`music_v1`), SFX (`cs voice speak\|music\|sfx`) | `cs connect elevenlabs` |
| **fal.ai** | `FAL_KEY` (alias `FAL_AI_API_KEY`) | Pay-as-you-go | Image gen, edit, upscaling, AI video (`cs gen image\|edit\|upscale\|video`) | `cs connect fal` |
| **Google Gemini** | `GEMINI_API_KEY` | Free tier + pay-as-you-go | Reference video study via Files API / YouTube URLs (`cs study video`), Imagen 4 (`cs gen image --provider gemini`) | `cs connect gemini` |
| **OpenAI** | `OPENAI_API_KEY` | Pay-as-you-go | Cloud Whisper transcription (`cs transcribe`, <=25 MB), image gen (`cs gen image --provider openai`) | `cs connect openai` |
| **Freesound** | `FREESOUND_API_KEY` | **Free** (CC0 / CC-BY) | Licensed SFX search & HQ preview download with automatic attribution logging (`cs sfx search\|download`) | `cs connect freesound` |
| **HeyGen** | `HEYGEN_API_KEY` + optional `HEYGEN_AVATAR_ID`, optional `HEYGEN_VOICE_ID` | BYO Creator/API credits | Synthetic avatar presenter renders with text voice or external audio lip-sync (`cs presenter render --audio-url\|--audio-asset-id`) | `cs connect heygen` |
| **GitHub** | `GITHUB_TOKEN` | **Free** | Higher API rate limits for technical & repo research | `cs connect github` |

> **Notes on optional IDs:** `cs voice speak` uses `ELEVENLABS_VOICE_ID` from `.env` or `--voice-id <id>`. `cs presenter render` uses `HEYGEN_AVATAR_ID` (or `--avatar-id`) and accepts either `HEYGEN_VOICE_ID` / `--voice-id` for text-to-speech OR `--audio-url` / `--audio-asset-id` for audio lip-sync (no HeyGen voice required when external audio is supplied).

---

## 3. Optional Self-Hosted Companion Apps (GNU AGPLv3, 1-Click Deploy)

Both companion apps are clean-history GNU AGPLv3 (`AGPL-3.0-only`) templates you deploy into your own Cloudflare account (free tiers cover solo creators):

- **Studio (Cloudflare Workers + D1 + R2 + Access):** Mobile/web Inbox, Calendar, Make cut-review, R2 sharing, and Performance dashboard. Deploy from the Studio template repo, protect it with Cloudflare Access, create a **Cloudflare Access Service Token**, and run `cs connect studio` (`STUDIO_URL`, `STUDIO_ACCESS_CLIENT_ID`, `STUDIO_ACCESS_CLIENT_SECRET`). Studio authenticates solely via Cloudflare Access headers (`CF-Access-Client-Id` / `CF-Access-Client-Secret`).
- **Comment-to-DM (Cloudflare Workers + D1):** ManyChat-style "comment KEYWORD to get the link" Instagram automation using authenticated `/api/agent/*` endpoints (`/api/agent/status`, `/api/agent/rules`, `/api/agent/offers`). Deploy from the Comment-to-DM template repo, configure `FACEBOOK_APP_SECRET` (for webhook signature verification) and `IGDM_AGENT_API_TOKEN` on the Worker, then run `cs connect comment-dm` (`IGDM_BASE_URL`, `IGDM_AGENT_API_TOKEN`).

---

## 4. `.env` Key -> Runnable `cs` Command Quick Map

- **Local editorial (no API keys):** `cs setup`, `cs init`, `cs doctor`, `cs status`, `cs recall "<query>"`, `cs reindex`, `cs project new <slug>`, `cs crate serve` (also `cs crate data`, `cs crate --self-test`), `cs review page` (`build` / `check` / `--self-test`)
- **FFmpeg + `whisper-cli` + Node 22+:** `cs media probe|cut-silence|mix-audio|transcribe|caption|burn-captions|contact-sheet|render-short`, `cs motion render|preview`
- **ElevenLabs:** `cs voice speak|music|sfx` (dry-run default; `--yes` to spend)
- **fal.ai / Gemini / OpenAI:** `cs gen image|edit|upscale|video`, `cs study video`, `cs transcribe` (dry-run default; `--yes` to spend)
- **Freesound:** `cs sfx search`, `cs sfx download` (free, logs attribution)
- **HeyGen:** `cs presenter render` (dry-run default; `--yes` to spend)
- **Social Platforms:** `cs connect <platform> [--check-only]`, `cs auth check <platform>`, `cs publish check <platform>`, `cs publish youtube|instagram|linkedin|x|tiktok` (dry-run default; `--confirm-publish` to send), `cs analytics pull|youtube|instagram|linkedin|x|tiktok`
- **Companion Apps:** `cs studio status|push|pull`, `cs dm status|offers|plan|apply`

## 5. Verifying Your Setup

Run these read-only commands at any time (secret values are never printed):

```sh
cs connect --list
cs keys list
cs doctor
cs status
```
