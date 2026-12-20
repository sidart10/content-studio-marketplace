<p align="center">
  <img src="assets/showcase/hero-banner.png" alt="Content Studio — Multi-Harness AI Content Production Studio" width="100%" />
</p>

# Content Studio

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPLv3-blue.svg" alt="License: GNU AGPLv3" /></a>
</p>

<p align="center">
  <strong>One flagship open-source plugin (52 skills · 7 specialist agents · GNU AGPLv3)</strong><br />
  Real canonical Python production engines for research, scripting, HyperFrames motion, FFmpeg editing, thumbnails, social posts, BYOK generation, and publishing.
</p>

**Copy-paste setup prompt for your agent:**

> Set up Content Studio in this folder by installing `content-studio` from `https://github.com/sidart10/content-studio-marketplace`, running `/setup-content-studio`, and showing me what runs locally vs. what needs my own API keys (BYOK).

---

## What Runs Locally vs. What Needs Your Own API Keys (BYOK)

Content Studio is honest about what runs offline on your machine versus what calls paid or OAuth-protected APIs with your own keys:

| Capability | Runs Locally (No API Keys) | Needs Your Own API Key / Account (BYOK) |
|---|---|---|
| **Planning, ideation, scripting, validation, content graph, social drafts, humanizer** | Yes — Python 3.11+ | — |
| **Crate asset browser & Review Pages** (`cs crate serve`, `cs review page`) | Yes — local browser UI | — |
| **Motion graphics, sketchnote explainers, carousels & charts** | Yes — Node 22+, `npx hyperframes`, FFmpeg (`gsap` resolved at runtime, never vendored) | — |
| **Video editing, `-14 LUFS` audio mixing, local captions, archive B-roll clipping** | Yes — FFmpeg/ffprobe; optional `whisper-cli`, `yt-dlp`, `magick` | Cloud Whisper STT (`OPENAI_API_KEY`); paid reference study (`GEMINI_API_KEY`) |
| **Thumbnails & image inspection** | Local compositing + checks (native Apple Vision on macOS; clean skip on Linux/Windows) | AI image generation/editing (`FAL_KEY`, `OPENAI_API_KEY`, or `GEMINI_API_KEY`) |
| **AI video generation** | No | `FAL_KEY` |
| **AI voice clone, music & licensed SFX** | Local sound bank + CC0 sketchnote starter WAVs | `ELEVENLABS_API_KEY`, `FREESOUND_API_KEY` (free CC0/CC-BY key), or `FAL_KEY` |
| **Talking-avatar presenter** | No | `HEYGEN_API_KEY` (or local signed-in `heygen` CLI) |
| **Direct social publishing & owned analytics** | Manual upload from `exports/master/` + `releases.yaml` | Platform OAuth apps (`youtube`, `instagram`, `linkedin`, `x`, `tiktok`) |
| **Optional self-hosted companion apps** | Local Review Pages & Crate | Cloudflare Workers: **Studio** & **Comment-to-DM** |

Every paid generation command runs in dry-run preview mode until you record spend approval (`--yes`); every publishing command stays draft-first until you pass `--confirm-publish`.

---

## Install in 1 Step

### 1. Install the `cs` CLI once

```sh
uv tool install git+https://github.com/sidart10/content-studio-marketplace.git
```

### 2. Install the flagship `content-studio` plugin

| Harness | 1-Step Install |
|---|---|
| **Universal (`npx skills`)** | `npx skills add sidart10/content-studio-marketplace` |
| **Claude Code** | `/plugin marketplace add sidart10/content-studio-marketplace` -> `/plugin install content-studio@content-studio` |
| **Codex CLI / App** | `codex plugin marketplace add sidart10/content-studio-marketplace` -> `codex plugin add content-studio@content-studio` |
| **Antigravity** | `agy plugin install https://github.com/sidart10/content-studio-marketplace/tree/main/plugins/content-studio` |
| **Cursor** | `npx skills add sidart10/content-studio-marketplace` or load `plugins/content-studio/` (`.cursor-plugin/plugin.json`) |

<details>
<summary>All supported harnesses (Muse, Grok Build CLI, Gemini CLI, OpenCode, Pi, Hermes, GitHub Copilot CLI, Factory Droid, Devin, Kimi, Qwen)</summary>

#### Muse
```sh
muse plugins marketplace add content-studio https://github.com/sidart10/content-studio-marketplace.git
muse plugins install content-studio@content-studio
muse plugins approve content-studio
```

#### Grok Build CLI
```sh
grok plugin marketplace add https://github.com/sidart10/content-studio-marketplace
grok plugin install content-studio@content-studio-marketplace
```

#### Gemini CLI
```sh
git clone https://github.com/sidart10/content-studio-marketplace.git
gemini extensions link ./content-studio-marketplace/plugins/content-studio
```

#### OpenCode (V1 & V2)
- **OpenCode V1:** `{"plugin": ["content-studio-marketplace@git+https://github.com/sidart10/content-studio-marketplace.git"]}`
- **OpenCode V2:** `{"plugins": ["content-studio-marketplace@git+https://github.com/sidart10/content-studio-marketplace.git"]}`

Full OpenCode setup: [`.opencode/INSTALL.md`](.opencode/INSTALL.md).

#### Pi
```sh
pi install git:github.com/sidart10/content-studio-marketplace
```

#### Hermes Agent
```sh
hermes plugins install sidart10/content-studio-marketplace --enable
```

#### GitHub Copilot CLI / Factory Droid / Devin / Kimi / Qwen
```sh
copilot plugin marketplace add sidart10/content-studio-marketplace && copilot plugin install content-studio@content-studio
droid plugin marketplace add https://github.com/sidart10/content-studio-marketplace && droid plugin install content-studio@content-studio
devin plugins install ./content-studio-marketplace/plugins/content-studio
# Kimi: /plugins install https://github.com/sidart10/content-studio-marketplace/tree/main/plugins/content-studio
qwen extensions install sidart10/content-studio-marketplace
```

</details>

### 3. Initialize a creator workspace

```sh
mkdir my-content-studio && cd my-content-studio && cs setup
cs doctor
```

Hooks activate **only** inside folders containing `creator.json` and stay silent in ordinary code repos.

---

### Sample End-to-End Short Project

Explore every artifact from a 45-second Short lifecycle in [`examples/demo-short-local-ai-stack/`](examples/demo-short-local-ai-stack/README.md).

## Two Optional Self-Hosted Companion Apps

Both companions are standalone GNU AGPLv3 (`AGPL-3.0-only`) Cloudflare Workers templates you deploy into your own Cloudflare account:

- **Studio ([`sidart10/content-studio-cloudflare`](https://github.com/sidart10/content-studio-cloudflare)):** Mobile/web dashboard for `Board`, `Inbox`, `Schedule`, `Numbers`, `Research`, `Visuals`, `Graph`, `Make` cut review, and short-lived Instagram share links. Connect with `cs connect studio`.
- **Comment-to-DM ([`sidart10/comment-to-dm-cloudflare`](https://github.com/sidart10/comment-to-dm-cloudflare)):** Self-hosted keyword Comment-to-DM automation on Cloudflare Workers + D1. Connect with `cs connect comment-dm`.

| Studio (Cloudflare Workers + D1 + R2) | Comment-to-DM (Cloudflare Workers + D1) |
|:---:|:---:|
| ![Studio Cloudflare Dashboard Preview](assets/showcase/studio-cloudflare-preview.png) | ![Comment-to-DM Cloudflare Preview](assets/showcase/comment-to-dm-cloudflare-preview.png) |
| [`sidart10/content-studio-cloudflare`](https://github.com/sidart10/content-studio-cloudflare)<br />`cs connect studio` | [`sidart10/comment-to-dm-cloudflare`](https://github.com/sidart10/comment-to-dm-cloudflare)<br />`cs connect comment-dm` |

Full connector, OAuth, and credential backend setup: **[`docs/CONNECTORS.md`](docs/CONNECTORS.md)**.

---

## Verification & Export Gates

- **AST Import Closure:** Every exported `.py` file resolves cleanly inside this repo and `pyproject.toml`.
- **Privacy, Asset & Honesty Gate:** Hard-blocks private repo slugs, personal identifiers, vendored GSAP, proprietary SFX MP3 catalogs, and misleading no-key claims.
- **Standalone Evals:** Run `python3 evals/run_all.py` from the exported root.

## License & Third-Party Notices

Licensed under [GNU AGPLv3](LICENSE) (`AGPL-3.0-only`). See [LICENSE.md](LICENSE.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for OpenMontage (`AGPL-3.0-only`), SIL OFL-1.1 fonts, MIT `pixi` / `thinking-orbs` / `Lemo-Opuscar`, and CC0-1.0 sketchnote starter assets.
