# Pi Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Pi, core tools use **lowercase** names (`read`, `write`, `edit`, `bash`), and subagent or todo tools are optional extensions.

## Action-to-Tool Mapping

| Content Studio action | Pi equivalent |
|---|---|
| Invoke a Content Studio skill | Read the skill's `SKILL.md` directly via `read` (from `.agents/skills/<name>/SKILL.md` or the installed plugin directory), or use an installed skill loader |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `read` |
| Create a new workspace file (`research/brief.md`, social drafts) | `write` |
| Edit an existing file (`script.md`, `content-manifest.yaml`) | `edit` |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `bash` |
| Search workspace notes, scripts, and banks | `bash` with `cs recall "<topic>"`, `rg`, or `find` (or installed grep/find extensions if present) |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `subagent` from the optional `pi-subagents` package if installed; otherwise run the rubric sequentially inline (see below) |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | An installed todo/task extension if present; otherwise a markdown checklist in `projects/<id>/TODO.md` updated with `write` / `edit` |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | Present crisp numbered choices directly in chat and wait for the creator's reply before crossing approval gates |

## Lowercase Tool Names

- Pi exposes lowercase `read`, `write`, `edit`, and `bash`. Never emit capitalized tool names (`Read`, `Write`, `Edit`, `Bash`, `Task`, `TodoWrite`) when executing Content Studio skills on Pi.

## Optional Subagents (`pi-subagents`) & Checklists

- **Subagents:** Pi core does not ship a built-in subagent tool. When the optional `pi-subagents` package is installed, use its `subagent` tool (single-agent, chain, parallel, or forked-context) to dispatch independent critics (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) with clean context. If no subagent extension is installed, never fabricate a `Task` or `Agent` call — execute the critic rubric sequentially in-session and note clearly that it ran inline.
- **Checklists:** Pi core does not ship a built-in todo tool. If a task/todo extension is installed, use it; otherwise track stage gates in a project-local `TODO.md` or plan checklist via `write` / `edit`.

## Instructions File & Secrets

- Workspace rules live in `AGENTS.md`.
- Never open `.env` with `read` or run interactive secret prompts through `bash`. Direct the creator to run `cs keys set <provider>` or `cs auth <platform>` directly in their own terminal.
