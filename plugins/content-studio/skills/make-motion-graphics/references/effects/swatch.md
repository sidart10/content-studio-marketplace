# swatch

A white strip of 3 to 5 empty dashed colour chips rises into the headroom and an eyedropper drops onto the first
chip. It hops chip to chip: at each one it dips, its glass fills with the colour, the chip pours full from the top
and the hex code and a small name appear under it. The dropper lifts away after the last sample; the strip holds
until the line ends.

Module: `tools/editing/editorial/th_effects/compare.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

Brand, colour and design talk shown as a process: "it pulled the palette from my thumbnail", "match the brand
colours", a design system's tokens. The colours are the effect's fields, so they must be true: sample them from the
real frame, logo or page being talked about (a colour picker on a still), never invented.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `swatches` | required | 3 to 5 (4-5 reads best) `{hex, name, at}`: a 6-digit hex (with or without #), a name of 10 characters or fewer (set small in caps), and an optional cue for that sample |
| `place` | `"top"` | `"top"`: the headroom, or over the hair on a lean-in line. `"lower"`: across the lower body, 70 px under the lowest chin of the line, only if it ends above y 1480 (the captions); otherwise it falls back to the top and the build's placements line says so |
| `label` | none | Optional small line at the top; the strip drops 60 px to clear it |
| `y` | from the head band | Strip top; leave unset |

Size: (150 × n + 18 × (n − 1) + 52) × 172 px, centred (874 px wide with 5); hex Inter 700 30 px with tabular figures,
name Inter 500 20 px caps. Top = max(`ctx.safe_top` + 76, head band − 172); the 76 px above it is the dropper's room
(a 42 × 112 px eyedropper tilted 32°). Timing: strip 0.35 s expo.out, dropper 0.3 s expo.out 0.15 s later,
first sample 0.45 s after the cue and one every 0.32 s (hop 0.18 s power3.out, dip 0.07 s, chip pour 0.22 s
power3.out, hex 0.22 s expo.out), dropper leaves 0.55 s after the last sample.

On the 2026-10-18 test take the chin sits at y 1500-1650, so `"lower"` has no room there and falls back to the top.

## Example

```json
{"kind": "swatch", "at": 8.1, "swatches": [{"hex": "#F4F1EA", "name": "wall"}, {"hex": "#8C6F58", "name": "shirt"},
 {"hex": "#1E1A17", "name": "hair"}, {"hex": "#D97757", "name": "accent"}]}
```

Preview: `python3 -m tools.editing.editorial.effect_preview swatch [--start 19]`.

## Justyn reference and how ours differs

His eyedropper grade (`raw/effects-reel/11-eyedropper-grade.jpg`, catalogue #11): an eyedropper samples colours from
the frame and a cream strip of five chips with mono hex codes and small labels (WALL, MAT, SHIRT, CAP, SKIN) builds
across his chest, then the whole frame re-grades.

We take the device only: the strip, the dropper, hex plus name. Ours is a white card in the headroom (never across
the chin), Inter with tabular figures for the hex, chips that start as dashed outlines so the filling is the motion,
and no re-grade (grading belongs to `grade-video`; a before/after look is `wipe-compare`).
