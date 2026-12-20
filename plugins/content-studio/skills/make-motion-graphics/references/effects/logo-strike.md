# logo-strike

One to three real app logos (the kit's app-icon tiles, with their names under them) pop into the headroom one after
another, a red strike bar (#ff4b3a) crosses them left to right, and they tumble up and out of the frame, spinning
outward from the centre. It is the logo version of the `strike` word effect.

Module: `tools/editing/editorial/th_effects/compare.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

"You don't need X anymore", a tool or app being replaced, "I stopped using…". The products must be the real ones
being named in the line. Strike a workflow, not a company: the line should say what replaces them (the creator's rule: never
knock a product), so pair it with the next line's effect showing the replacement.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `logos` | required | 1 to 3 `{slug, name, at}`. `slug` is a folder in `<banks>/third-party-logos/` (brands.tsv lists them); its `<slug>-tile.png` is embedded in the page, so nothing is copied into the build. `name` overrides the brands.tsv name; `at` cues that logo. `{src}` instead of `slug` uses a build-relative file (it must then be copied into the build) |
| `names` | `true` | Names under the tiles (Inter 600 30 px, shrunk to fit the slot) |
| `strike_at` | 0.35 s after the last pop | When the bar crosses |
| `drop_at` | `out` − 0.55 | When they tumble away: the struck logos hold while the line plays and the tumble is the exit. No tumble if it would come within 0.25 s of the strike; a hold over 2.8 s drifts to 104% |
| `size` | 200 with 250 px of headroom, 176 with 220, else 140 (a lean-in line) | Tile size in px (the tile PNG has about 7% transparent margin) |
| `label` | none | Optional small line at the top; the row drops 60 px to clear it |
| `y` | from the head band | Row top; leave unset |

Placement: centred row, slot = size + 44 px; top = max(`ctx.safe_top`, head band − (size + 40)). On a lean-in line
(head band near the top) the tiles shrink to 140 px and sit over the hair, above the face box. Timing: each tile 0.35
s expo.out (scale 0.6, y 30) staggered 0.12 s, bar 0.22 s power3.out (scaleX from the left), tumble 0.45 s power3.in
(up and out, ±70° outward, staggered 0.05 s), bar fades 0.2 s with it.

Logos are trademarks of their owners: nominative use only, never altered (the kit's README has the rights notes).

## Example

```json
{"kind": "logo-strike", "at": 4.2, "logos": [{"slug": "capcut"}, {"slug": "figma"}]}
```

Preview: `python3 -m tools.editing.editorial.effect_preview logo-strike [--start 19]`.

## Justyn reference and how ours differs

His icon strike (`raw/effects-reel/06-icon-strike.jpg`, catalogue #6): CapCut and Edits app icons pop in at the top
left, a red line strikes through them, they tumble off, with the word "strike." in an italic serif.

We take the device only. Ours is centred (the creator's rule), uses the shared logo kit's tiles, Inter names instead of his
serif, the same red bar as our word `strike`, and tumbles the logos up and away from the face instead of letting them
fall across it.
