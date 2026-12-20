# orbit

Three to six cards circle the crown of his head in perspective: near cards (lower, full size) cross over
his hair in front of him, far cards (higher, 0.6 size) pass behind it. About half a turn over the line.

Module: `tools/editing/editorial/th_effects/depth.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

"ChatGPT, Claude, Grok, all of these", a set of tools, volume. Logos read best for named apps.

## Fields

| Field | Default | What it does |
|---|---|---|
| `covers` | or `logos` | 3 to 6 of the creator's covers (images, 9:16 cards) |
| `logos` |  | 3 to 6 logo-kit slugs (square app tiles, embedded) |
| `turns` | `0.45` | Share of a full turn over the line (1.0 at most) |
| `rx`, `ry`, `y`, `phase` | auto | Ellipse radii, centre height and start angle |

No `label` (lint rejects one). How it works: every card exists twice, once in the behind layer and once in the front layer, moved by the same
GSAP keyframes (12 a second, x, y, scale, tilt, z-index). The front copy is visible only while the card is near. The
ring sits so the near cards stop above the brow line (never on the face).

## Example

```json
{"kind": "orbit", "at": 8.49, "logos": ["openai", "claude", "grok", "telegram"], "out": 12.55}
```

Preview: `python3 -m tools.editing.editorial.effect_preview orbit [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 01). His cards orbit his chest in a wide shot. The creator's takes are close-ups, so ours rings the crown.
