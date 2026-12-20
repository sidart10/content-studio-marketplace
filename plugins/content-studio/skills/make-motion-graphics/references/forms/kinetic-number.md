# Kinetic number

One number that moves to its value and lands on the word that says it: a count-up, an odometer or a split-flap board.

- **Status:** `recipe-only`. Counters exist today only inside other builders: the mileage line of `tools.editing.vlog.graphics` *(optional Wave 2, if installed)*
  `place_stamp`, the bar values of `compose-editorial-short` (`bars`, `rows`), and the counter concept of
  `tools/motion/runtime/forms/quote_title.py`.
- **Renderer:** HyperFrames.
- **Default style:** `editorial-v1-9x16` for Shorts (Inter, `score_px` 124, `headline_px` 108); `vlog-family-v1-16x9`
  for a vlog (where a running distance usually belongs in the place stamp's mileage line). Long-form has no approved
  look for this form yet.
- **Placement:** full-frame (opaque, on the pack's paper), an overlay over footage, or a sub-composition mounted by
  `compose-editorial-short`.
- **Params:** `tools/motion/assets/forms/kinetic-number/params.schema.json`. **Assertions:** `tools/motion/assets/forms/kinetic-number/assertions.json`.

## Viewer jobs

- **Measure:** how much, how far, how fast, as a fact with its source.
- **Compare:** a before and after ("2% of the price"), when one number carries the comparison.
- **Payoff:** the landing is the beat; the number arrives exactly when it is said.

## Variants

| Variant | Feel | Use for |
|---|---|---|
| `count-up` (default) | the value eases to its target, decelerating | prices, percentages, counts, benchmark scores |
| `odometer` | mechanical digit wheels rolling to the target | distance, time, anything travelled |
| `split-flap` | a Solari board walking each cell to its character | places, dates, codes, a number with letters |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - component `count-up`: token-native counter that eases between values. Turn off its landing "restrained scale
    pulse" (numbers never overshoot, not even in scale).
  - component `number-wheel`: rolling digit counter (`odometer`).
  - component `slot-machine-roll`: a vertical reel between two values (an `odometer` alternative).
  - block `split-flap-board`: Solari board; every cell walks its drum through the intervening characters (`split-flap`).
  - block `mk-progress-stat`: big numeral with a thin progress track filling to value over max; the reference for a
    number with a fill (for example a share of a price).
  - components `conic-progress-ring`, `mk-usage-arc`: a percent ring that fills with the count.
- Avoid: block `apple-money-count` (green flash and money burst: flashing and particles are banned), component
  `number-pop-in` (blur-and-lift pop reads like the rejected bouncy pops), component `badge-pop` (elastic).
- Read: `~/.claude/skills/motion-graphics/categories/stat/module.md` (count-up timeline-driven by a proxy tween with
  `onUpdate`, tabular figures, 1.2 to 1.6 s then hold, label after the number lands),
  `~/.claude/skills/hyperframes-animation/blueprints/dataviz-countup.md`, and the rules `counting-dynamic-scale.md` and
  `stat-bars-and-fills.md` in `~/.claude/skills/hyperframes-animation/rules/`.

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| The value (and the starting value) | the facts register or claim ledger; the page it came from (captured with `gather-broll`) | Every on-screen number has a `source`. An unverified number appears only as someone's quoted words (title-card `quote`). |
| Source line | the same source, as short text | Editorial: in the header band or a source line, never a floating label over content |
| Unit, prefix, suffix | the script line | "$", "%", " mi", "x" |
| Landing time | the spoken word's time: `tools/editing/editorial/narration_timing.py` for Shorts, `tools/audio/narration/align_master.py` for long-form, the footage transcript for a vlog | converted once to seconds from the graphic's start (`land_at_s`) |

## Beats

| t (s) | What happens | Ease |
|---|---|---|
| 0.0 | Full frame: the starting value is on screen at frame 0 (an overlay may rise in over 0.3 to 0.42 s, 30 to 80 px) | `expo.out` |
| `land_at_s - count_s` | The count starts | `power2.out` or `expo.out` (decelerating) |
| `land_at_s` | The value lands on the spoken word, plus or minus 0.1 s | none |
| `land_at_s + 0.15` | Label and unit settle after the value (value first, then meaning) | `power2.out` |
| after the landing | Hold breathes: a camera push of 1.00 to 1.04 over about 1 s on full-frame pieces | `power3.out` |
| exit | Editorial lift-out with blur (`y -480`, `expo.in`, 0.2 s), or a fade on a vlog | per pack |

`count_s` is 0.8 to 1.6 s (2.2 s at most). Tabular figures in a fixed-width box so digits never shift. Integers round,
never jump past the target. When the in-between values could be read as claims, count from near the final value
instead of from zero (editorial lesson: count from the value minus 9 instead of from 30).

- **Small values** (under 10, like "2%"): counting 0, 1, 2 gives three readings and no motion worth the name. Count from 0 in tenths if the source gives decimals, or let the count carry the meaning instead: a share filling a whole (an arc of a ring, a sliver of a bar) while the digits step. Never start below zero.
- **The number's own move ends on the landing.** Any scale or position move of the number layer runs for the same span as the count and ends at `land_at_s`. `landsOnCue` counts a changing digit as motion (since 2026-10-21), so the decelerating count eases above work. Start the hold push at least 0.55 s after the landing so the 0.5 s settle window stays still (b05 practice brief, 2026-10-21).
- **Keep data-roles on the elements themselves.** `staysInFrame` covers every `[data-role]` element: an SVG the size of the whole canvas that carries a role leaves the frame as soon as the hold push scales it. Size the SVG to its own drawing, or put the role on the shape inside.
- **The exit belongs to the caller** when the card is a full-frame piece handed to `compose-editorial-short`: the card holds and breathes through its tail; the scene's lift-out is the editorial exit.
- **A quoted number** (someone's words, not a measured figure): its `copy[]` role is `quote` with `said_by`, the layer's `data-role` stays `number` for the assertions, the digits get curly quotes as `prefix`/`suffix`, and the attribution string must equal a `copy[]` entry exactly.

## Camera

Full-frame: one slow push after the landing (sketchnote and editorial both use 1.00 to about 1.04 to 1.07,
`power3.out`). Overlay: none. Never an end zoom that clips the number at the frame edge (editorial lesson).

## Sound

One soft hit on the landing (`click-soft.mp3` or `ping.mp3` from `tools/motion/explainer/assets/sketchnote-9x16-kit/sfx/`),
9 to 14 dB under the voice, placed by its peak. No per-digit ticks, no cash-register sounds.

## Default assertions

`tools/motion/assets/forms/kinetic-number/assertions.json`, in short:
- L2: full frame at 0 s on full-frame pieces; label text at least 64 px on 9:16 and 56 px on 16:9; the number at most
  4 % of frame height on a vlog overlay; no halo or light shadow.
- L3: the number only moves one way, never passes its target, reads exactly the target by `land_at_s`, settles within
  0.1 s of `land_at_s`, stays in frame, and the final hold breathes without new action.

## Knobs the creator may tweak

Starting value, count length, ease (from the allowed list), decimals, prefix and suffix, label wording, size within the
pack's limits, hold length.

## Approved examples

No standalone kinetic number has the creator's approval yet. Nearest approved pieces (graphics bank items, video / item):
- `VID-YYYY-MM-example / editorial-short`: editorial rows with the "2% of the price" kicker; the creator on v4 (2026-10-15):
  "This is good."
- `VID-YYYY-MM-example / editorial-short`: editorial bars and rows; "no i love this video this is very good"
  (2026-10-13).
- Sketchnote scale-contrast stamps with numbers: `VID-YYYY-MM-example / v4-b1` to `v4-b5` (2026-10-12, "this
  one is actually pretty fucking good. I absolutely love it."); sketchnote stays with `design-explainer-motion`.

## Rejects (the creator's words)

- 2026-10-12, Shorts bake-off: kinetic type lost to sketchnote pages ("I like the first one the best"; bank item
  `VID-YYYY-MM-example / bakeoff-b1-2-kinetic-type`, rejected). A kinetic number is data that lands, not a
  type show.
- 2026-10-12, clean-object kit (bouncy pops, keyword boxes): "one of the cheapest motion graphics I've ever seen".
- 2026-10-13, Haiku v3: the "2% of the price" kicker sat 7 px under a two-line source line and the floating source
  label covered page text ("that source ... is covering certain parts of the screen"); "can we create some checks for
  those things?"
- 2026-10-13, Meta v2c: the end graphic "just stays as is on the page" (a frozen hold).
- Editorial frame-probe catches (lessons.md): a count-up showing misleading in-between values; a big number clipped
  at the frame edge by an end zoom; bar numbers near max running off the frame.
- 2026-10-18 plan: "3,000 miles later!" against an estimated, unverified 1,950 miles. A number without a source is a
  quote or nothing.

## Current tools

- `tools/editing/vlog/graphics.py` `place_stamp` (`mile_from`, `mile_to`: proxy tween, `Math.round`, en-US grouping). *(optional Wave 2, if installed)*
- `tools/editing/editorial/build_composition.py` forms `bars` and `rows` (whole editorial Shorts only).
- `tools/motion/runtime/forms/quote_title.py` concept `counter` (ink odometer on paper for a quoted number).
