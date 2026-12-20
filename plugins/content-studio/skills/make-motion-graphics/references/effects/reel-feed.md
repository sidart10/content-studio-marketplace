# reel-feed

A whip into a feed: a small ink-bezelled phone screen flies into the headroom from the right, motion-blurred, while
the take smears for a beat; inside it, 2 or 3 of the creator's own Short covers swipe up one after another like a Reels feed
(an optional tiny "Reels" pill and a progress bar). Then it whips out to the left, blurred, and the take smears
back in.

Module: `tools/editing/editorial/th_effects/frames.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

"I post these every day", "you've probably seen these in your feed", social proof that is the creator's own. Never other
creators' reels: it shows only his published covers.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Whip in at `at`; whip out at max(at + 0.5 + 0.55 × covers, out − 0.45) |
| `covers` | required | 2 or 3 cover paths relative to the build folder (the creator's published Short covers copied into `build/assets/`) |
| `top` | none | The tiny header pill, e.g. "Reels" |
| `height` | `300` | Screen height in px; under 300 the covers stop reading |
| `y` | from the head band | Screen top; leave unset |

No `label` (lint rejects one). Size: 300 px tall by 181 wide (the covers stay 9:16 inside a 6 px ink bezel),
centred; top = max(`ctx.safe_top`, head band − height). The 2026-10-18 test's headroom is only about 260 px, so the
screen reaches about 40 px past the head band onto the top of the hair (never the face); a 240 to 260 px screen fit
the band but the covers stopped reading. Timing: whip in 0.32 s expo.out
from x +760 with an 18 px blur, the take blurs 9 px and clears in 0.3 s power3.out; swipes 0.4 s expo.out, evenly spaced over
the hold; the progress bar fills linearly (a playhead); whip out 0.25 s expo.in to x −760.

## Example

```json
{"kind": "reel-feed", "at": 18.1, "top": "Reels",
 "covers": ["assets/covers/s01-not-learning.png", "assets/covers/s02-rereads-everything.png", "assets/covers/s03-long-chats.png"]}
```

Preview: `python3 -m tools.editing.editorial.effect_preview reel-feed [--start 19]` after copying the covers into `previews/reel-feed/build/assets/covers/`.

## Justyn reference and how ours differs

His reel feed (`raw/effects-reel/15-reel-feed.jpg`, catalogue #15): a whip blur into a full-screen Instagram feed of
other creators' reels with likes, comments and Follow buttons, then a whip back. Ours never covers the face (only
`title-card` may), so the feed is a small phone screen in the headroom and the whip is the screen's blurred flight plus a one-beat
blur of the take; it shows only the creator's covers, with no likes, comments or Follow buttons (no fake counts).

## Matched to the reference (2026-10-19 rebuild)

Reference (15.8-16.9 s): a vertical whip blur out of the take into a full-frame Instagram Reels screen (back arrow,
camera, right rail with counts, avatar + handle + Follow, caption, audio line), three or four reels flicked through
with a motion-blur smear on each swipe, then a whip back. Ours was a 168 px card in the headroom ("so much better
than ours", the creator). Ours now: full frame, the take smears up as the feed rises in blurred, snap swipes with a blur
yoyo, a whip back. Only the creator's own reels, handle and real captions; rail counts appear only when real ones are given.
