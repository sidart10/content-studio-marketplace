# Cursor Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Cursor Agent / IDE, those actions map to the native tools below.

## Action-to-Tool Mapping

| Content Studio action | Cursor equivalent |
|---|---|
| Invoke a Content Studio skill | Read the skill's `SKILL.md` directly via `Read` (skills live under `.agents/skills/<name>/SKILL.md` or the installed plugin directory; workspace rules mirror into `.cursor/rules/`) |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `Read` |
| Create a new workspace file (`research/brief.md`, social drafts, storyboard specs) | `Write` |
| Edit an existing file (`script.md`, `content-manifest.yaml`, `brand/VOICE.md`) | `StrReplace` |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `Shell` |
| Search workspace file contents | `Grep` (or `Shell` with `cs recall "<topic>"`) |
| Find workspace files by name or path pattern | `Glob` |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | Subagent / `Task` tool when exposed in your Cursor version; otherwise run the critic rubric as a clean-slate pass (see below) |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `TodoWrite` when exposed, or a markdown checklist in the active project folder |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | `AskQuestion` when exposed, or concise numbered choices in chat |

## Editing & Script Integrity

- Always prefer `StrReplace` over `Write` when updating `script.md` or `content-manifest.yaml` so diffs stay tight and the creator can verify every changed word before approving.
- Never overwrite a locked `script.md` without explicit creator confirmation.

## Independent Critic Dispatch

- When your Cursor build exposes a subagent tool (`Task` / subagent), pass the rubric from `agents/<name>.md` plus only the sanitized artifact paths so blind critics (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) evaluate without drafting context.
- If no subagent tool is exposed in your current Cursor mode, do not fabricate a tool call: re-read the rubric and target files fresh, execute the critique strictly against the evidence, and note clearly to the creator that the check ran in-session.

## Workspace Hygiene & Secrets

- Workspace instructions live in `AGENTS.md` and `.cursor/rules/`.
- Keep heavy media directories (`assets/`, `exports/`, raw footage) ignored in `.cursorignore` / `.gitignore` so `Grep` and `Glob` remain fast.
- Never ask the creator to paste API keys or OAuth tokens into Composer/Agent chat, and never open `.env` with `Read`. Have the creator run `cs keys set <provider>` or `cs auth <platform>` directly in Cursor's integrated terminal.
