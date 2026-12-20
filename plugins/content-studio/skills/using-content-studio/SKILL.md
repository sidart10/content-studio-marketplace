---
name: "using-content-studio"
description: "Session router for Content Studio workspaces (52 Wave 1 skills). Use when planning, researching, scripting, designing, editing, reviewing, packaging, publishing, or measuring content — routes every task to its owning skill, `cs` CLI command, and harness-native tools."
---

<SUBAGENT-STOP>
If you were dispatched as a specialist or critic subagent (`content-researcher`, `content-scriptwriter`, `editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) to run a bounded task, skip this controller skill and follow your assigned prompt directly.
</SUBAGENT-STOP>

# Using Content Studio

Content Studio turns any AI coding harness into a workspace-first creator production studio backed by the canonical Python engines and the portable `cs` CLI. Use this skill as the session router so every content request hits the right Wave 1 skill, taste files, spend gate, and approval checkpoint.

## Workspace Activation Rule

- **Inside a Content Studio workspace** (current folder contains `creator.json`, or `CONTENT_STUDIO_WORKSPACE` points to one): Content Studio is **active**.
  1. Read `DIRECTOR.md` and `brand/VOICE.md` (plus `brand/shorts-profile.md` or `brand/edit-profile.md`) before drafting or advising.
  2. Read `projects/<id>/content-manifest.yaml` when resuming an existing project, or run `cs status` and `cs recall "<topic>"` before starting new work.
  3. Run `cs doctor` whenever local binary availability, OS vision support, or BYO API key readiness is uncertain.
- **Outside a Content Studio workspace** (an unrelated repository with no `creator.json`): **stand down** unless the creator explicitly asks to initialize or set up Content Studio, in which case route straight to `setup-content-studio`.

## Core Routing Rule

**Load the owning skill's `SKILL.md` BEFORE acting** — before asking clarifying questions, researching, drafting, or running CLI commands. Follow every stage gate in order.

### Complete Wave 1 Skill Map (52 Skills)

| Area | Owning Skills | Primary `cs` / CLI Entry |
|---|---|---|
| **Onboarding & Routing (3)** | `setup-content-studio`, `studio-doctor`, `using-content-studio` | `cs setup`, `cs init`, `cs connect`, `cs doctor`, `cs keys`, `cs auth`, `cs config` |
| **Setup & Workspace (5)** | `run-content-pipeline`, `new-video-project`, `new-project`, `find`, `reindex` | `cs status`, `cs project new`, `cs recall`, `cs reindex`, `cs graph` |
| **Research (4)** | `research-creator-content`, `research-short-topics`, `research-video-angle`, `study-reference-video` | `cs study video`, `python3 -m tools.research.ideas.idea_bank`, `python3 -m tools.research.references.study_reference` |
| **Script & Timing (4)** | `write-video-script`, `write-short-script`, `review-video-script`, `narrate-and-integrate` | `cs review`, `cs transcribe`, `python3 -m tools.writing.scripts.validate_short_script` |
| **Visuals, Motion & Brand (5)** | `plan-video-visuals`, `plan-short-visuals`, `make-motion-graphics`, `design-explainer-motion`, `build-channel-brand` | `cs motion`, `python3 -m tools.motion.mmg` |
| **Assets & B-Roll (2)** | `produce-video-assets`, `gather-broll` | `cs crate`, `cs gen`, `cs sfx`, `python3 -m tools.assets.crate.app` |
| **Presenter & Likeness (3)** | `manage-presenter-avatar`, `make-avatar-video`, `evaluate-presenter-likeness` | `cs voice`, `cs presenter`, `python3 -m tools.presenter.avatar.render_avatar_lines` |
| **Edit & Review (5)** | `edit-youtube-video`, `edit-vertical-short`, `compose-editorial-short`, `video-editor`, `review-video-cut` | `cs media`, `cs review`, `python3 -m tools.editing.editorial.build_composition` |
| **Thumbnails, Packaging & Visual Posts (8)** | `package-video`, `design-video-thumbnail`, `review-video-thumbnails`, `find-short-moments`, `make-carousel`, `make-quadrant-chart`, `make-leaderboard-chart`, `make-bad-better-best` | `cs gen quote`, `python3 -m tools.thumbnails.checks.check_thumbnail`, `python3 -m tools.writing.posts.render_explainer` |
| **Social & Community (9)** | `social-derivatives`, `write-social-posts`, `social-story`, `social-reply`, `social-comment`, `social-dm`, `set-up-dm-offer`, `social-profile`, `social-humanize` | `cs dm`, `python3 -m tools.writing.posts.validate_post`, `python3 -m tools.writing.clean_text` |
| **Plan, Publish & Measure (4)** | `plan-content-month`, `track-content-calendar`, `publish-video`, `measure-video-performance` | `cs publish`, `cs analytics`, `cs studio` |

**Optional Wave 2 specialist skills (only if installed separately):** `direct-video`, `make-3d-shots`, `make-math-animation`, `make-reactive-effects`, `reverse-engineer-motion`, `index-footage`, `search-footage`, `recognize-people`, `analyze-footage-speech`, `edit-vlog`, `grade-video`, `compose-archive-story`. Never assume they are installed or invoke them when absent.

### Routing Discipline & Critic Handoffs

- **Process before production:** Route through `run-content-pipeline` when resuming a project so every earlier approval gate (`topic_and_angle`, `script`, `rough_cut`) holds before visuals, edits, or packaging begin.
- **Format-first routing:** Read `format` in `content-manifest.yaml` (`youtube-short`, `youtube-longform`, `standalone-post`, etc.) so Short and long-form rules never mix.
- **Independent critics:** Never review or approve your own draft — dispatch `content-researcher`, `content-scriptwriter`, `editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, or `thumbnail-critic` in clean context using your harness's subagent tool.
- **Authority order on conflict:** Creator's words in this conversation > workspace `AGENTS.md` > taste files (`DIRECTOR.md`, `brand/VOICE.md`, `brand/DESIGN.md`, format profiles) > `SKILL.md` > project files.

## Non-Negotiable Creator Guardrails

1. **Secrets stay out of chat:** Never ask for API keys, OAuth tokens, or passwords in chat, and never read `.env`. Direct the creator to run `cs keys set <provider>` or `cs connect <provider>` in their own terminal.
2. **Spend requires quote + explicit OK:** Paid generation (`cs gen`, `cs voice`, `cs presenter`, `cs study`, `cs transcribe`, or `tools.generation.generate`) is refused by the spend gate until cost is disclosed and the creator explicitly approves.
3. **Publishing requires explicit confirmation:** Never upload, post, schedule, or send external replies or DMs without passing `cs publish check` and receiving explicit creator confirmation before passing `--confirm-publish`.
4. **Script wording belongs to the creator:** Propose edits with clear reasoning and show every change; never silently rewrite or overwrite a locked `script.md`.
5. **Preserve source media:** Never delete or overwrite raw footage or released masters in `exports/master/`.
6. **Honest capability reporting:** Separate local/free workflows from BYO API key workflows clearly; never claim AI generation or automated publishing work without keys.

## Red Flags — Stop and Re-Route

| Rationalization | Reality |
|---|---|
| "I'll draft the script before reading `brand/VOICE.md`" | Read `DIRECTOR.md`, `brand/VOICE.md`, and the format profile first. |
| "I'll call a paid API directly with `curl` instead of `cs` / `tools.generation`" | Route through canonical spend-gated tools so quotes, ledgers, and dry-runs apply. |
| "I'll skip `cs publish check` and upload right away" | Run `cs publish check` first and wait for explicit creator confirmation. |
| "I'll ask them to paste their API key here to save time" | Secrets never touch chat. Have them run `cs keys set <provider>` in their terminal. |
| "I'll quietly polish locked script lines during assembly" | Script wording belongs to the creator. Propose edits; never overwrite a locked script unasked. |
| "I remember how this skill works — no need to load it" | Skills hold exact gates and CLI flags. Load the current `SKILL.md` before acting. |
| "Checks and the critic passed, so this stage is approved" | Checks and critics are evidence, never creator approval. Wait for explicit sign-off. |
| "Let me create a new project folder right away" | Run `cs recall "<topic>"` and `cs status` first so active work is never duplicated. |

## Platform Adaptation

Read the tool-mapping reference for your active harness before invoking skills, dispatching critics, or tracking checklists:

- Claude Code: [references/claude-code-tools.md](references/claude-code-tools.md)
- Antigravity: [references/antigravity-tools.md](references/antigravity-tools.md)
- Codex: [references/codex-tools.md](references/codex-tools.md)
- Cursor: [references/cursor-tools.md](references/cursor-tools.md)
- Gemini CLI: [references/gemini-tools.md](references/gemini-tools.md)
- Muse: [references/muse-tools.md](references/muse-tools.md)
- Pi: [references/pi-tools.md](references/pi-tools.md)
- Hermes Agent: [references/hermes-tools.md](references/hermes-tools.md)
