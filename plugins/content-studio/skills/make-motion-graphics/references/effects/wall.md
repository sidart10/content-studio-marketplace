# wall

The room behind him fills with columns of his own 9:16 covers on ink, alternate columns half a tile higher,
bleeding past both edges. The tiles pop in from the centre outwards and the wall drifts up slowly; it fades out
above a line under the chin, so his shirt and the room below stay.

Module: `tools/editing/editorial/th_effects/walls.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

Volume ("I've made 40 of these"), a body of work. The creator's own published covers only.

## Fields

| Field | Default | What it does |
|---|---|---|
| `covers` | required | 3 to 12 images; they repeat to fill the wall |
| `columns` | `4` | 3 to 5 |
| `line` | chin + 120 | Where the wall has faded out (take px) |

No `label` (lint rejects one). How it works: one behind-layer fill with `_head.fill_mask` (head-shaped hole plus a soft bottom edge). The first
build staggered rows instead of columns, which left a black band across the wall.

## Example

```json
{"kind": "wall", "at": 37.4, "covers": ["assets/covers/s01-not-learning.png", "assets/covers/s02-rereads-everything.png", "assets/covers/s03-long-chats.png"], "out": 39.5}
```

Preview: `python3 -m tools.editing.editorial.effect_preview wall [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 02). His wall is clips of his reels behind a couch, stopping at the bed. Ours is covers, full width, fading at the shoulders.
