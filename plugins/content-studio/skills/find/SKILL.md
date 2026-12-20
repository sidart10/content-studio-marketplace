---
name: find
description: >-
  Recall layer for the second brain, by OKF progressive disclosure: frontmatter first (the catalog of every note's type, description and tags), then the folder's index.md, then only the files worth opening. Searches `<workspace.root>/<workspace.resources>/` (research, banks, design systems), `<workspace.projects>/`, `<workspace.areas>/`, `<workspace.archive>/` and the Inbox with `tools/workspace/recall.py`, ranks and optionally synthesizes matches with file citations. Use whenever the user asks to recall existing knowledge or locate something before making new content — "do I have anything on X", "what do I know about Y", "where did we put Z", "search my notes for W", "is there a project for V", "/find <topic>". Trigger broadly on recall language even when the user doesn't say "find". For a clip, photo or sound from the creator's own footage use search-footage; recall points there.
allowed-tools: Read Bash AskUserQuestion
---

# find

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Unified recall across the second brain, done the OKF way: **read the cheapest layer that can answer, and open a file only once you know it is the right one.**

1. **Frontmatter.** `/reindex` writes a catalog of every note's frontmatter (`type`, `title`, `description`, `tags`) plus tags derived from where the note lives (bucket, project id, the project's format and Area, the concept folders on its path) to `.state/okf/catalog.jsonl`. The configured Claude `okf_regen` Stop hook keeps it fresh; Codex and other sessions without that hook run `/reindex` manually after changes. Recall searches only this first: no note is opened.
2. **`index.md`.** For the folders the best hits sit in, recall prints their generated `index.md` rows, showing which notes, files and subfolders sit beside the hit.
3. **The file.** Only then `Read` the one to three files that answer the question. File bodies are searched (markdown, YAML and JSON, git-ignored files skipped) only when layers 1–2 come up short, and recall prints the matching lines, never whole files.

**Before you begin: read the Configuration section in `workspace/AGENTS.md`.** Path tokens like `<workspace.resources>` resolve from there; don't hardcode.

## When to use

Trigger phrases (broad: recall is the pattern, not the literal command):

- "do I have anything on X" / "what do I have on X" / "what do I know about X"
- "where did we put X" / "where is the X for Y"
- "find my notes on X" / "search for X" / "any research about X"
- "is there a project for X" / "any project related to X"
- before creating a project, post, idea or research note: "has this been done already?"
- "/find X" / "/find"

Do NOT trigger for:
- A specific known filename: Read it directly.
- Web search: use `WebSearch` / `WebFetch`.
- Code search inside `studio-plugin/` or an app repo: use Grep directly.
- A clip, photo, line or sound from the creator's own shoots: if the optional Wave 2 `search-footage` skill is installed, use it to search the footage bank.

## Process

### Step 1: Get the topic

If the invocation includes a query (e.g. `/find memory video hooks` or "what do I have on Test & Compare?"), use it. Otherwise ask in plain chat: *"What topic? I'll search projects, resources, areas, archive and the inbox."* Subagent runs (no `AskUserQuestion`) take the topic from the prompt and default to synthesis when there are more than 2 strong matches.

### Step 2: Run recall

```bash
python3 -m tools.workspace.recall search "<topic>"
```

Options: `--deep` always searches file bodies too; `--json` gives the same result for other skills; `--limit N` (default 15); `--min-strong N` (body search runs when fewer strong hits than this, default 3).

What it does, so you can read its output:
- **Terms.** Stopwords dropped ("do I have anything on the memory video's hooks" → `memory, video, hooks`).
- **Scope.** When two or more terms name one project or bundle (`memory` + `video` → `VID-YYYY-MM-example`), that bundle is the scope and the remaining terms (`hooks`) are searched inside it first, then everywhere.
- **Layer 1 ranking.** Each term scores the best field it hits, weighted by how rare the term is across the catalog:

  | Field | Weight |
  |---|---|
  | hand tags | 4 |
  | title, description | 3 |
  | derived tags, type | 2 |
  | path | 1 |

  A note matching every term beats one matching a single term many times. The exact phrase in the title or description adds a bonus; so does recency (30 days). Archive and parked (`_archive`, `_snapshots`) notes rank lower. `*` marks a **strong** hit: every term matched, at least one in tags, title or description.
- **Layer 2.** The `index.md` rows of the top three hits' folders.
- **Layer 3.** Body search, run only when layer 1 has fewer than `--min-strong` strong hits. Files must contain every term; they rank by term hits, exact phrase first; notes come before data files on ties.
- **Banks.** For b-roll, sounds, ideas, graphics, hooks or titles, it prints the bank's own search command (`python3 -m tools.assets.broll.broll_bank find`, `python3 -m tools.audio.catalog.sound_bank shortlist`, `python3 -m tools.research.ideas.idea_bank find --semantic`, `python3 -m tools.motion.explainer.graphics_bank find --semantic`, `python3 -m tools.writing.scripts.hook_bank patterns`, `python3 -m tools.packaging.title_bank patterns`; plus the footage bank command if the optional Wave 2 footage bank is installed). Run the one that fits; recall never runs them.

If it says there's no catalog, run `bash tools/workspace/reindex.sh` once (2–3 seconds) and run recall again.

### Step 3: Show the ranked list

Relay recall's layer 1 list (path, type, date, description), at most 15, with the breakdown by bucket:

```
Found N matches for "<topic>" (scope: <bundle> if any):

  1. <relative-path>   <type>   <YYYY-MM-DD>   <description>
  ...

Breakdown: K resources · L projects · M areas · P archive · Q inbox
```

Paths are relative to `workspace/` so they can be read directly. If the only matches are in the archive, say so: *"Note: only archived matches — nothing live."* Add the useful layer 2 or 3 lines when they show something the list doesn't (a sibling file, a YAML field, a bank command).

### Step 4: Ask what next

`AskUserQuestion`: `synthesize` (read the top matches and summarise with citations), `read` (one match in full), `done`. Skip the question and synthesize directly when there are only 1–2 strong matches, or in a subagent.

### Step 5: Synthesize (if chosen)

Read **only the files recall pointed to**: the strong hits, at most five, plus a body-layer file when its matching lines are the answer. Read them in parallel. Don't open whole folders. Then produce:

```markdown
## Synthesis: "<topic>"

### Key points
- <bullet>  *(source: <relative-path>)*

### Connections
- <X relates to Y because Z>  *(sources: <a>, <b>)*

### Open questions / contradictions
- <surface explicitly if sources disagree>

### Where to dig deeper
- `<relative-path>` — <one sentence on why this is the richest source>
```

**Citation rule:** every factual claim ends with `*(source: <path>)*`. If sources contradict, surface it under "Open questions / contradictions" rather than silently picking one.

### Step 6: Empty result

```
No matches for "<topic>" across the second brain.

You might want to:
- Start a project:        /new-project   (if this is becoming work)
- Try a related term:     <1-2 word-stem variants>
```

A thin layer 1 with hits only in layer 3 means those notes lack frontmatter. Mention it; those notes need `type`, `description` and `tags` added (by hand when a note is touched; there is no backfill script yet, see `PROJ-YYYY-MM-channel-system/workspace-cleanup-2026-10-26.md`).

### Step 7: Stop

Recall is read-only. Don't edit files, rebuild indexes, commit, or propose unrelated next actions. Report a stale or missing catalog; use the explicit `/reindex` workflow when a refresh is needed. Claude's configured Stop hook refreshes after workspace changes; Codex and other sessions without that hook use the manual refresh.

## Other skills calling recall

Dedup checks (`new-video-project`, `new-project`, `write-social-posts`, `research-short-topics`) run `python3 -m tools.workspace.recall search "<topic>" --json` and read `frontmatter` (strong hits) and `scope`. A strong hit in `1-Projects/` means "this may already exist": show it to the creator before creating anything.

## Failure modes

| Symptom | Cause | Fix |
|---------|-------|-----|
| "No frontmatter catalog yet" | `/reindex` never ran on this machine | `bash tools/workspace/reindex.sh`, then rerun |
| Only body hits, no frontmatter hits | The notes lack `description`/`tags` | Answer from the body lines; mention that they need frontmatter |
| `rg` missing | Bare system | `brew install ripgrep` (layer 3 only; layers 1–2 still work) |
| Too many weak hits | Generic topic ("AI", "video") | Show the strong ones; suggest a narrower phrase or a project name |
| All matches archived | Topic is dormant | Say so, then offer to dig in or start fresh |
| Configuration values missing | Fresh fork | *"Configuration section in workspace/AGENTS.md not populated. Fill it in first."* |

## Output format

**Default (list only):** the ranked list from Step 3, ending with the breakdown line.
**Synthesize mode:** the markdown block from Step 5 with citations on every claim.
**Empty:** the block from Step 6.

Keep these formats stable: other skills look for the `## Synthesis:` header and `*(source: ...)*` citations.

Self-test (also run by `python3 -m tools.testing.run_all`): `python3 -m tools.workspace.recall --self-test`.
