# Antigravity Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Antigravity (CLI `agy` and IDE), those actions map to the native tools below. Trust your active tool list if names differ slightly across releases.

## Action-to-Tool Mapping

| Content Studio action | Antigravity equivalent |
|---|---|
| Invoke a Content Studio skill | Read the skill's `SKILL.md` directly with `read_file` when no native `Skill` tool is exposed (skills live under `.agents/skills/<name>/SKILL.md` or the installed plugin directory) |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `read_file` |
| Create or edit workspace files (`research/brief.md`, `script.md`, social drafts) | `write_file` (new files) and `edit_file` (targeted edits; or `write_to_file` / `replace_file_content` / `multi_replace_file_content` where those names are exposed) |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `run_command` |
| Search workspace notes, scripts, and banks | `run_command` with `cs recall "<topic>"` or `rg` (or `grep_search` / `find_by_name` when exposed) |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `invoke_subagent` with built-in `TypeName`: `self` for full-capability edits/renders, `research` for read-only verification; communicate results via `send_message` |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `update_steps` when exposed, or a markdown **task artifact** written with `write_file` (`ArtifactMetadata`) and updated as steps finish. **NOT `manage_task`** (see below) |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | Present concise numbered choices directly in your reply (or use the host's structured question tool if exposed) and wait for the creator's reply |

## Task Tracking vs. `manage_task`

- **`manage_task` is NOT a todo or checklist tool.** It manages background shell processes (`list`, `status`, `send_input`, `kill`).
- To track a multi-step Content Studio workflow (for example: research -> angle approval -> script draft -> independent review -> cut QA -> packaging), use `update_steps` if exposed, or maintain a markdown task artifact via `write_file` / `edit_file` with `- [ ]` / `- [x]` items and re-read it when conversations grow long.

## Subagent Dispatch & Reactive Wakeup

- Launch specialists and critics with `invoke_subagent` (`TypeName: "self"` or `"research"`). Embed the full rubric from `agents/<name>.md` and only the sanitized artifact paths in `Prompt` so blind critics (`writing-critic`, `motion-critic`, `editorial-reviewer`) never inherit drafting bias.
- Subagents run asynchronously and wake you automatically via `send_message` when done. Never poll them in a loop or run shell `sleep` waits.

## Instructions File, Hooks & Secrets

- Workspace rules live in `AGENTS.md`.
- The `SessionStart` hook supports `--antigravity` (reading `cwd` / `workspacePaths` from stdin JSON) and injects activation context only when `creator.json` is present.
- Never inspect `.env` with `read_file` or accept API keys in chat; direct the creator to run `cs keys set <provider>` or `cs auth <platform>` in their own terminal.
