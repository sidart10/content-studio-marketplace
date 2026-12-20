# Editing layout grammar

Use a small layout vocabulary so edits feel authored and repeatable.

| Preset | Primary use | Required layers | Rule |
|---|---|---|---|
| `talking-head-full` | direct explanation or emotional emphasis | camera base | Hold when the creator's delivery is the visual evidence. |
| `screen-full` | authentic product action | screen full frame | Cursor and relevant UI must remain legible. |
| `screen-face-pip` | demonstration with human presence | screen full frame plus synchronized camera layer | Face may not cover the active UI or captions. |
| `split-screen` | compare interfaces or before/after | two evidence layers | Give each side one clear label and equal visual weight unless the argument requires hierarchy. |
| `broll-cover` | proof, example, context, or reset | B-roll full frame | Use a selected source range; no implicit looping. |
| `motion-full` | designed mechanism or metaphor | HyperFrames or Hyperframes full frame | Enter on the causal beat and land before narration moves on. |
| `evidence-frame` | quote, paper, repo, UI, or result | authentic evidence plus deterministic annotation | Preserve source context and cite it. |
| `speaker-over-evidence` | precise claim with personal continuity | evidence full frame plus synchronized camera PiP | Keep evidence primary; face is secondary. |

## B-roll selection

Every clip must answer one question: what does the viewer understand faster because this is visible? Prefer proof over decoration. Use `texture` sparingly and never where the narration makes a factual or mechanical claim.

Avoid repeating the same crop, clip range, motion direction, or face position in adjacent beats. A deliberate motif may repeat only with `reuse_approved: true` and a reason in the script beat.

## Manifest-selected design profile

Resolve the episode's pinned design profile and apply its stage, palette, typography, annotation, texture, and motion policies to deterministic graphics. Authentic screen footage stays authentic; frame or annotate it rather than reskinning the product UI. Motion follows the profile's timing policy while preserving readable holds and purposeful landings instead of constant movement.
