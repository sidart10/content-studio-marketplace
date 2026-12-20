---
name: reindex
context: fork
description: Rebuild machine-generated OKF `index.md` files or audit the grandfathered code-repository index. Use for "/reindex", "rebuild the indexes", "regenerate index.md", "the project index is stale", "sync indexes", "check for orphan repos", or "audit code repos". Default mode deterministically rebuilds every index in the workspace (bucket roots, Projects, Areas, Resources, Archive), listing notes, media and data files, and deletes orphaned ones. Code-index audit mode compares `<workspace.coding>` with `<indexes.code_projects>` and changes that markdown table only after explicit approval.
allowed-tools: Bash Read Edit AskUserQuestion
---

# reindex

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Regenerates the OKF `index.md` files across the workspace. Each `index.md` is a **machine-generated, never-hand-edited** view of everything in its folder: markdown notes (OKF `type` and one-line `description` from frontmatter), every other file (audio, images, JSON, databases) with its kind and size, and each subfolder with what it holds (`62 files (mp3 32, wav 30)`). It answers "what already exists here and where do new files go" cheaply, which is the fix for the file-recreation problem (OKF Pass 7, 2026-06-28).

**Why this doesn't violate decision #15 ("no static INDEX file"):** #15 banned *hand-maintained* index files because they drift. A machine-generated index is a derived cache of the folder's contents — it cannot drift, it just gets regenerated. #15 was amended 2026-06-28 to permit machine-generated indexes only. Every `index.md` carries an `AUTO-GENERATED` header; the generator refuses to clobber any `index.md` that lacks it (so a human-authored one is surfaced, never overwritten).

## When to use

- After adding, moving or renaming files. The configured Claude Stop hook refreshes indexes and recall after workspace changes. Run the command manually in sessions without that hook.
- When an `index.md` looks stale or `python3 -m tools.workspace.workspace_status` reports `index_status.fresh: false`.
- `/reindex` with no args = full workspace rebuild (about 2 seconds).
- `/reindex code-audit` or "sync indexes" = audit the grandfathered code index; do not generate OKF files.

## Process

The runner is `tools/workspace/reindex.sh` and calls `tools/workspace/okf-index.mjs`.

### Default — full rebuild (no args)

```bash
bash tools/workspace/reindex.sh
```

One pass over `<workspace.root>`: a shallow index at each bucket root (`0-Inbox/`, `1-Projects/`, `2-Areas/`, `4-Resources/`, `5-Archive/`) and a recursive rebuild of every child of `1-Projects/`, `2-Areas/`, `4-Resources/` and `5-Archive/` as its own bundle. The Inbox is staging, so only its root is indexed. It also deletes generated indexes that no longer belong (see Orphans). `tools/workspace/workspace_status.py` checks exactly this scope (`reindex.sh --check` prints the same report).

### Which folders get an index

- A folder gets one when it holds markdown notes, subfolders, or nested repos. A leaf folder of only media or data (`sound-library/sfx/dog/`, a render folder) gets none: its parent lists it with its file counts by type, and the files themselves are one `ls` away (the sound library is also searchable through `sound-bank/catalog.md` and Crate).
- **Data folders.** A folder with no loose files of its own, no notes anywhere below it and 30+ folders below it (map tile caches like `geo/terrain-tiles/`) gets one summary index (counts by file type and per top-level folder); the folders inside get none.
- **Parked folders** (`_archive/`, `_snapshots/`, `_candidates/`, any `_` prefix) are listed in the parent with what they hold, never indexed inside.
- **Git-ignored folders** (footage-bank `derived/`, `thumbs/`, `vectors/`, a project's `edit/` frames, `exports/`) are listed in the parent under "Local-only" with their counts, never indexed inside. A folder whose *files* are ignored by pattern (the sound library's `*.mp3`) is still indexed, and those files are marked `local only`.
- **Nested git repos** (any folder containing `.git`: Area apps, cloned forks) are listed under "Repositories" and never indexed.
- Dot folders (`.media/`, `.cache/`) and dotfiles are tool state and never listed.
- Area roots (`2-Areas/<name>/`) list the Area's active and archived projects (from project `AGENTS.md` frontmatter `parent_hq: <name>`, across `1-Projects/` and `5-Archive/`), then the Area's own subfolders and files.

### Orphans and old-format indexes

- A generated index in a folder that no longer gets one (inside a data folder, a parked or ignored folder, or a folder that became a media-only leaf) is an **orphan**; the rebuild deletes it and `tools.workspace.workspace_status` reports it under `orphaned`. Only files with the generated header (or the old-format signature below) are ever deleted.
- The pre-OKF generator wrote `# <folder>` followed only by `* [name](link) - desc` bullets. Those are machine output too: the generator recognises that exact shape and replaces it (`written (replaced old-format index)`). Anything else without the header is hand-written and left alone (`refused`).

### Targeted — one project or path

```bash
bash tools/workspace/reindex.sh "<workspace.root>/<workspace.projects>/<slug>"
```

This rebuilds that one bundle (the folder and everything below it). The bucket root's index is only refreshed by the full rebuild, so after creating or archiving a project run the full rebuild.

### Code-index audit mode

This mode reconciles the grandfathered `<workspace.coding>` directory with `<indexes.code_projects>`. It does not make `<workspace.coding>` a destination for new work.

1. Read the Configuration section in `workspace/AGENTS.md`. List direct, non-hidden directories under `<workspace.root>/<workspace.coding>` and parse the markdown table in `<indexes.code_projects>` by repo name (the last path segment also matches legacy nested paths).
2. Compute `ADD` candidates present on disk but missing from the table, `MISSING` rows whose folder is gone, and `MATCH` rows. For additions, best-effort read `git remote get-url origin` and the last commit date; leave unknown fields as `(needs review)`.
3. Display the diff. Make no changes when the user asked only to audit. Before mutation, get explicit approval for every selected addition or missing-row status change. Default a missing row to `status: MISSING`; deleting a historical row requires a separate confirmation.
4. Apply only approved edits to `<indexes.code_projects>`, then report added, flagged, removed, skipped, and total rows. Never auto-add a newly discovered repo simply because it exists.

If the directory or index is absent, report the resolved path and treat the index as empty only after confirming Configuration is populated. Configuration defines no `indexes.code_projects` token today: report that and stop this mode rather than guessing a path.

### Report

The generator prints `written\t<path>` for each changed index, `deleted\t<path>` for each orphan removed, `refused\t<path>` for any hand-written index it left alone, and a `done: N written, N unchanged, N deleted, N refused` summary. Relay the counts, every `deleted` and `refused` line, and where the new indexes landed — `refused` means a human-authored `index.md` exists where the generator expected to manage one (resolve by renaming the human file or converting it).

Self-test (also run by `python3 -m tools.testing.run_all`): `node tools/workspace/okf-index.mjs --self-test`.

## Boundaries

- **Default mode only mutates generated `index.md` files**: writes them, and deletes generated ones that no longer belong. Code-index audit mode may edit only `<indexes.code_projects>` after approval. Never touches concept docs, frontmatter, media or folder structure.
- **Never overwrites a hand-written `index.md`** (one without the `AUTO-GENERATED` marker and not in the old generated format) — it's reported as `refused`.
- **Never indexes inside nested git repos, git-ignored folders, parked `_` folders or data folders**; they appear in the parent with their counts.
- Deterministic + idempotent: re-running with no file changes writes nothing.

## Failure modes

| Symptom | Cause | Fix |
|---------|-------|-----|
| `not a directory` | Wrong path / typo | Check the path resolves under the workspace |
| `refused` lines in output | A hand-written `index.md` exists | Rename it (e.g. `overview.md`) or delete it so the generator can manage `index.md` |
| Index lists `—` for type/description | Source file lacks OKF frontmatter | Add `type:` + `description:` to that file's frontmatter, then reindex |
| A media folder has no `index.md` | It is a leaf of only media/data files | Expected: its parent lists it with counts by type |
| `orphaned` in `tools.workspace.workspace_status` | A generated index sits where none belongs now | Run `/reindex`; it deletes them |
| `node: command not found` | Node not on PATH in this shell | Generator requires Node (same as every other hook); ensure Node is installed |
