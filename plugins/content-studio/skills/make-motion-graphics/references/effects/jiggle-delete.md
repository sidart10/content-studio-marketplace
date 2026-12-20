# jiggle-delete

An iPhone "edit mode" tray rises into the headroom: a small mono title (`EDIT MODE`), an "N apps" count and 2 to 5
app icons with names. Minus badges pop onto every icon and the icons wiggle. On cue, the badge presses and the icon
shrinks away; the rest slide together and the count ticks down. When one is left it stops wiggling, loses its badge
and steps forward, and the count turns to an accent "Done".

Module: `tools/editing/editorial/th_effects/ui_apps.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

"I replaced all of these with one", "I deleted four apps", "you don't need X, Y or Z any more". The kept app is the
point of the line. Name real products only for what they are (nominative use, the logo kit's rule); never imply one
endorses anything, and don't use it to knock a product (social-posts rule: never knock a product).

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` |
| `apps` | required | 2 to 5 `{app, name, at, logo}`. `app` is a slug from `<banks>/third-party-logos/brands.tsv`; its mark is embedded from the kit (`color.svg`, or `mono.svg` tinted with the brand hex) on a white icon tile. `name` overrides the kit name (10 characters max). `at` is when this one is removed. `logo` is a picture path relative to the build folder for an app the kit lacks (filled edge to edge, as a real app icon) |
| `keep` | the last app | Index or slug of the app left at the end |
| `label` | `"EDIT MODE"` | The tray title, set in caps (18 characters max) |
| `y` | from the head band | Tray top; leave unset |

Without `at` on the apps, removals start 0.9 s after the cue and are spaced 0.32-0.6 s apart to fit before `out`.
Size: (160 × N + 12 × (N − 1) + 60) × 258 px, centred; top = max(`ctx.safe_top`, head band − 268). Timing: tray
0.38 s expo.out, badges power3.out staggered from +0.3 s, wiggle ±1.8° (sine, it is a loop, not an entrance), each
removal 0.22 s expo.in and the rest close up in 0.36 s expo.out. A hold over 2.5 s after "Done" drifts slowly.

## Example

```json
{"kind": "jiggle-delete", "at": 20.1, "apps": [{"app": "capcut"}, {"app": "runway"}, {"app": "figma"}, {"app": "claude"}], "keep": "claude"}
```

(Leave out `at` on the apps unless the line names each one; set it to the spoken word when it does.)

Preview: `python3 -m tools.editing.editorial.effect_preview jiggle-delete [--start 19]`.

## Justyn reference and how ours differs

His jiggle delete (`raw/effects-reel/09-jiggle-delete.jpg`, catalogue #9): a cream iOS tray titled "EDIT MODE" with
"4 apps", CapCut, Edits, InShot and Premiere icons with minus badges, across his chest.

We take the device only. Ours sits in the headroom; the tray is the creator's paper, the title and "Done" his accent, names
in Inter and the title and count in a system mono. Icons come from the creator's own logo kit, not his screenshots, and the
apps are whatever the creator's line names. His icons bounce out; ours shrink away with expo.in (no bounce), and ours ends on
the kept app stepping forward with "Done", a payoff beat his doesn't have.

## Motion fix (2026-10-19)

The creator saw "glitches" (sampler v03 N011). Measured frame by frame with check_motion.py: the remaining icons slid into the gap
with expo.out, 34-40 px in their first frame from rest, the deleted icon collapsed in two frames, and the count changed
before the icon was gone. Now: the icon shrinks away over 0.3 s (power2.in), the others glide over 0.45 s
(power2.inOut), and the count changes once it has gone. check_motion.py reports no jolts.
