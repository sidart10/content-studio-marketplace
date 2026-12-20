---
name: "setup-content-studio"
description: "Guided onboarding wizard for a Content Studio creator workspace. Checks and installs the `cs` CLI, scaffolds `creator.json`, `AGENTS.md`, `DIRECTOR.md`, `brand/VOICE.md`, `brand/DESIGN.md`, and empty banks, audits local binaries (`ffmpeg`, `node`, `whisper-cli`, `yt-dlp`), walks through optional BYO API keys and self-hosted Cloudflare companions (`Studio` and `Comment-to-DM`), and runs a first-project smoke check."
---

# Setup Content Studio

Use this skill after installing the `content-studio` plugin when a creator wants to initialize a workspace, check local binaries, personalize voice and brand, connect optional BYO API keys or social accounts, or deploy the self-hosted **Studio** or **Comment-to-DM** Cloudflare companion apps.

## Step 1: Verify or Install the `cs` CLI

Run a read-only check first:

```sh
# macOS / Linux:
command -v cs && cs --version
```

```powershell
# Windows PowerShell:
Get-Command cs; cs --version
```

If `cs` is **not** found on `PATH`:
- Install `cs` once from the public marketplace repository (using `uv` or `pipx`):
  ```sh
  uv tool install git+https://github.com/sidart10/content-studio-marketplace.git
  # or from a local clone:
  uv tool install .
  ```
- If `uv` is not installed yet:
  - **macOS:** `brew install uv`
  - **Linux:** `curl -LsSf https://astral.sh/uv/install.sh | sh`
  - **Windows (PowerShell):** `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
- Stop and confirm `cs --version` succeeds before continuing to Step 3.

## Step 2: Audit Local Tools & BYOK Readiness (Read-Only)

```sh
cs doctor --json
```

Summarize what works right now using an honest **Local vs. BYOK** split:

| Capability | Works locally (no API keys) | Unlocked with BYO API keys / accounts |
|---|---|---|
| Planning, scripting, validation, content graph, social drafts, humanizer, Crate, Review Pages | Yes | — |
| HyperFrames motion graphics, explainer cards, carousels, quadrant/leaderboard/prompt charts | Yes (`node` 22+, `npx`, `ffmpeg`; `gsap` resolved at runtime) | — |
| FFmpeg editing, audio mixing (-14 LUFS), local captions, archive B-roll clipping | Yes (`ffmpeg`, `ffprobe`; optional `whisper-cli` + `ggml-*.bin`, `yt-dlp`, `magick`) | Cloud Whisper STT (`OPENAI_API_KEY`), paid reference study (`GEMINI_API_KEY`) |
| AI images & thumbnails | Local checks & compositing only (macOS Apple Vision for OCR/faces/mattes; clean skip elsewhere) | `FAL_KEY`, `OPENAI_API_KEY`, or `GEMINI_API_KEY` |
| AI video generation | No | `FAL_KEY` |
| AI voice clone & licensed SFX | Local scratch read-along if configured; local sound bank | `ELEVENLABS_API_KEY`, `FREESOUND_API_KEY` |
| Talking-avatar presenter | No | `HEYGEN_API_KEY` (or local signed-in `heygen` CLI) |
| Direct social publishing & owned analytics | Manual upload from `exports/master/` + `releases.yaml` | Platform OAuth apps (`youtube`, `instagram`, `linkedin`, `x`, `tiktok`) |
| Self-hosted companions (optional) | Local Review Pages & Crate | Cloudflare Workers: `Studio` (`STUDIO_URL` + Access token) and `Comment-to-DM` |

If a local binary (`ffmpeg`, `node`, `whisper-cli`, `yt-dlp`) is missing, give the exact OS install command from `cs doctor` so the creator can install it in their terminal.

## Step 3: Gather Creator Essentials (4 Short Questions)

1. **Name & timezone** (for example `Alex Rivera`, `America/New_York`; `cs setup` auto-detects the local timezone by default).
2. **Primary brand/channel name & main formats** (YouTube Shorts/Reels/TikTok, long-form YouTube, LinkedIn/X posts, carousels).
3. **Voice cues** — who they speak to, how they sound, and 3–5 words or tropes they avoid.
4. **Optional integrations** — which BYO API keys, social channels, or self-hosted companions (if any) they want to connect today.

## Step 4: Initialize the Workspace via `cs setup`

1. **Interactive terminal wizard:**
   The creator can run `cs setup` directly in their workspace folder to confirm defaults, view readiness, and optionally connect a first provider.
2. **From an agent session (preview first, then non-interactive):**
   ```sh
   cs init --name "<Name>" --timezone "<TZ>" --brand "<Brand>" --dry-run
   ```
   Show the creator the exact files to be created (`creator.json`, `AGENTS.md`, `README.md`, `DIRECTOR.md`, `brand/VOICE.md`, `brand/DESIGN.md`, `brand/shorts-profile.md`, `brand/edit-profile.md`, `brand/targets.json`, `generation-overrides.json`, `.env.example`, `projects/`, and empty `banks/`). Existing files are never overwritten.
   After confirmation, run:
   ```sh
   cs setup --non-interactive --name "<Name>" --timezone "<TZ>" --brand "<Brand>" --json
   ```
3. **Personalize taste files** (`brand/VOICE.md`, `brand/DESIGN.md`, `brand/targets.json`, `DIRECTOR.md`) using Step 3 answers.
4. Remind the creator that fresh workspaces start with **zero standing spend or publish approvals** and `generation.require_live_test: false` (price-on-file + explicit spend-gate approval are still strictly enforced before any paid call runs).

## Step 5: Connect Optional BYO Keys & Social Accounts (Terminal Only)

- List all supported providers and current status:
  ```sh
  cs connect --list
  ```
- Connect any provider (`youtube`, `instagram`, `linkedin`, `x`, `tiktok`, `elevenlabs`, `fal`, `gemini`, `openai`, `freesound`, `heygen`, `studio`, `comment-dm`) interactively in the creator's own terminal:
  ```sh
  cs connect <provider>
  cs connect <provider> --check-only
  ```
- Lower-level commands remain available: `cs keys set <provider>`, `cs auth <platform>`, `cs keys check <provider>`.
- Never ask for or accept API keys, passwords, or OAuth tokens in chat. `cs keys set` writes to a git-ignored workspace `.env` (`0600`) by default and supports `--backend keychain` or `--backend 1password`.
- Native harness connectors (Google Drive/Docs, Notion, Figma, Canva, GitHub, Cloudflare, browser automation) require no CLI install here — enable them in harness settings if wanted.

## Step 6: Connect Self-Hosted Cloudflare Companions (Optional)

### Studio (`sidart10/content-studio-cloudflare`)

Deploy the AGPL-3.0-only companion Worker when the creator wants a mobile/web dashboard for `Board`, `Inbox`, `Schedule`, `Numbers`, `Research`, `Visuals`, `Graph`, `Notifications`, and short-lived Instagram media share links:

1. Check current configuration (read-only):
   ```sh
   cs keys check studio --json
   ```
2. Deploy from `deploy/studio-cloudflare/` (or a clone of `sidart10/content-studio-cloudflare`):
   - Copy `wrangler.example.jsonc` to `wrangler.jsonc`.
   - Create D1 database (`npx wrangler d1 create content-studio`), set `database_id`, and run `npx wrangler d1 migrations apply content-studio --remote`.
   - Create private R2 bucket (`npx wrangler r2 bucket create content-studio-media`) with public access disabled.
   - Configure **Cloudflare Access** in front of the Worker hostname:
     - Owner `Allow` policy matching `OWNER_EMAIL`.
     - `Service Auth` policy linked to a Cloudflare Access Service Token for CLI sync.
     - Populate `ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, `OWNER_EMAIL`, `CREATOR_TIMEZONE`, and optional `SHARE_ORIGIN` in `wrangler.jsonc`. Leave `ENABLE_AGENTS_BOARD` unset so unbacked board tabs stay hidden.
   - Set Web Push VAPID secrets (`node scripts/vapid.mjs`, then `npx wrangler secret put VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY`).
   - Deploy with `npm install --legacy-peer-deps && npm run deploy` (and optionally `npm run deploy:share` for temporary Instagram media links).
3. Save credentials in the creator's terminal (**never in chat**):
   ```sh
   cs keys set studio
   ```
   Prompts for `STUDIO_URL`, `STUDIO_ACCESS_CLIENT_ID`, and `STUDIO_ACCESS_CLIENT_SECRET`.
4. Verify:
   ```sh
   cs keys check studio
   cs studio status
   cs studio push --dry-run
   ```

### Comment-to-DM (`sidart10/comment-to-dm-cloudflare`)

For automated keyword Comment-to-DM offers on Instagram, deploy `sidart10/comment-to-dm-cloudflare`, connect it with `cs connect comment-dm`, and manage offers with `set-up-dm-offer` (`cs dm status`, `cs dm offers`, `cs dm plan`, `cs dm apply`).

## Step 7: Final Smoke Check

```sh
cs doctor
cs status
cs connect --list
```

Offer 3 next steps matched to what is ready:
- *"Create my first Short project (`cs project new my-first-short`) and draft a script in my voice (`write-short-script`)."*
- *"Plan this month's content calendar (`plan-content-month`)."*
- *"Draft and humanize a LinkedIn or X post (`write-social-posts`)."*

## Guardrails

- Never ask for or accept API keys, tokens, or passwords in chat; never read `.env`.
- Never overwrite existing user files during setup.
- Never grant standing spend or publishing approvals automatically; every workspace starts draft-first.
- Never recommend deploying Studio without Cloudflare Access protecting the Worker hostname (`ACCESS_TEAM_DOMAIN`, `ACCESS_AUD`, and `OWNER_EMAIL` populated).
