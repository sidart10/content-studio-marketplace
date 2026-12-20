# Gemini CLI Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Gemini CLI, those actions map to the native tools below.

## Action-to-Tool Mapping

| Content Studio action | Gemini CLI equivalent |
|---|---|
| Invoke a Content Studio skill | `activate_skill` |
| Read a single taste, manifest, or script file | `read_file` |
| Read multiple workspace files at once (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | `read_many_files` |
| Create a new workspace file (`research/brief.md`, social drafts) | `write_file` |
| Edit an existing file (`script.md`, `content-manifest.yaml`) | `replace` |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | `run_shell_command` |
| Search workspace file contents | `grep_search` (or `run_shell_command` with `cs recall "<topic>"`) |
| Find files or list project directories | `glob`, `list_directory` |
| Web research (`content-researcher`, primary source checks) | `google_web_search`, `web_fetch` |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `invoke_agent` with `agent_name: "generalist"` (also invocable via `@generalist` chat syntax); call multiple in parallel for independent checks |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `tracker_create_task`, `tracker_update_task`, `tracker_get_task`, `tracker_list_tasks`, `tracker_add_dependency`, `tracker_visualize` (or `write_todos` when exposed) |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | `ask_user` (text, single-select, or multi-select) |

## Instructions File & Skills Discovery

- Gemini CLI loads **`GEMINI.md`** hierarchically (`~/.gemini/GEMINI.md` and workspace/ancestor `GEMINI.md`; also read `AGENTS.md` when present in a Content Studio workspace).
- User-level skills live in **`~/.agents/skills/`** (takes precedence) or **`~/.gemini/skills/`**.

## Critic & Specialist Subagent Dispatch

- Read the role instructions from `agents/<name>.md` (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`, `content-researcher`, `content-scriptwriter`), fill all artifact paths and review criteria, and call `invoke_agent(agent_name="generalist", prompt=...)`.
- For blind reviews, pass only sanitized artifact paths and taste pointers — never include drafting rationale.
- Issue multiple `invoke_agent` calls in the same turn for independent checks (for example, parallel caption lint and pairwise hook critique); keep dependent lifecycle stages sequential. Subagents return results via `complete_task`.

## Additional Gemini CLI Tools & Secrets

- Optional MCP integrations use `list_mcp_resources` and `read_mcp_resource` when configured, with full local browser fallback (`cs crate serve`, `cs review`).
- Use `enter_plan_mode` / `exit_plan_mode` when outlining a multi-video campaign before mutating workspace files.
- Never open `.env` with `read_file` or request keys via `ask_user`; direct the creator to run `cs keys set <provider>` or `cs auth <platform>` in their own terminal.
