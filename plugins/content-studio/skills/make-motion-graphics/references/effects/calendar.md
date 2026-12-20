# calendar

A tear-off desk calendar rises into the headroom: an ink binding strip with two rings, and a pad of paper pages
showing the month (small caps), a big day number and the weekday. Pages tear away one after another (or flip up over
the binding) until the target date shows, then an accent ring circles the day.

Module: `tools/editing/editorial/th_effects/objects.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

A date that matters to the line: a launch day, a deadline, "it took three days", "on the 18th". Tearing pages shows
time passing; set `tear: 0` to just show the date.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `month` | `""` | Small caps line, 10 characters max ("October", "Oct") |
| `day` | required | Target day, a whole number 1 to 31 |
| `weekday` | `""` | Target weekday, 12 characters max. A day name ("Sunday") also gives the torn pages their weekdays, counted back |
| `tear` | `3` | Pages torn before the target (0 to 6); the first page shown is `day − tear`, so it must be 1 or later |
| `style` | `"tear"` | `tear`: each page rips from its top-left corner and is tossed right. `flip`: each page flips up over the binding |
| `tear_at` | `at + 0.5` | When the first page goes; pages follow every 0.16 s (closer for long tears, under about a second in all) |
| `mark` | `true` | The accent ring around the target day, 0.25 s after the last page |
| `scale` | from the headroom | 1 to 1.3: the pad grows to fill a tall headroom (1.0 on a lean-in line) |
| `label` | none | A small line above the pad (placed by the module; moves below an index-panel when one is up) |
| `y` | from the head band | Pad top; leave unset |

Size: 300 × 232 px at scale 1 (up to 390 × 302 at 1.3), centred; top = max(`ctx.safe_top` (or below the label),
head band − its height − 10). Only the top page shows until it starts to go, so pages never stack their text. Timing: entrance 0.4 s
expo.out; each page 0.34 s power3.in (tear) or 0.26 s power3.in (flip); ring 0.35 s expo.out. The month uses a
deeper shade of the accent so it passes 3:1 on paper.

## Example

```json
{"kind": "calendar", "at": 6.2, "month": "October", "day": 18, "weekday": "Sunday", "tear": 3, "tear_at": 6.8}
```

Preview: `python3 -m tools.editing.editorial.effect_preview calendar [--start 19]`.

## Justyn reference and how ours differs

From his "3 styles" reel notes and his October "upper widget panel" reels (lists, dials, calendars; analysis.md):
a tear-off calendar in the headroom. We take the device only: the creator's paper, ink and accent in Inter, no serif and no
green; pages leave with power3, never a bounce; dates come from the creator's own line.
