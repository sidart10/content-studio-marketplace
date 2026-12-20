# Codex Tool Mapping

Content Studio skills describe actions in platform-neutral terms. On Codex (CLI and Codex App), those actions map to the tools below. Always trust your active tool list over any static table when multi-agent V2 and V1 sessions differ.

## Action-to-Tool Mapping

| Content Studio action | Codex equivalent |
|---|---|
| Invoke a Content Studio skill | Select the skill from your loaded skill catalog (`.agents/skills/` or `~/.agents/skills/`), or read its `SKILL.md` directly |
| Read taste, manifest, or script files (`DIRECTOR.md`, `brand/VOICE.md`, `content-manifest.yaml`) | Native file read tool or read-only shell command |
| Create or edit workspace files (`research/brief.md`, `script.md`, social drafts) | `apply_patch` (preferred for minimal, reviewable diffs on scripts and manifests) |
| Run `cs` CLI commands (`cs doctor`, `cs status`, `cs media`, `cs motion`, `cs publish`) | Shell / exec tool (`exec_command` / `shell_command`) |
| Search workspace notes, scripts, and banks | `cs recall "<topic>"` or `rg` via shell |
| Dispatch an independent specialist or critic (`editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`) | `spawn_agent` with `{fork_turns: "none"}` (plus `followup_task` for fix rounds and `wait_agent` when idle) |
| Track multi-step production checklists (stage gates, edit passes, review rounds) | `update_plan` when exposed, or a markdown checklist inside the active project folder |
| Ask the creator a structured choice question (angle pick, visual style, spend/publish confirmation) | `request_user_input` when exposed, or concise numbered options in your reply |

## Subagent Dispatch Rules (V2 Multi-Agent)

- **Always isolate context with `fork_turns: "none"`:** The default `"all"` copies your full transcript into the child, leaking drafting bias to blind critics and rejecting `model`, `reasoning_effort`, and `agent_type` overrides. Always pass `fork_turns: "none"` when spawning `editorial-reviewer`, `writing-critic`, `motion-critic`, `cut-reviewer`, `thumbnail-critic`, or specialist workers.
- **Explicit model and effort routing:** Pass both `model` (chosen from your active V2 spawn allowlist — never copy stale model names) and `reasoning_effort` explicitly on every `spawn_agent` call so effort never silently resets. On Codex 0.145+, attach role files from `~/.codex/agents/` via `agent_type`.
- **Fix rounds via `followup_task`:** Resume an existing specialist child with `followup_task` instead of spawning a duplicate; V2 reloads evicted children transparently.
- **Lifecycle:** V2 automatically evicts finished children and has no `close_agent`. Only close reviewers/workers explicitly if your session exposes V1 `close_agent`.

## Waiting on Children (`wait_agent`)

- `wait_agent` is an event subscription, not a poll — it wakes immediately when a child posts to your mailbox.
- Never stack short-timeout polls. Keep doing local workspace work while children run; when genuinely idle with outstanding critics or workers, wait in a single bounded stretch (`timeout_ms` `300000`–`600000`, i.e., 5–10 minutes), then check `list_agents` if a stretch times out.

## Sandbox, Instructions & Secrets

- Workspace rules live in `AGENTS.md`.
- Interactive credential setup (`cs keys set <provider>`, `cs auth <platform>`) and live network commands (`cs gen`, `cs voice`, `cs publish`) should run in the creator's local terminal (or with explicit approval outside restricted sandboxes). Never ask the creator to paste keys in chat.
