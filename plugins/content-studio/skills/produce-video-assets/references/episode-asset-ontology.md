# Episode asset ontology

Use this contract for files created inside one `VID-*` project. It fills the gap between the
workspace naming standard, which owns project and canonical-document names, and the shared media
library contract, which owns assets promoted for reuse across videos.

## Authority boundaries

- The workspace naming standard owns the project folder (`VID-YYYY-MM-slug`), canonical Markdown
  names, lowercase kebab-case folders, date use, and `_archive/` semantics.
- This contract owns episode-local scene IDs, asset IDs, binary filenames, lifecycle states,
  primary-selection rules, aliases, and cleanup.
- The shared media library contract owns immutable reusable identity and versions after promotion.
- The episode manifest owns current lifecycle state. A spreadsheet may mirror it but cannot
  independently approve or select an asset.

## Stable identifiers

- `scene_id`: lowercase kebab-case and stable after the visual plan is approved.
- `id` or `asset_id`: lowercase kebab-case and stable across revisions of the same logical asset.
- `asset_role`: what the file does, such as `motion-master`, `review-proof`, `styleframe`,
  `screen-capture`, `camera-a`, `dialogue`, or `sound-effect`.
- Do not put `final`, `new`, `latest`, dates, approval words, or subjective quality labels in an
  identifier.
- Store revision, lifecycle state, approval, aspect ratio, checksum, and provenance as fields
  rather than encoding all meaning in the path.

## Filename grammar

Canonical Markdown and JSON control files keep one stable lowercase-kebab filename and use git
history. Binary media needs explicit revisions because it is commonly gitignored:

```text
<scene-id>--<asset-role>--<aspect-token>--r<NNN>.<ext>
<scene-id>--<asset-role>--na--t<NN>.<ext>
```

- Aspect tokens: `16x9`, `9x16`, `1x1`, or `na`.
- `rNNN` is a produced revision, starting at `r001`.
- `tNN` is an authentic source take, starting at `t01`.
- Examples:
  - `context-window-leak--motion-master--16x9--r003.mov`
  - `context-window-leak--review-proof--9x16--r003.mp4`
  - `token-split--styleframe--16x9--r002.png`
  - `system-prompt-demo--camera-a--na--t03.mov`
  - `explainer--publish-master--9x16--r001.mp4`: the upload file, in `exports/master/` with a `.verify.json`.
    Made by `tools.posting.promote_master` from an approved review cut. A version with a different job
    gets its own scene-id: `explainer-music--publish-master--9x16--r001.mp4` carries the music bed for platforms
    without a music picker.

Renderer-owned channel-kit outputs may keep their deterministic component filenames when the
hashed brand receipt supplies identity, version, and dependency tracking. Do not rename a
receipt-bound file without rebuilding its receipt.

## Lifecycle

Every new or materially revised media record carries:

```yaml
naming_contract: episode-asset-v1
lifecycle_status: planned
revision: 1
asset_role: motion-master
aspect_ratio: "16:9"
primary: false
supersedes: null
alias_of: null
```

Allowed lifecycle states:

1. `planned` — required but not produced.
2. `proof` — deliberately low-cost evidence for composition, motion, legibility, or technique.
3. `candidate` — reviewable production candidate.
4. `approved` — the creator approved the exact artifact.
5. `current` — selected working master for its scene, role, and aspect.
6. `superseded` — replaced by a newer candidate or master.
7. `rejected` — reviewed and intentionally not selected.
8. `archived` — retained only for history, receipts, or recovery.

`approved` and `current` are different: approval records a human decision; current selects what the
edit should use now. A group may have only one `primary: true` record for the same
`(scene_id, asset_role, aspect_ratio)`.

## Active and archived surfaces

- Keep only planned requirements, useful proofs, current candidates, approved assets, current
  masters, and receipt-required aliases on the active project surface.
- Move `superseded`, `rejected`, and historical-only assets to
  `_archive/<asset-family>/<scene-id>/`. Create that path only when the first archived artifact
  exists.
- Archiving is recoverable cleanup, not deletion. Never permanently delete media without explicit
  approval.
- Before moving a file, search the manifest, brand-runtime receipt, render receipt, edit plan,
  review receipt, and media-library record for dependencies.
- When a deterministic consumer requires an old path, keep one symlink or explicit alias record
  with `alias_of`; do not keep a second binary copy.
- `_archive/` is excluded from normal commissioning, current-primary selection, edit assembly,
  and packaging.

## Manifest invariants

- A `superseded`, `rejected`, or `archived` record must resolve under `_archive/`.
- A `planned`, `proof`, `candidate`, `approved`, or `current` record must not resolve under
  `_archive/`.
- An archived record can never be `primary: true`.
- Every selected render has a checksum and exact aspect ratio.
- Every revision names what it supersedes when a predecessor exists.
- Every alias names its canonical target and is excluded from duplicate-binary counts.
- `render_outputs` identifies produced picture or review outputs; `assets` identifies sources,
  requirements, components, receipts, and produced ingredients. Do not register the same role in
  both collections merely to make it easier to find.

## Cleanup gate

At the end of an asset batch and before edit handoff:

1. Reconcile manifest records with files and receipts.
2. Select one current primary per scene, role, and aspect.
3. Archive superseded, rejected, and historical-only iterations.
4. Replace receipt-required duplicate binaries with a verified alias when safe.
5. Write a cleanup manifest listing every move, alias, retained fallback, and checksum.
6. Run the episode validator at `production`; run it again with `--deep` at edit handoff.

The validator is the mechanical gate. Visual approval, edit selection, and permanent deletion
remain human decisions.
