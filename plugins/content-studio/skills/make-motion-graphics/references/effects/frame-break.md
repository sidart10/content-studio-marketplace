# frame-break

Repaired on 2026-10-19 (not dropped, per the creator's fix-don't-remove rule): a phone-shaped card (rounded, cream bezel)
on ink, cut at the chin so the whole head rises out, the solid cut-out (clean_matte.py --head) with its hair edge
choked, a 0.9 s soft return. Known limit: on a tight close-up (chin about 80% down the frame) there is almost no body
under the chin, so the card is a strip and the head floats; it needs a mid-shot take, which we have not filmed yet.

The take shrinks (scale 0.62) into a rounded card over a blurred, darkened copy of itself (the builder's
backdrop). The card is the take clipped below a line across the face; the presenter cut-out is not clipped, so
everything of the creator above that line rises out over the card's top edge. A thin paper rim sits in the behind layer, under
the cut-out, so his hair crosses it. Then it grows back to full frame before the line ends, slowly and softly (about 0.9 s).

Module: `tools/editing/editorial/th_effects/depth.py`. Status: seen. The creator watched it on claude-edits rough v2 and the effects sampler v01 (2026-10-19) and disliked it
on close-ups; it is being repaired, not dropped (his rule after v3: "When I asked you to fix that animation I didn't mean
to like just completely automatically remove it").

## When to use

"The app around the model", "this is the frame", any line about a container or a box. Once per Short. Needs headroom: on a lean-in the head fills the card and the break barely reads.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Shrinks at `at`; grows back over 0.9 s (sine.inOut) from max(at + 0.9, out − 0.95). Needs 1.4 s or more |
| `scale` | `0.56` | Card size, 0.48 to 0.7 of the frame |
| `break` | `1.06` | Where the card's top edge sits, hairline 0 to chin 1 (0.6 to 1.2); just under the chin, so the whole head rises out |
| `radius` | `64` | Card corner radius; `bezel` 14 px rim around it (a phone, not a square) |

No `label` (lint rejects one). How it works: `NEEDS_CUT` and `BACKDROP` kinds, so the builder mounts the cut-out and a blurred copy of the take
(`.th-backdrop`, blur 90 px, brightness 0.42, scale 1.35: a lighter blur left a dark aura of hair behind the head).
The take's clip-path is a path: the rounded card unioned with the head oval (`_head.head_oval`), both clockwise, so
where the matte drops window-lit skin the take's own face shows instead of the backdrop. An anticlockwise oval cuts a
hole (nonzero rule): that was the first preview's bug.

## The creator's verdicts and the repair

- Rough v2, N001 (2026-10-19): "My hair is not being cropped properly so it looks very weird... me being in a square but
  just my head popping off just doesn't look cool." N005 at 40.7 s: "my head in that square shape... just doesn't seem
  very good."
- Rough v2, N001: the return to full frame was "very snappy, rough, not so great". The 0.45 s power3 return is now a
  0.9 s sine.inOut return, and the card's clip-path also returns over 0.9 s (sine.inOut) with it (checked in
  `tools/editing/editorial/th_effects/depth.py`, 2026-10-19). Only the entry into the card is quick (0.45 s).
- Sampler v01, N001: "not the biggest fan of that... with her head out".
- v3 next to v2: our effects sit well below the reference creator's ("he was doing them so much better").

The repair, in order: a clean hair edge where the head leaves the card, a card shape that reads as a frame rather than a
square around his face, and the slow return. Do it side by side with the tenfoldmarc frames before it goes in another
edit. Repair only what these notes name.

## Example

```json
{"kind": "frame-break", "at": 5.9, "out": 8.4}
```

Preview: `python3 -m tools.editing.editorial.effect_preview frame-break [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 04). His card is narrower than the frame and his whole head rises out. Ours keeps the full take width, centred, and lets about half the head out, because the creator's takes are tight close-ups.
