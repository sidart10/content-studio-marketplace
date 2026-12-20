# Creator Content Studio Workspace

This folder is a private **Content Studio** creator workspace managed by the `cs` CLI and Content Studio skills (GNU AGPLv3 / `AGPL-3.0-only`).

## Authority & Reading Order (When Instructions Conflict)

1. The creator's exact words in the current conversation.
2. This file (approval gates, spend safety, privacy, secrets).
3. Taste and brand files in this workspace:
   - `DIRECTOR.md` — directing philosophy, story spine, and decision order
   - `brand/VOICE.md` — natural spoken/written voice, banned phrases, and tone
   - `brand/DESIGN.md` & `brand/styles/` — visual identity, typography, palette, and motion feel
   - `brand/shorts-profile.md` & `brand/edit-profile.md` — pacing, captions, loudness, and framing rules
   - `brand/targets.json` — audience pillars, formats, and publishing cadence
4. Skill instructions (`SKILL.md` + bundled `references/`).
5. Project files (`projects/<id>/content-manifest.yaml`, `research/brief.md`, `script.md`).

## Hard Rules (Never Bypass)

- **Draft-first, zero standing approvals:** Never publish, upload, schedule, send DMs/replies, or spend money on paid APIs (`cs voice --yes`, `cs gen --yes`, `cs presenter --yes`, `cs publish --confirm-publish`) without explicit creator confirmation for that exact action.
- **Script wording belongs to the creator:** Propose edits and explain why; never silently rewrite a locked script.
- **Preserve source media:** Never delete or overwrite raw footage or released masters in `exports/master/`.
- **Secrets stay out of chat:** Never ask the creator to paste API keys, passwords, or OAuth tokens into chat, and never read `.env` directly. Direct the creator to run `cs keys set <provider>` or `cs auth <platform>` in their own terminal.

## Workspace Layout

- `creator.json` — workspace profile, brand pointers, and capability config
- `DIRECTOR.md`, `brand/` — voice, design, format profiles, and content targets
- `projects/<VID-...|PROJ-...>/` — one governed folder per video or post (`content-manifest.yaml`, `research/`, `assets/`, `edit/`, `publish/social/`, `exports/master/`)
- `banks/` — reusable `idea-bank`, `hook-bank`, `title-bank`, `learnings`, and `content-calendar`
- `.env` (git-ignored, `0600`) — optional local API keys and OAuth tokens

## Everyday Commands

- Check installed tools, tiers, and connector readiness: `cs doctor`
- See active projects and what waits on the creator: `cs status`
- Search existing notes, projects, and banks before starting new work: `cs recall "<topic>"`
- Start a new video or post project: `cs project new <slug> --format <youtube-short|youtube-longform|vlog|standalone-post>`
- Refresh workspace indexes: `cs reindex`
- Open local asset browser or build/check review pages: `cs crate serve` / `cs review page`
