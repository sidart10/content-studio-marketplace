# grid

The creator's own Short covers pop into the headroom one by one, each slightly tilted, and tile across it in one row; an
optional ink count chip lands on the row's top edge last ("6 Shorts").

Module: `tools/editing/editorial/th_effects/frames.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

Volume and proof of work: "I've made a dozen of these", "every one of these Shorts", "look how many". The covers are
the evidence, so they must be his real published covers.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `covers` | required | 2 to 6 cover paths relative to the build folder, or `{src, at}` to land a tile on a word. Use the creator's published Short covers (`<projects>/*/exports/master/*cover*9x16*.png`) copied into `build/assets/`; prefer covers without other people's faces |
| `count` | none | The chip text, 22 characters max; must be true (count the covers in `exports/master/` or `releases.yaml`) |
| `y` | from the head band | Row top; leave unset |

No `label` (lint rejects one). Size: tiles 128 × 228 px with a 5 px white border, 16 px apart (6 tiles: 848 px),
centred; row top = max(`ctx.safe_top` + 24 with a chip, head band − 232). Tilts alternate −4, 3, −2, 4, −3, 2
degrees. Timing: each tile 0.38 s expo.out from scale 0.4, 0.12 s apart; the chip 0.3 s expo.out 0.3 s after the last
tile.

## Example

```json
{"kind": "grid", "at": 8.2, "count": "6 Shorts",
 "covers": ["assets/covers/s01-not-learning.png", "assets/covers/s02-rereads-everything.png",
            "assets/covers/s03-long-chats.png", "assets/covers/s05-four-places.png",
            "assets/covers/merged-changes.png", "assets/covers/haiku-5-5.png"]}
```

Preview: `python3 -m tools.editing.editorial.effect_preview grid [--start 19]` after copying the covers into `previews/grid/build/assets/covers/`.

## Justyn reference and how ours differs

His playing grid (`raw/effects-reel/14-playing-grid.jpg`, catalogue #14): his reel thumbnails pop in with a tilt and
build a 3 × 2 grid with a headline in the first tile. Ours keeps one row so it fits the shallow headroom of the creator's
tight crop, uses only the creator's covers, swaps the headline tile for a count chip, and lands with expo.out, no overshoot.

## Matched to the reference (2026-10-19 rebuild)

Reference (14.5-15.9 s): about ten reel covers fall in from above the frame, tilted, one every two frames, and land
in a loose two-row wall in the headroom; then they fly off to the top right. Ours was one row of six small tiles
popping in place ("vastly different", the creator). Ours now: 7 x 2 tiles (covers repeat), falling from above the frame with
a random tilt, landing loosely (jitter, small tilt) under the cut-out so the hair crosses the wall, a slow drift, and
a staggered fly-off to the top right. The creator's own published covers only.
