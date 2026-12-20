---
type: reference
description: Spec for the stage-split talking-head layout (presenter card at the bottom, head breaking its top edge, graphic stage above), measured from Kallaway's Reel; built 2026-10-20 in th_effects/stage.py.
tags: [effects, talking-head, layout, stage-split, depth]
---

# stage-split

**Status:** built 2026-10-20 (`tools/editing/editorial/th_effects/stage.py`), matched against Kallaway's Reel
in `<banks>/research/creator-studies/2026-10-kallaway/fidelity/` (study: `layout-study.md` beside it);
entrance approved by the creator 2026-10-21 (the dissolve). Preview: `4-Resources/research/talking-head-test-twin/previews/stage-split-dissolve/`. The creator pointed at it as the
working version of the head-out-of-the-frame look ("this one bruh", 2026-10-20) after `frame-break` looked wrong on his
close-up.

**What it is.** The creator sits in a wide card anchored to the bottom of the frame; only the crown of his head crosses the
card's top edge. Everything above the card is a dark stage where one graphic per line plays. It runs for whole
stretches (7 to 17 s), not one line, and cuts hard to full-frame face for turns and personal lines (ours dissolves, the creator's pick).

## Geometry (from the reference, 1080x1920)

- Card: x 70 to 1010, top edge y 1407, open at the bottom (runs off frame), top corners radius 30. No border, no
  shadow, no blur on the take.
- Head break: head top about 80 px above the card edge (y about 1329). Only the crown crosses; feather the matte there.
- Caption: one word at a time, white Inter 800, no pill, centred just above the head (baseline about y 1306).
- Stage: ink with a faint dot grid; one light-on-dark graphic per line from the effects library, centred in y 220 to
  1250, building step by step and changing every 1 to 2 s.

## Motion

- The reference cuts in and out hard, on a word. In the creator's mostly full-frame Shorts that read as a jolt (the creator on the
  first preview, 2026-10-20: "the transition feels very off"), so ours glides: the card starts as the full frame (the
  landscape source placed where the 9:16 crop shows it) and moves to its place over 0.6 s (power3.inOut), the room
  widening in at the sides, his crown rising out over the edge as it passes; the same glide back at the end. Only
  clip-paths and transforms move (left/top tweens snap to whole pixels).
- Preview 2 (0.6 s glide) still read as steps (the creator, 2026-10-20: "very snappy... you make me smaller. I'm in the
  [box], and then my head comes out. It's like, cut, cut, cut"). Two ways in were built: `enter:
  "dissolve"` (the finished layout fades in over the full frame, 0.5 s, nothing moves) and `enter: "glide"` with
  `morph: 1.1, ease: "sine.inOut"` (the slow glide). The creator picked the dissolve ("I think the first one is better than
  the second one. The split dissolve.", 2026-10-21): it is the default; the glide stays as an option.
- Full-face breaks are the same take punched in, caption on the chest.

## How it differs from nearby kinds

- `frame-break`: a small centred phone card with the whole head out. Too much hair edge on the creator's close-ups.
- `green-screen` and `shell`: the creator small in a phone at the bottom. stage-split is wide and big, with the head breaking
  the edge, and it is a mode for a stretch, not a one-line effect.

## Fields

`title`, `title2` (serif second voice), `underline` (default on), `items` [{text, at?}] (up to 6, build one by one),
`enter` (glide or dissolve), `morph` (s, 0.3 to 2), `ease`, `word` (one big glowing word), `break` (px of head over the card, default 80), `card_top` (default 1407), and
`wide: {src, x0, crop_scale, offset}`: the landscape source the 9:16 take was cropped from. The twin's takes are
crops at x 656, full height, scale 1.778 (take v2's landscape runs 0.067 s behind it). Without `wide` the card is the
take itself at about 0.37 scale, 40% of the frame wide: honest but narrow, and the take-jump check fails on the cut
back (only the wide stage is opaque over the whole frame).

## What we learned building it

- His card is his landscape camera. On a 9:16 close-up the head fits the card only at about 0.37 scale, so the card
  is 40% wide; widening it with a blurred copy of the room looked like a dark smear (preview 2026-10-20, dropped).
  The landscape source the take was cropped from gives the real mid-shot with room on both sides.
- The cut-out is clipped to just above the card's edge: only the crown is matted, the rest of him is the card's own
  pixels. The crown lined up with the card at every frame checked.
- The 9:16 cut-out kept a chunk of the bright window beside his hair ("there is this white thing right next to my
  hair", 2026-10-20) and looked soft at 0.42 scale. The crown now comes from a matte made on the landscape source
  (`wide.cut`): remove-background, `tools.editing.editorial.clean_matte`, then `tools.editing.editorial.crown_matte`, which drops bright pixels near the
  silhouette's edge outside the face (his hair is dark, the room bright; luma 120 out, 75 in). `tools.editing.editorial.effect_preview`
  makes it on its own when the effect names a `cut` that does not exist yet (about 40 s for 8 s).
- The stage graphics can reuse existing kinds restyled for dark; his are one big glowing object per line (brain,
  loop, phone), which is the next thing to build if the creator likes the layout.
