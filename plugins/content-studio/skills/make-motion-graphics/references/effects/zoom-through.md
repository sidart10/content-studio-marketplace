# zoom-through

A fast push (2.6x, blur 14 px, expo.in) into the frame below the chin, to black for
about 0.08 s; then the take bursts back out from 1.7x and a blur. About 0.7 s in all.

Module: `tools/editing/editorial/th_effects/motion.py`. Status: seen. The creator watched it on the effects sampler v01 (2026-10-19). The speed lines are gone ("I do not like that
line zooming effect", N002); the push itself was kept on claude-edits rough v2 and waits on a watch without the lines.

## When to use

A beat change between two thoughts. Rare; no sound by default (no whooshes).

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` |  | Needs 0.7 s; give it `out` = at + 1 |
| `focus` | below the chin | `[x, y]` in take px; not the face (it reads as a mouth zoom) |
| `push` | `0.28` | Push length in seconds |

No `label` (lint rejects one). No speed lines: the creator rejected them (`rejected.md`), so do not add them back.

## Example

```json
{"kind": "zoom-through", "at": 23.0, "out": 24.1}
```

Preview: `python3 -m tools.editing.editorial.effect_preview zoom-through [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 09). Same move. His joins two shots; ours is a beat inside one take.
