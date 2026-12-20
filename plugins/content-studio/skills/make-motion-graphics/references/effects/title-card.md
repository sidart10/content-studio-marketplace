# title-card

The one full-frame card: paper wipes in over the whole frame, a small mono timecode sits above one big Inter 900 word
that types on letter by letter behind an accent block cursor, an accent underline draws under it, and the card wipes
up and away. 1.6 s at most.

Module: `tools/editing/editorial/th_effects/frames.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

A section break in a longer Short or a list ("Two.", "MEMORY", "NEXT"), on a pause or a breath where nothing is lost
by hiding the face. It is the only effect allowed to cover the face, so it is brief and rare: once or twice per Short.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the card wipes away by itself after `dur`, so the line's remaining time shows the take. Lint wants `out` − `at` ≥ 0.8 s when `out` is set |
| `text` | required | One word, 1 to 12 characters, set in capitals or as spoken; sized so the word and the cursor hanging off its right stay inside the safe box (220 px max; Inter 900 capitals run about 0.8 em); the word stays centred while it types |
| `dur` | `1.4` | Time on screen, 1.6 s max (also clipped to `out` − `at`) |
| `timecode` | the effect's own time | The small line, HH:MM:SS:FF at 30 fps from `at`; any short string |
| `y` | 900 − size / 2 | Word top; leave unset |

No `label` (lint rejects one). Timing: card 0.18 s expo.out (up 8 %), letters typed from +0.18 s at 0.55 s / word
(0.07 s a letter at most), underline 0.3 s expo.out when typing ends, cursor off 0.2 s later, card out 0.25 s expo.in
(wipes up a full frame). Captions stay above the card.

## Example

```json
{"kind": "title-card", "at": 12.0, "out": 13.6, "text": "MEMORY"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview title-card [--start 19]` (the EXAMPLE sets `out` 2.5 so the sheet shows type-on and exit).

## Justyn reference and how ours differs

His title card (`raw/effects-reel/13-title-card.jpg`, catalogue #13): full-frame forest green, gold mono timecode,
a big cream serif "TITLE" typing on. Ours: the creator's paper and ink, Inter 900 (never a serif), one accent for the cursor
and underline, and a hard 1.6 s cap because it hides his face.

## Matched to the reference (2026-10-19 rebuild)

Reference: a hard cut to a full-frame brand-colour card, a small running monospace timecode, one or two big words
typing on over two lines, an underline, then a hard cut into the phone push. Ours now: one or two lines, a timecode
that runs every other frame, the same background as phone-frame, and `into_phone: true` to cut straight to a
phone-frame cued at this card's out with `start_scale` about 0.76.
