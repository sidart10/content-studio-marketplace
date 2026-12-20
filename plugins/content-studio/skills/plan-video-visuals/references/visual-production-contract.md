# Visual production contract

There is no per-video Google Sheet any more. The creator retired the Visual Production System Sheet on 2026-10-18 ("Why do we need a Google Sheet for visual production?"): only the memory video ever used one, and the same information already lives in the project. Old manifests may still carry a `visual_production_sheet` block; it is history and nothing checks it.

## Where each part of the plan lives

- `script.md`: canonical spoken wording and lock state.
- `content-manifest.yaml`: approvals, lifecycle state, `scenes` (one per beat: purpose, visual type, renderer, aspect ratios, status), `assets` and render outputs.
- `visual-plan.md`: the visual thesis, the beat map (every beat assigned to A-roll, screen evidence, practical B-roll, a sketchnote page or other designed motion, a generated ingredient, or an intentional hold), and deliberate exceptions.
- Motion briefs: `assets/motion/<beat>/brief.md` (design-explainer-motion).
- `edit/edit-plan.json` and `edit/verification/`: the edit map and cut review (edit-youtube-video).
- Graphics bank and B-roll bank: what was made and reused across videos.
- Shared media library: approved immutable reusable masters. Episode manifests own episode usage.

## Asset record schema

Every `assets` entry in the manifest must include:

- stable `asset_id`
- `scene_id` and script beat
- asset role: background, midground, foreground, overlay, evidence, audio, or render
- trust class: authentic-official, authentic-community, recreated, generated-illustrative, deterministic, or captured-by-creator
- source URL or local source pointer
- canonical filename and destination
- format, dimensions, and aspect ratio
- renderer owner
- rights or disclosure note
- production status and review status
- reuse classification: episode-only, library-candidate, or shared-library
- library asset ID, version, and reuse reason when classification is shared-library

Use `<scene-id>-<role>-v<major>.<minor>.<ext>` for versioned media. Never use `final`, `new`, or `latest`.

## Storage

- Small references, briefs, manifests, and review images: `VID-.../assets/<type>/<scene-id>/`.
- Heavy episode media and review exports: the video's gitignored `a-roll/`, `b-roll/`, `audio/`, and `exports/`.
- Keep reusable editing, HyperFrames, rendering, validation, and template logic in the owning families under `tools/`.
- Episode renderer ingredients and outputs: the active `VID-` project's gitignored media locations.
- Approved reusable media: copy an immutable master to `4-Resources/media-library/` only after the creator approves promotion; never move or silently promote the episode source.
- Independently deployed renderer product or repository: configured coding root, only when explicitly separated from the plugin.

Do not create empty folders. Register an asset when its first real file or sourced requirement exists.

## Gate reconciliation

At concept, motion-proof, rough-cut, and packaging gates:

1. compare `visual-plan.md`'s beat map with the manifest's `scenes` and `assets`;
2. resolve missing or duplicated asset IDs;
3. record approved status, render paths and review disposition in the manifest;
4. preserve provenance and disclosure labels through the final export;
5. reconcile library-search receipts, immutable shared-library versions, and candidate promotion dispositions using the media-library validator.

`edit/edit-plan.json` is the mechanical timeline source and `content-manifest.yaml` the lifecycle source.
