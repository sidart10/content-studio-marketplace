---
type: spec
title: Video Project Template
description: Required and conditional structure for each committed YouTube video project.
status: draft
---

# Video Project Template

## Project path

`1-Projects/VID-YYYY-MM-<video-slug>/`

Frontmatter:

```yaml
status: active
created: YYYY-MM-DD
project-type: content
stakeholders: [the creator]
parent_hq: content-creation
last_doc_audit: YYYY-MM-DD
```

## Initial scaffold

Create only these files when the creator commits to producing the video:

```text
VID-YYYY-MM-<video-slug>/
|-- AGENTS.md
|-- memory.md
|-- index.md                 # generated, never hand-edited
|-- content-brief.md
`-- content-manifest.yaml
```

The brief records the audience, promise, evidence, proposed angle, and success criteria. The manifest starts at `phase: research` and owns all production status.

When visual planning begins, the plan goes in `visual-plan.md` and the manifest's `scenes` and `assets`. (The per-video Google Sheet was retired on 2026-10-18.)

## Channel reference contract

Every video project's `AGENTS.md` contains a managed reference to `2-Areas/content-creation/AGENTS.md`. Before visual or packaging work, load that Area file and follow its single active-brand pointer. This indirection keeps every video current when a draft brand is promoted or a later brand revision is locked.

Video-level `visual-plan.md` files may document purposeful exceptions, but they never redefine the shared palette, typography, motion grammar, diagram language, or thumbnail recognition system.

## Files and folders that emerge later

```text
VID-YYYY-MM-<video-slug>/
|-- script.md                # created when drafting begins
|-- visual-plan.md           # created after script lock
|-- shot-list.md             # optional generated filming view
|-- assets/                  # references and generated stills
|-- a-roll/                  # heavy media, gitignored
|-- b-roll/                  # heavy media, gitignored
|-- audio/                   # heavy media, gitignored
|-- captions/                # caption sources and final files
|-- exports/                 # rendered cuts, gitignored
|-- publish/                 # title, description, thumbnail, social package
`-- _snapshots/              # explicitly frozen stakeholder snapshots only
```

Do not create these folders empty. Each appears when its first real artifact exists.

## Canonical responsibilities

### `content-brief.md`

- Audience
- Problem or desire
- Video promise
- Fresh angle
- Evidence and sources
- Competitive context
- Success criteria
- Initial format and expected duration

### `content-manifest.yaml`

- Lifecycle phase
- Approval gates
- Script version and lock state
- Brand-system version
- Scenes and their status
- Asset requirements
- Renderer ownership
- Diagram specifications
- Aspect-ratio derivatives
- Render outputs
- Packaging status
- Publish state
- Post-publish metrics

### `visual-plan.md`

- Visual thesis
- A-roll treatment
- B-roll strategy
- Diagram rationale
- Generated-image direction
- Repeated motifs
- Deliberate exceptions to the channel system

It explains decisions. It does not duplicate per-scene status from the manifest.

### Beat map (in `visual-plan.md`)

- Maps every script beat to A-roll, screen evidence, B-roll, a sketchnote page or other designed motion, or an intentional hold.
- A full motion brief only for beats that need designed explanation (`assets/motion/<beat>/brief.md`).
- Approved scenes are decomposed into assets in the manifest.

## Scene contract

```yaml
- id: beat-04-memory-mechanism
  purpose: Explain where persistent context enters the interaction
  script_ref: script.md#beat-4
  visual_type: diagram
  renderer: hyperframes
  aspect_ratios: [16:9, 9:16]
  status: planned
  diagram:
    type: layered-system
    question_answered: Where does persistent context enter?
    nodes: [user, context-file, application, model]
    reading_order: top-to-bottom
    motion_order: [model, application, context-file, active-path]
    source: verified-product-documentation
  approvals:
    concept: approved
    visual: pending
    render: pending
```

## Git and media rules

- Markdown, manifests, prompts, design decisions, and small review images may be tracked.
- Raw A-roll, B-roll, audio, generated video, and exports stay out of the outer repository.
- Runnable composition code never lives here. The manifest references compositions in the active content-engine repo.
- Nothing publishes without explicit `send it` approval.

## `/new-video-project` skill

The v0 skill was created at the creator's request on 2026-07-18. It should:

1. Confirm the video has earned a project.
2. Compose the existing `/new-project` procedure.
3. Set `project-type: content` and `parent_hq: content-creation`.
4. Create `content-brief.md` and `content-manifest.yaml` from stable templates.
5. Add media exclusions.
6. Generate the OKF index.
7. Stop and return the project path plus the next approval gate.

It should not duplicate research, writing, visual-production, rendering, analytics, or publishing skills.

Treat the skill as provisional until this template has been exercised by the pilot and at least one newly scaffolded video.

## Shared instructions

Create only `AGENTS.md` for project instructions. Both supported hosts use it directly.
