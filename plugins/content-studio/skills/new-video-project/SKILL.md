---
name: new-video-project
description: Scaffold a governed personal YouTube video project under the workspace's `content-creation` Area. Use when the creator commits to producing a new long-form video or Short and asks to create, start, scaffold, set up, or organize its project folder. Composes the existing `new-project` lifecycle, then adds a content brief, production manifest, and safe media exclusions. Do not use for uncommitted video ideas, updates to an existing video project, AI Champions or employer training videos, or requests that only research, write, render, or publish content.
---

# New Video Project

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Create the smallest valid workspace project for one committed personal YouTube video. Keep project lifecycle logic in `new-project`; this skill owns only video-specific seed files.

## Naming

- Skill: `new-video-project` because skill names use lowercase hyphen-case and action-oriented phrases.
- Project: `VID-YYYY-MM-<video-slug>` for one committed long-form video or Short.
- `video-slug`: concise topic identifier, not the final YouTube title. Never add `v2`, `final`, `new`, or a day-level date.
- Media: follow the naming rules in the created project's `AGENTS.md`; do not invent filenames during scaffolding.

## Workflow

### 1. Load canonical workspace rules

Read:

1. The Configuration section in `workspace/AGENTS.md`.
2. `<banks>/reference/workspace-naming-standard.md`.
3. `studio-plugin/skills/new-project/SKILL.md`.
4. `<ledgers>/AGENTS.md`.
5. The active channel-brand source and executable `design-system.json` named by that Area file.
6. `references/video-project-template.md`.
7. `../produce-video-assets/references/episode-asset-ontology.md`.

Resolve workspace paths from Configuration. Do not hardcode a different fork's paths.

### 2. Confirm the idea earned a project

Proceed only when the creator intends to produce the video. If it is still an idea, log it in the idea bank (`python3 -m tools.research.ideas.idea_bank add`) and stop. If it came from the bank, check `python3 -m tools.research.ideas.idea_bank show <idea>`: it should carry the creator's `make` (or `shortlist`) decision in his words; record it with `python3 -m tools.research.ideas.idea_bank decide` if he just gave it.

Collect or infer:

- Working title
- Stable project slug
- Format: `youtube-longform` or `youtube-short`; for a footage-led vlog also `video_format: footage-vlog` and a `footage_bank: {shoot_id, kind}` block naming the indexed shoot (register and index it with `index-footage` first, so `search-footage` can find its clips; `tools.pipeline.seed_video_project` doesn't write these two fields yet, so add them to the manifest by hand)
- Target duration, if known
- The idea bank id, when this project comes from the bank
- Approved creator-intelligence handoff, when this project comes from the idea ledger

Do not require a finished title, hook, script, or visual direction.

### 3. Compose `new-project`

Follow the existing `new-project` procedure rather than duplicating it:

- Run its connect-before-create search (`python3 -m tools.workspace.recall search "<topic>" --json`; a strong hit or a `scope` in `1-Projects/` means the video may already have a project).
- Create a non-code project with `project-type: content`.
- Use `parent_hq: content-creation`.
- Use the required `VID-YYYY-MM-<video-slug>` naming convention.
- Generate `AGENTS.md`, `memory.md`, and the machine-managed `index.md`.
- Ensure `AGENTS.md` carries the managed reference back to the Content Creation Area, which owns the movable active-brand pointer.

If a matching active project exists, continue there only when the creator confirms it is the same video. Never silently create a sibling.

After the folder exists, link it: `python3 -m tools.research.ideas.idea_bank promote <idea> --video <VID>`, then `python3 -m tools.research.ideas.idea_bank catalog`. Record the idea id in the content brief.

Tag the project for the content graph in the same step: pass `--topic` (one to three), `--person` and `--company` to the seed script in step 4, using the file names of the notes in `<ledgers>/topics/`, `people/` and `companies/`. `python3 -m tools.workspace.graph find "<words>" --kind topic person company` lists them, and an idea from the bank already carries its topics (`idea_bank show <idea>`). Add a person or company note when the video covers one that has none. A topic that is missing is a new note with `status: new`, which the creator sees in the weekly list; nothing waits on it.

### 4. Seed video-specific files

Run:

Resolve this skill's installed directory, then run its bundled script:

```bash
python3 -m tools.pipeline.seed_video_project \
  --project-path "<resolved-project-path>" \
  --title "<working-title>" \
  --format "<youtube-longform|youtube-short>" \
  --target-duration "<optional duration>" \
  --media-library-root "<resolved-workspace-root>/<resolved-resources>/media-library" \
  --design-system-source "<repository-relative path to the active design-system.json>" \
  --idea-handoff "<optional approved handoff JSON>"
```

The script creates:

- `content-brief.md`
- `content-manifest.yaml`
- `editorial-brief.json` when an approved handoff is supplied
- A managed media block in the project's `.gitignore`

The managed block covers camera A-roll, screen recordings, raw audio, B-roll, generated video, edit proxies and segments, thumbnail references, and exports, except the Release records under `exports/master/releases/*.json`, which are small records kept in git so checkpoints run from a cloud clone. It does not create empty folders.

The manifest includes the exact external design-system profile, release, source path, and SHA-256 plus the editorial handoff pointer, the dormant `media_library` contract, the episode asset ontology pointer, and an empty `human_review_receipts` list. Skills never copy visual tokens into the manifest. Do not search the library during scaffolding; `plan-video-visuals` records the first library-search receipt after the script is locked. Only append a human-review receipt after the shared validator accepts its exact artifact and rubric hashes.

It must refuse to overwrite existing brief or manifest files. Do not bypass that refusal.

### 5. Generate indexes

Run the full rebuild (about 2 seconds). It writes the project's indexes and refreshes `1-Projects/index.md` and the `content-creation` Area index, which list the new project:

```bash
bash tools/workspace/reindex.sh
```

Never hand-edit any `index.md`.

### 6. Verify and stop

Confirm:

- Project frontmatter says `project-type: content`.
- Project frontmatter says `parent_hq: content-creation`.
- The brief and manifest exist.
- The manifest starts at `phase: research`.
- The manifest uses schema version 6, resolves `design_system.source`, verifies its checksum and profile identity, records the approved editorial handoff when supplied, includes `media_library.search.status: not_started` plus a dormant promotion review, and starts with no human-review receipts.
- The manifest declares `asset_ontology.contract: episode-asset-v1`, `_archive` as the recoverable archive root, and alias-first duplicate handling.
- The handoff's project slug matches this project, the idea is approved and evidence-ready, and `editorial-brief.json` preserves its insight and hook references.
- The manifest includes an inactive `editing` contract for inventory, synchronization, transcription, transcript edit, edit plan, review render, and verification.
- No empty concept or media folders were created.
- The Area index lists the new project.
- `python3 -m tools.pipeline.validate_episode "<resolved-project-path>" --stage research` exits successfully.

Return the project path, working title, format, and next gate: research and angle approval.

Do not automatically research, write the script, create visuals, render, publish, stage, or commit.

## Resources

- `assets/content-brief.md.template`: initial editorial brief.
- `assets/content-manifest.yaml.template`: production state schema.
- `python3 -m tools.pipeline.seed_video_project`: deterministic, non-destructive seeding.

## Shared instructions

Create only `AGENTS.md` for project instructions. Both supported hosts use it directly.
