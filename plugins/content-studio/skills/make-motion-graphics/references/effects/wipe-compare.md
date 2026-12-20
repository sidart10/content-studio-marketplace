# wipe-compare

A before/after divider sweeps across the whole frame: a thin white line with a round ink handle (‹›) and two paper
pills, BEFORE on its left and AFTER on its right, riding with it. Everything left of the line is the flattened
"before" look (lower saturation and contrast); everything right of it is the take as it is. The line slides in from
the left edge, sweeps to its stops (right, left, then the centre by default) and slides back out to the left edge
before the line ends.

Module: `tools/editing/editorial/th_effects/compare.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

Any improvement the viewer can see in the picture itself: a grade, a cleaned-up edit, "raw versus finished",
"before Claude / after Claude". The take is the picture being compared, so it works best on a line about the look
of the video. It is the one effect that covers the face, by design: the comparison is the whole frame.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `stops` | `[0.68, 0.32, 0.5]` | Where the divider stops, as fractions of the frame width (0.29 to 0.71, so the pills stay inside x 96-984) |
| `step` | from the line length | Seconds between stops (0.5 to 0.9) |
| `before`, `after` | `"BEFORE"`, `"AFTER"` | Pill words, 8 characters max, set in caps |
| `filter` | `saturate(0.3) contrast(0.72) brightness(1.08)` | The CSS filter for the "before" side |
| `label` | none | Optional small line at the top; the handle drops 64 px to clear it |
| `y` | from the head band | The handle's centre: the headroom (head band − 70, at most 470), or over the hair on a lean-in line; leave unset |

How it is built: the "before" side is a full-frame pane in the front layer with a `backdrop-filter`, clipped to the
left of the divider by an inset `clip-path` that tweens in step with the divider's `x` (same duration and ease). It
filters everything under it, the take, the cut-out and any behind effect, so it is frame-synced by construction and
follows punch-ins. Timing: first sweep 0.7 s power3.out, later stops 0.55 s power3.out, pills fade in 0.25 s after the
cue, exit 0.3 s expo.in back to the left edge from `out` − 0.5. A hold over 3 s after the last stop drifts 40 px.

## Example

```json
{"kind": "wipe-compare", "at": 12.4, "before": "RAW", "after": "GRADED"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview wipe-compare [--start 19]`.

## Justyn reference and how ours differs

His grade slider (`raw/effects-reel/10-grade-slider.jpg`, catalogue #10): a vertical line with a round dark-green
handle sweeps across his face, flat footage on one side and graded on the other, with BEFORE / AFTER in small dark
mono pills at chest height.

We take the device only. Ours is the creator's kit: Inter 700 caps (30 px) on paper pills (they read over a bright wall and over
dark hair), an ink handle with a white ring, the handle in the headroom instead of across the chest so the pills
never sit on his mouth, and expo/power3 eases. The "before" side is the same take filtered, not a second grade. The first preview's milder filter (saturate 0.42) barely showed on this already-muted take, so the default is stronger.
