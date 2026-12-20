# chart-line

Rebuilt on 2026-10-19 against the reference frame by frame after the creator's "extremely weak... horrendous" (N005): full
width, faint vertical grid, a dashed baseline at hair height, ringed nodes drawn on by a glowing dot that travels the
line, the last segment climbing in the accent with a filled wedge, dashed guides from the peak and a pulsing peak ring.

A line chart draws across the headroom with its baseline just behind his hair: the flat part draws on in ink
(paper on dark rooms) with nodes popping, then the last segment climbs in the accent to a ringed, pulsing peak and its
number. An optional small caption sits above the start of the line.

Module: `tools/editing/editorial/th_effects/motion.py`. Status: seen. The creator watched it on the effects sampler v01 (2026-10-19): "Animation that is extremely weak...
Just horrendous" (N005). It needs a stronger build; a note means repair, not drop.

## When to use

A real number that jumped. Real data only.

## Fields

| Field | Default | What it does |
|---|---|---|
| `values` | required | 3 to 8 numbers |
| `peak` | none | Peak label, 8 characters |
| `caption` | none | 28 characters |
| `tone` | `dark` | `dark` or `light` |
| `climb_at` | after the draw | When the last segment climbs |

No `label` (lint rejects one). The first build put the caption under the baseline, on his hair; it sits above the line now.

## The creator's verdict and the repair

Sampler v01, N005 (2026-10-19): "Animation that is extremely weak... Just horrendous." The draw-on in thin ink reads as
nothing happening. The repair makes the build itself the event (a bolder line, a clear rise to the peak and a number
that lands), checked side by side with the tenfoldmarc chart grow before it goes in an edit. Keep the real-data rule.

## Example

```json
{"kind": "chart-line", "at": 42.7, "values": [12, 14, 13, 16, 15, 44], "peak": "+190%", "caption": "views, week 6"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview chart-line [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 10). His chart sits at head height in yellow. Ours is in the headroom in ink with one accent segment.
