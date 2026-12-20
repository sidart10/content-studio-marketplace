# video-card

A 16:9 video card slides into the headroom from the right: the thumbnail on the left with a round play button, a
duration chip and a thin accent progress line along its bottom edge; the title (Inter 800) and a small caps line
("FULL VIDEO · 12 CHAPTERS") on the right. It points the viewer to a longer video.

Module: `tools/editing/editorial/th_effects/frames.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

"I made a full video on this", "the long version is on my channel", a cut-down pointing back to its long video, or
any line that names a video or resource worth opening. One per Short; it is a pointer, not the payoff.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `title` | required | The video's title or a plain name for it, 40 characters max (two lines; 44 px up to 22 characters, 38 px to 30, 34 px above) |
| `sub` | none | The small caps line, e.g. "Full video" |
| `meta` | none | Joined to `sub` with a middle dot, e.g. "12 chapters" |
| `src` | none | The 16:9 thumbnail, a path relative to the build folder (copy it into `build/assets/`). Only the creator's own published thumbnail or a likeness-ledger "yes" image. Without it the thumbnail is a plain ink panel |
| `duration` | none | The chip on the thumbnail, e.g. "12:31"; take it from the master (ffprobe), never guess |
| `progress` | `0.35` | How far the accent progress line fills over the hold |
| `y` | from the head band | Card top; leave unset |

No `label` (lint rejects one): the card carries its own title. Size: 798 × 226 px, centred; top = max(`ctx.safe_top`,
head band − 232). Timing: card 0.45 s expo.out from x +640, play button 0.35 s expo.out from scale 0.5 at +0.3 s,
progress line power3.out over the hold.

## Example

```json
{"kind": "video-card", "at": 22.4, "title": "What your AI actually remembers", "sub": "Full video",
 "meta": "12 chapters", "duration": "12:31", "src": "assets/covers/memory-longform.png"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview video-card [--start 19]`
(copy the thumbnail into `previews/video-card/build/assets/covers/` first; the preview stages only the take).

## Justyn reference and how ours differs

His video card (`raw/effects-reel/16-video-card.jpg`, catalogue #16): a 16:9 screen grab with a play button above a
forest-green caption strip, serif "Video card" and a small caps line. We take the device only: a horizontal white
card in the creator's kit (Inter, ink, one accent) so it fits the shallow headroom of a tight crop, with the creator's own thumbnail
and a duration chip.
