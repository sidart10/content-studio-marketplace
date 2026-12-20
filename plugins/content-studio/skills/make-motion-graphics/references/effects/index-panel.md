# index-panel

The "in this video" tracker for list videos. A compact paper strip sits centred at the very top of the safe box
(y 226-286) for the whole list: an ink counter chip on the left ("02 / 05") and the current item's name beside it,
with a thin accent progress line under the name. On each item's cue the counter rolls up one slot,
the old name lifts out, the new name rises in and the progress line fills to the new item.

Module: `tools/editing/editorial/th_effects/objects.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

A list video (N tips, N tools, N mistakes) where knowing "which one are we on, how many are left" keeps people
watching. One per scene, entering on the first item. It is the only effect that stays up while others come and go.

## Persistent

Declared `PERSISTENT`: it does not end the line it starts on, holds to the scene end unless `out` is set, and may
overlap every other effect. While it is up the builder sets every other effect's `ctx.safe_top` to 296, so cards,
tickets, stamps and boards land below the strip (measured on 2026-10-18: deck 285+ px only at its tilted corner,
stamp and its label 296+, ticket 296+, while the strip held 226-286).

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | The strip enters at `at` showing the first item; holds to the scene end unless `out` is set |
| `items` | required | 1 to 12 `{name, at, n}`. `name` 1 to 26 characters; `at` is the item's cue (in time order, after the strip's `at`; the first item shows on entrance); `n` overrides its number (default its position) |
| `total` | `len(items)` | The "/ NN" total, when the video counts more items than it shows (99 max) |

No `label` (lint rejects one): the strip is the label. Size: 60 px tall, width from the longest name (380 to 888 px,
names never clip), centred, top fixed at 226. Timing: entrance 0.4 s expo.out from y -24; each swap: counter 0.45 s
expo.out, old name out 0.22 s expo.out, new name 0.4 s expo.out from 0.06 s after the cue, progress 0.5 s expo.out.

## Example

```json
{"kind": "index-panel", "at": 1.0, "total": 5,
 "items": [{"name": "Memory files", "at": 1.0}, {"name": "Context window", "at": 9.4}, {"name": "Skills", "at": 17.8}]}
```

Preview: `python3 -m tools.editing.editorial.effect_preview index-panel [--start 19]`.

## Known limit

An effect from another module whose `label` the builder places (every kind not in `OWN_LABEL`) still puts that
label at y 236, under the strip: the builder's label ignores `ctx.safe_top`. Until the builder moves labels to
`safe_top`, give those effects `label_y: 300` or no label while the tracker is up. The objects kinds
(`ticket`, `calendar`, `stamp`) place their own labels and already move below the strip.

## Justyn reference and how ours differs

His index panel (`raw/effects-reel/00-index-panel.jpg`, catalogue #0): a tall green panel on the right of the frame
listing all 18 effects, the current one flipped to a white pill, "01 / 18" top right and a "40+ total effects" footer.

We take the device only (a persistent, numbered "where are we" tracker). The creator rejects side cards beside the face and
wants every visual centred, so ours is a one-line centred strip at the top of the frame, not a side list; it shows
the current item only, in the creator's paper, ink and accent with Inter and a mono counter, never his green, serif or words.
