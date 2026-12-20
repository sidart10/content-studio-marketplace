# Hermes Agent Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Hermes Agent, those actions map to the native tools below.

## Action-to-Tool Mapping

| Content Studio action | Hermes Agent tool |
|---|---|
| Invoke a Content Studio skill | `skill_view("content-studio:<skill-name>")` (or check `skills_list`); fall back to `read_file` on the plugin's `skills/<skill-name>/SKILL.md` if not indexed yet |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `read_file` |
| Create a new workspace file (`research/brief.md`, social drafts) | `write_file` |
| Edit an existing file (`script.md`, `content-manifest.yaml`) | `patch` |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `terminal` |
| Search workspace file contents | `search_files` (or `terminal` with `cs recall "<topic>"`) |
| Find workspace files by name | `terminal` with `find` |
| Web research (`content-researcher`, primary source checks) | `web_search(query=...)`, `web_extract(urls=[...])` |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `delegate_task(goal=..., context=..., role="leaf")` |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `todo` (or `hermes kanban` CLI for cross-agent task boards when configured) |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | Present crisp numbered options directly in chat (or use the host's prompt tool if exposed) and wait for the creator's reply |

## Instructions File & Skill Fallback

- Workspace rules live in `AGENTS.md` in the creator workspace root, alongside global preferences in `~/.hermes/SOUL.md`.
- Invoke Content Studio skills via `skill_view` using the plugin-qualified name (for example `skill_view("content-studio:write-short-script")` or `skill_view("content-studio:make-motion-graphics")`).
- If `skill_view` cannot find a newly installed skill yet, read its `SKILL.md` directly:
  ```text
  read_file(path="~/.hermes/plugins/content-studio/skills/<skill-name>/SKILL.md")
  ```
  using the single flagship `content-studio` plugin folder.

## Critic Dispatch, Checklists & Secrets

- Dispatch blind critics (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) with `delegate_task(goal=..., context=..., role="leaf")`, passing only the rubric from `agents/<name>.md`, taste-file pointers, and sanitized artifact paths. If `delegate_task` is unavailable, run the critic pass inline instead of fabricating tool calls.
- Use `todo` for in-session stage checklists; treat generic `TodoWrite` mentions in cross-harness docs as `todo`.
- Never open `.env` with `read_file` or accept API keys in chat; have the creator run `cs keys set <provider>` or `cs auth <platform>` directly in their own terminal.
