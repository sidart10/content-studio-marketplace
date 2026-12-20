# green-screen

Rebuilt on 2026-10-19 (sampler N009, N012 "not properly made"): the creator sits small in a phone at the bottom of the
frame on ink (`frames.phone_parts`, no matte), and the clip or still plays in a card above him; captions step out while
he is small; a 0.9 s soft return. The first version (below) cut him out over a dark fill and the matte showed through
his cheek.

The room goes dark ink (a radial gradient), the take and cut-out shrink to scale 0.75 with their bottom
edge kept on the frame's, and a clip or still plays in a card in the space that opens above his head. An optional
tag pill sits on the card's bottom edge ("Official demo", "Full video").

Module: `tools/editing/editorial/th_effects/depth.py`. Status: seen. The creator watched it on the effects sampler v01 (2026-10-19); kept, with the fixes below.

## When to use

Reacting to something: a launch demo from `gather-broll`, a post, the long video. Strong for same-day launch Shorts.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Needs 1.6 s or more |
| `src` | required | A clip (plays from its start at `at`) or a still, relative to the build folder |
| `shape` | `tall` | `tall` 9:16 card, or `wide` 16:9 (as wide as the safe box, centred in the space) |
| `scale` | `0.75` | The creator's size, 0.6 to 0.85 |
| `height` | space above the head | Card height cap |
| `tag` | none | Pill text, 24 characters at most |

No `label` (lint rejects one). How it works: a clip is returned as a `("video", …)` part, which the builder mounts at the top level in a box
(a `<video>` may not sit in a timed layer). The fill has a head-shaped hole (`_head.face_hole`) where the head lands,
and shows only while the creator holds there (in at +0.3 s, out before he grows back), because a fill over a moving head shows
the matte's holes. Known limit: on a white wall the matte leaves a light fringe on the hair against the dark fill.

## The creator's verdict and the fixes

Sampler v01, N003 (2026-10-19): "if you are going to put me down there, then just remove the subtitles because they are
really overpowering, and they're on my face", and the matte edges were "not done properly". Done: captions step out
while the creator is low, the fill stops at the shoulders so dropped hands and shirt edges show the take, and the hair edge is
choked 2 px. The light fringe on a white wall is still open.

## Example

```json
{"kind": "green-screen", "at": 25.4, "src": "assets/longform-thumb.png", "shape": "wide", "tag": "Full video", "out": 29.5}
```

Preview: `python3 -m tools.editing.editorial.effect_preview green-screen [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 12). His backdrop is near-black with a clip of himself in another room. Ours uses ink, the creator's own media or a real demo, centred.
