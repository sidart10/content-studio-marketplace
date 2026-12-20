---
type: reference
description: Shared delegation and handoff contract for content research, scriptwriting and independent editorial review in Claude Code.
tags: [agents, research, writing, review, claude]
---

# Editorial subagents

The main agent is the creator's creative director and coordinator. It maintains the brief, decisions and series order,
consolidates questions, and owns final delivery. Delegate a bounded job when separate research context, writing
work or independent review is useful. Do not run all three agents for every small edit. Research precedes writing
where factual gaps matter; the reviewer runs after a candidate exists. Parallelize independent research scopes,
not competing edits to one script. No child delegation from these roles.

## Start every assignment

Locate the repository root by `AGENTS.md` and `studio-plugin/` even when launched from a nested project folder.
Read root `AGENTS.md`, this contract and `studio-plugin/references/editorial-request-contract.md`. For a live project, read its AGENTS.md,
manifest and Content Creation Area rules. Taste files govern creative choices. A skill is the method, not expanded
permission. Skills that normally write bank records, create projects, advance phases or lock scripts do not grant
a child authority to perform those actions. Return proposed actions to the parent when outside assigned scope.

The parent supplies:

- Task and requested artifact, content format, viewer question and the creator's verbatim take where available.
- Existing project or explicit scratch/eval context; input paths and exact version/hash of a revision candidate.
- Agreed angle, series order, constraints, approved wording and explicit authorizations. Do not infer permission
  from a peer's summary or from a generic “continue” detached from its original artifact.
- Evidence/source paths, unknowns, relevant skill and allowed output paths. Assign a separate scratch output per
  worker by default; the parent integrates it. Never use a live video as a skill-improvement test bed.
- Whether network access, local scratch audio and particular tool calls are in scope. Paid generation, posting,
  scheduling and messaging require the user's applicable authorization; do not read `.env` directly.

If an input is missing, do useful independent work and return the specific question to the parent. Do not repeat
questions the supplied conversation already answers or pretend a missing approval exists.

Before applying a returned revision, the coordinator recomputes the canonical input hash and compares it with the
worker's recorded input hash. If it changed, do not overwrite or silently merge: reconcile against the new version
and review the resulting diff. The independent reviewer must see the exact resulting candidate, not a stale copy.

## Fixed-evidence eval assignments

The parent must identify eval mode and provide the frozen context root, case request/evidence, output directory
and reviewer rubric (reviewer only). In this mode, resolve skill/taste/request-contract reads against the frozen
context, not the live workspace; a missing frozen dependency is a reported limitation. Root operational safety
rules still apply, but live projects, banks, memory and external sources are not creative evidence for the case.
Do not perform live research, bank writes, audio generation or production actions. The practice prompt's text-only
output contract replaces production packet delivery; it cannot grant approval. Report frozen skill paths actually
used, candidate hashes and unassessed checks. The parent must snapshot the role and this contract too when comparing
agent configurations; the current writing workflow prep does not yet freeze agent definitions automatically.

## Portable skill loading

Canonical skills are `studio-plugin/skills/<name>/SKILL.md`; `.claude/skills` links there.
Select only the relevant route from the role. Use the host's Skill tool when exposed, or read the canonical file
and follow its referenced steps with available host tools. Resolve relative paths from that skill's directory.
Missing tools or connectors are a reported limitation, not permission to fabricate evidence or quietly replace
a requested provider. For signed-in web research follow root browser/tool routing. Host permissions always apply.

Claude agent files deliberately omit a tool allowlist so the selected skills can access the parent's permitted
MCP/browser tools. `disallowedTools` blocks Agent/Task nesting. File-write scope and production restrictions here
are behavioral instructions, not a filesystem sandbox. No agent file enables tools absent from the host.

## Return one handoff

Return status (complete / partial / blocked), the result and artifact paths, inputs and candidate hashes when
applicable, skills used, evidence and checks performed, unresolved issues, and the next parent action. Say exactly
which checks were not run. Script handoffs include change lists and free read-along status; a draft in scratch is
not a completed user delivery. Reviews are advisory and cannot replace the creator's approval or required production gates.

For cost awareness report model/provider if known, elapsed time, tool calls/retries and billed usage only when
host receipts expose them. Missing tokens or cost are **unknown**, never zero. The coordinator collects host usage
receipts for generation and review separately; this contract does not install automatic cost metering.

## Activation and compatibility

- Claude Code: `.claude/agents/<name>.md` links to the canonical role. Open/reload the project session and inspect
  `/agents` for `content-researcher`, `content-scriptwriter` and `editorial-reviewer`.
- Claude Desktop: use its **Code tab** with this local repository. This does not install agents into ordinary
  Claude Chat, Cowork, or an unrelated cloud checkout. A cloud/worktree session needs the files in its checkout.
- Codex: support was removed on 2026-11-17 (issue 17); the `.codex/agents/*.toml` adapters and `.agents/` links
  are gone. Re-adding a host means new adapters that point at these canonical roles, not copies.
- Cursor: its documented compatibility loader reads `.claude/agents/`; skills are discovered from `.claude/skills/`. The shared role name/description and `model: inherit` match documented Cursor fields.
  Cursor does not document Claude's `disallowedTools` field as an enforcement mechanism: the no-nesting rule in
  the shared instructions remains behavioral there. Discovery, symlink handling and tools need a fresh-session
  smoke test; no separate `.cursor` copies or settings were installed.
- Pi (the Pi coding agent, formerly badlogic/pi-mono): skills support `.agents/skills/`, which this repo no longer provides. The official example
  subagent extension discovers `.pi/agents/*.md` only with project/both scope enabled; merely adding
  `.claude/agents` is not Pi registration. A Pi adapter should omit `model` to inherit the parent rather than
  copying Claude's literal `model: inherit`, and should use Pi tool names. It should read our canonical role body
  and shared contract, not duplicate them. No Pi extension or adapters are installed by this change. Connector,
  browser and hook availability must be checked separately; agent portability is not production-tool parity.

Try: “Use content-researcher to check these claims and return an evidence brief; do not draft yet.” Then:
“Use content-scriptwriter for the approved outline and evidence. Preserve this series order.” Finally:
“Use a fresh editorial-reviewer on this exact draft; return findings without editing it.”

## Research basis (checked 2026-11-16)

- [OpenAI custom subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents): standalone TOML agent
  definitions, required fields, and inheritance of skills, permissions, provider and MCP servers.
- [Claude custom subagents](https://code.claude.com/docs/en/sub-agents): Markdown/YAML project agents, inherited
  model/tool configuration, skill loading and optional preloading. We use selective loading to avoid injecting
  both Short and long-form workflows into every writer task.
- [Claude Code Desktop](https://code.claude.com/docs/en/desktop): Code-tab sessions and shared local configuration.
- [Cursor subagents](https://cursor.com/docs/subagents) and [skills](https://cursor.com/docs/skills): compatibility
  locations, inherited model field and skill discovery.
- [Pi subagent extension example](https://github.com/earendil-works/pi/tree/main/packages/coding-agent/examples/extensions/subagent)
  and [Pi skills](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/docs/skills.md): extension-based
  agent discovery, project scope, model omission for inheritance, and shared skill locations.

Installation checks verify files, syntax and links. A fresh-host discovery check and a practice assignment are
separate from installation; no creative-quality or cost improvement follows merely from adding agent definitions.
