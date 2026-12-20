---
paths:
  - "workspace/**/content-manifest.yaml"
---
# Production manifests

The manifest owns production state; `script.md` owns locked wording, the brand profile owns design values, library records own shared assets. Change `phase:` only with `python3 -m tools.pipeline.phase` (`advance` by the skill that finishes the stage, `reconcile` for a video already live); the guard hook denies hand edits. Before rerendering a migrated video, write a new execution plan bound to the migrated inputs and validate the affected gates. Keep historical receipts intact.
