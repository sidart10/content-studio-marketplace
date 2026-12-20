---
name: "studio-doctor"
description: "Run a read-only preflight check of a Content Studio workspace, installed local binaries, OS vision support, and optional BYO API keys, social OAuth channels, and self-hosted Cloudflare companions, then present an honest local-vs-BYOK capability summary and starter prompts."
---

# Studio Doctor (Preflight & Capability Menu)

Use this skill when a creator asks "what works right now?", "check my setup", "what tools or keys do I need?", or troubleshoots missing binaries, GSAP/Node setup, OS vision support, or credentials.

## Protocol

1. **Check the `cs` CLI and run read-only preflight:**
   ```sh
   cs doctor --json
   ```
   *(If `cs` is missing, route directly to `setup-content-studio` with the `uv tool install git+https://github.com/sidart10/content-studio-marketplace.git` command.)*
2. **Present readiness honestly across four buckets:**
   - **Local workflows ready now (local tools only):** Workspace config validity (`creator.json`, `AGENTS.md`, `brand/`), planning, scripting, validation, content graph, social drafting, humanizer, Crate, Review Pages, plus whichever local media/motion binaries are installed (`ffmpeg`, `ffprobe`, `node` 22+, `npx`, runtime `gsap`, `yt-dlp`, `whisper-cli`, `magick`, `rg`).
   - **Optional local tool / OS notes:** Missing binaries with exact OS install commands and which Wave 1 skills they unlock. Note OS vision status clearly (native Apple Vision OCR/face/matte on macOS; structured `skipped_platform_unsupported` skips with Pillow/FFmpeg fallbacks on Linux/Windows).
   - **BYO API keys & OAuth channels (terminal only — never paste in chat):** Report configured vs. missing booleans (never values) for AI images/video (`FAL_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`), AI voice & SFX (`ELEVENLABS_API_KEY`, `FREESOUND_API_KEY`), talking avatar (`HEYGEN_API_KEY` or local `heygen` CLI), and direct social APIs (`youtube`, `instagram`, `linkedin`, `x`, `tiktok`). Remind the creator that manual upload from `exports/master/` + `releases.yaml` always works without social OAuth apps.
   - **Optional self-hosted companions:** Status for `Studio` (`sidart10/content-studio-cloudflare`, via `cs keys check studio`) and `Comment-to-DM` (`sidart10/comment-to-dm-cloudflare`, via `cs keys check comment-dm`).
3. **Note native harness connectors (no CLI install needed):** Google Drive/Docs, Notion, Figma, Canva, GitHub, Cloudflare, and browser automation can be enabled directly in harness settings.
4. **Offer 2–3 concrete next prompts matched to what works right now:**
   - Uninitialized workspace -> `setup-content-studio`.
   - Local binaries ready -> draft a 45-second Short (`write-short-script`), plan a month (`plan-content-month`), build a chart or carousel (`make-quadrant-chart`, `make-carousel`), render a HyperFrames motion graphic (`make-motion-graphics`), or edit/caption local footage (`edit-vertical-short`).
   - BYO keys connected -> quote & generate images/thumbnails (`cs gen quote`, `design-video-thumbnail`), voice/avatar (`make-avatar-video`), run `cs publish check`, or pull metrics (`cs analytics pull`).

## Guardrails

- Strictly read-only: never install binaries, never modify global configs, never print credential values, and never ask the creator to paste secrets in chat.
- Never claim Content Studio requires no API keys for AI generation or automated publishing; separate local/free capabilities from BYOK workflows clearly.
