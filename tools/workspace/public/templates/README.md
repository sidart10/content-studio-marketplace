# Content Studio Workspace

Your private, local-first creator workspace initialized with `cs init`.

## First 3 Steps

1. **Personalize your voice & taste** (5 minutes):
   - Edit `brand/VOICE.md` with your natural tone, sample lines, and phrases you never say.
   - Edit `brand/DESIGN.md` and `brand/targets.json` with your palette, fonts, pillars, and posting cadence.
   - Edit `DIRECTOR.md` with your creative bar.
2. **Check what is unlocked on your machine:**
   ```sh
   cs doctor
   ```
3. **Start your first piece of content:**
   ```sh
   cs project new my-first-short --format youtube-short
   ```
   Or ask your AI agent: *"Help me script a 45-second Short in my voice about <topic>."*

## Folder Structure

| Path | Purpose |
|---|---|
| `AGENTS.md` | Standing workspace rules read automatically by Claude Code, Antigravity, Codex, Cursor, Gemini CLI, Grok, and other agents |
| `creator.json` | Creator profile, timezone, brand links, and policy settings |
| `DIRECTOR.md` | Creative direction rules and story decision hierarchy |
| `brand/` | `VOICE.md`, `DESIGN.md`, `shorts-profile.md`, `edit-profile.md`, `targets.json`, `styles/` |
| `projects/` | One folder per video or post (`content-manifest.yaml`, `research/`, `script.md`, `assets/`, `edit/`, `publish/social/`, `exports/master/`) |
| `banks/` | Reusable `idea-bank`, `hook-bank`, `title-bank`, `learnings`, and `content-calendar` |
| `.env` | Git-ignored (`0600`) optional API keys and OAuth tokens — manage via `cs keys set <provider>` and `cs auth <platform>` |
