# Muse Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Muse, those actions map to the native tools below.

## Action-to-Tool Mapping

| Content Studio action | Muse equivalent |
|---|---|
| Invoke a Content Studio skill | `read_skill` (pass the skill id or path from your skill catalog) or `read_file` on `skills/<name>/SKILL.md` |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `read_file` |
| Create a new workspace file (`research/brief.md`, social drafts) | `write_file` |
| Edit an existing file (`script.md`, `content-manifest.yaml`) | `edit_file` |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `bash` |
| Search workspace file contents and paths | `search` (with `glob` for filename patterns) or `bash` with `cs recall "<topic>"` |
| Web research (`content-researcher`, primary source checks) | `web_search`, `web_fetch` |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `subagent_spawn` with the filled role prompt and sanitized artifact paths |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `write_todos` (one item per checklist step; fallback to a markdown task file via `write_file` / `edit_file` if unavailable) |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | `request_user_input` |

## Instructions File & Skill Loading

- Workspace rules live in `AGENTS.md` (or `CLAUDE.md` where configured).
- Load skills with `read_skill` using the catalog id, or fall back to `read_file` on the plugin's `skills/<name>/SKILL.md`.
- Inside a workspace with `creator.json`, the `SessionStart` plugin hook injects activation context automatically — do not re-load `using-content-studio` when it is already active.

## Subagent Dispatch & Task Tracking

- Before calling `subagent_spawn` for `editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, or `thumbnail-critic`, fill every path and rubric placeholder from `agents/<name>.md` and omit author rationale so the review stays blind.
- If `subagent_spawn` is unavailable in the current session, do not invent tool calls — run the critic rubric inline and tell the creator it ran in-session.
- Track multi-step workflows with `write_todos` (`in_progress` / `completed` as each gate passes).

## Creator Approvals & Secrets

- Use `request_user_input` at every human gate: angle lock, script lock, paid `--yes` generation (`cs gen`, `cs voice`, `cs presenter`), and live `--confirm-publish` uploads.
- Never inspect `.env` with `read_file` or ask for credentials via `request_user_input`; direct the creator to run `cs keys set <provider>` or `cs auth <platform>` in their own terminal.
