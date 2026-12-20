# phone-frame

The take shrinks into a rounded phone: the footage and the presenter cut-out scale down together about the frame's
own origin (50 % 40 %), an ink bezel closes around them and paper fills the rest of the frame. A thin scrubber with a
white knob runs along the phone's bottom (with an optional time like "0:15 / 0:21"); then the take grows back to full
frame before the line ends.

Module: `tools/editing/editorial/th_effects/frames.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

"This is the reel", "this is what you'd see on your phone", the moment a Short talks about itself or about watching
on a phone. Rare: once per Short at most.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Shrink at `at`; grows back from max(at + 0.9, out − 0.65) so it is full frame before the builder's exit at `out`. Needs 1.4 s or more |
| `scale` | `0.6` | Phone size, 0.5 to 0.7 of the frame. At 0.6 the phone is 648 × 1152 px at x 216, y 307 |
| `time` | none | Small Inter 600 time above the scrubber, e.g. "0:15 / 0:21" |
| `progress` | `[0.3, 0.75]` | Where the scrubber starts and ends over the hold |

No `label` (lint rejects one). How it works: the effect tweens `#<creator>-base` and `#<creator>-cut` (the take and cut-out
wrappers) to `scale`; the paper is one frame-sized box in the front layer, scaled with them, whose border-radius and
`box-shadow: 0 0 0 <bezel> ink, 0 0 0 4000px paper` draw the bezel and fill everything outside the phone. A punch-in
already holding at `at` is kept (the take scales to scale × punch and returns to the punch); do not put a punch inside
a phone-frame line, it would snap the footage out of the phone. Timing: shrink 0.5 s expo.out (the paper box shrinks with it), scrubber 0.3 s
expo.out at +0.4 s, the knob moves linearly (it is a playhead), grow back 0.45 s power3.inOut while the
corners square off (border-radius to 0), so the full frame lands with no paper corners. The paper does not fade in:
at part opacity over the frame's black edge it reads grey.

## Example

```json
{"kind": "phone-frame", "at": 14.6, "out": 17.0, "time": "0:15 / 0:21"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview phone-frame [--start 19]`.

## Justyn reference and how ours differs

His title card's second half (`raw/effects-reel/13b-phone-frame.jpg`, catalogue #13): the footage shrinks into a
cream phone outline on forest green with a scrubber, then grows back. Ours is centred, ink on the creator's paper, with an
accent scrubber; the take and the cut-out move together so a behind effect can never peek out.

## Matched to the reference (2026-10-19 rebuild)

Measured at 15 fps from the reference's effects reel (13.4-14.6 s). The title card cuts straight into the creator already
inside a phone at about 0.75 of the frame width; it shrinks to about 0.58 in roughly 0.3 s, keeps pushing in slowly
while a scrubber runs ("0:15 / 0:21"), then grows back to the full frame. Thick cream bezel, big corner radius, side
buttons, on the flat brand background. Ours now: a synced copy of the take (`data-media-start`) in a cream-bezelled
phone with an island and side buttons over a designed background (`bg`: ink, paper or accent), `start_scale` below 1
to cut straight in after a title card, a slow push while it holds, and a seamless swap back to the take.
The creator, 2026-10-19: "put me inside a phone as well, like the way he is doing it... and have a good background too".
