# Claude Code Tool Mapping

Claude Code is the reference harness for Content Studio plugins. Skills describe actions in platform-neutral terms; on Claude Code they map to the tools below.

## Action-to-Tool Mapping

| Content Studio action | Claude Code tool |
|---|---|
| Invoke a Content Studio skill | `Skill` (for example `Skill("content-studio:write-short-script")`) |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `Read` |
| Create or edit workspace files (`research/brief.md`, `script.md`, social drafts) | `Write` (new files), `Edit` (targeted edits that preserve creator wording) |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `Bash` |
| Search workspace notes, scripts, and banks | `Grep` (contents), `Glob` (paths), or `Bash` with `cs recall "<topic>"` |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `Agent` (referencing the plugin agent definition or passing the filled rubric) |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `TodoWrite` or `TaskCreate` / `TaskUpdate` |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | `AskUserQuestion` |

## Instructions File & Hook Activation

- Workspace rules live in `AGENTS.md` (or `CLAUDE.md` when configured).
- The `SessionStart` hook activates automatically only when `creator.json` exists in the current directory or `CONTENT_STUDIO_WORKSPACE`; outside Content Studio workspaces it exits silently.

## Independent & Nested Critic Dispatch

- Always dispatch critics (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) through a fresh `Agent` call so the reviewer never shares drafting context with the author.
- **Optional nested orchestration for large multi-beat pipelines:** Claude Code supports nested subagents (up to three layers below the main conversation by default; controlled by `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`). When running an end-to-end multi-beat or multi-critic batch and the creator asks to conserve main-session model budget, you may dispatch one mid-tier orchestrator via `Agent` that spawns isolated specialist and critic children on disk.
- Relay every critic verdict, must-fix finding, and spend/publish check verbatim to the creator in the main session — never collapse rulings or approve stages inside a nested subagent.
- Never nest a single standalone review; dispatch the critic directly via `Agent`.

## Secrets & Approvals

- Never read `.env` with `Read` or pass secrets through `Bash`. Ask the creator to run `cs keys set <provider>` or `cs auth <platform>` directly in their own terminal.
- Use `AskUserQuestion` (or a clear summary + confirmation turn) before any `--yes` spend command or `--confirm-publish` upload.
