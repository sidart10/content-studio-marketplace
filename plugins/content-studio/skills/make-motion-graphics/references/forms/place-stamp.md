# Place stamp

A small, quiet line of type that says where and when, sometimes with how far: "JOSHUA TREE / SATURDAY, 25 MAY /
MILE 144".

- **Status:** `plain` and `mileage` are `ready` (`tools/editing/vlog/graphics.py` kind `place_stamp`, kit *(optional Wave 2, if installed)*
  `vlog-graphics-v7`; the recipe wraps it until a `tools/motion/runtime/forms/` builder exists). `odometer` and `date` are
  `recipe-only`.
- **Renderer:** HyperFrames.
- **Default style:** `vlog-family-v1-16x9` (trial): Inter caps, lower-left, about 2.6 % of frame height.
- **Placement:** an overlay (`mov-4444-alpha`) over footage, or over the paper margin beside a print (`on_paper`).
- **Params:** `tools/motion/assets/forms/place-stamp/params.schema.json`. **Assertions:** `tools/motion/assets/forms/place-stamp/assertions.json`.

## Viewer jobs

- **Orient:** where we are and which day, on the first shot of a place or a leg.
- **Measure:** the running mileage on the vlog's spine ("the road trip actually is the story", the creator, 2026-10-17).
- It never competes with the picture: small, quiet, consistent.

## Variants

| Variant | Shows | Notes |
|---|---|---|
| `plain` (default) | short rule, place, a date or region line | `tools.editing.vlog.graphics` `place_stamp` without miles *(optional Wave 2, if installed)* |
| `mileage` | plus a "MILE 144" line that counts from `mile_from` to `mile_to` | `tools.editing.vlog.graphics` counter: integers, en-US grouping *(optional Wave 2, if installed)* |
| `odometer` | the mileage as rolling digit wheels | the Phase 0 title concept "an odometer in the place-stamp idiom" |
| `date` | a date-back stamp (camcorder-style date) | for footage; the orange film date on Snapshot prints belongs to photo-moment |

The rubber stamps in sketchnote pages (pack `sketchnote-v1-9x16`, `stamp.wav`) are a different idiom and stay with
`design-explainer-motion`.

## Renderer and starting blocks

- Today: `graphics.py SPEC.json OUT_DIR` with `{"graphics": [{"id", "kind": "place_stamp", "seconds", "place", "sub",
  "mile_from", "mile_to", "on_paper"}]}`. Output `place_stamp-<hash>.mov`, a new name whenever spec, tokens or kit change.
- Registry pieces (exact catalog names):
  - component `number-wheel`: rolling digit counter (the `odometer` variant).
  - component `count-up`: eases between values. Its landing "restrained scale pulse" must be off (`noOvershoot`
    with `scaleMax` 1.0).
  - component `slot-machine-roll`: a vertical reel from one value to another (alternative odometer feel).
  - component `tracking-in`: a letter-spacing reveal for the place caps.
  - component `separator`: the one-pixel rule with a seek-safe progress reveal.
  - block `camcorder-hud`: an editable date placeholder and counter, as a reference for `date`; its REC and battery
    chrome is not used.
- Layout references only: blocks `lt-kicker-name` and `lt-accent-underline` (cardless, for footage). Both are
  text-shadowed for legibility, which the halo rule limits.
- HyperFrames rules: `~/.claude/skills/hyperframes-animation/rules/counting-dynamic-scale.md` (counters driven by a
  proxy tween and `onUpdate`, never `tl.call`).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Place | The creator's spelling; the scene cards (`analysis/scenes`) or GPS place match | Public names only; people are "my dad", "my mom" in public text |
| Date line | EXIF date of the first clip of the place (footage bank) | The trip ran 25 May to 22 June 2024; the 3 to 7 June gap has no footage |
| Miles | `tools/motion/runtime/route.py` leg distances (cumulative), or the car's trip log | `edit/v05/facts-mileage.json` is an agent estimate, "NOT measured": never on screen as fact. Record `mile_source`. |

## Beats

Reference: `tools.editing.vlog.graphics` `place_stamp` with the pack's motion tokens (`in_s` 0.7, `out_s` 0.5, `rise_px` 14). *(optional Wave 2, if installed)*

| t (s) | What happens | Ease |
|---|---|---|
| 0.1 | Rule, place and lines rise 14 px and fade in, 0.12 s apart | `power2.out`, 0.7 s |
| 0.5 | Mileage counts from `mile_from` to `mile_to` over min(2.2 s, T-1.2 s) | `power1.inOut` |
| after the count | Hold; the footage carries the motion | none |
| T-0.55 | The whole stamp fades out over 0.5 s | `sine.in` |

Lengths: 3.5 to 4.5 s (research: odometer 3 to 4 s per leg). Over footage the stamp ends with its shot: it never runs
into the next shot or print (`tools.editing.vlog.check_vlog_picture` `text-over-picture`). *(optional Wave 2, if installed)*

## Camera

None. The stamp sits still on the shot; the shot moves under it.

## Sound

None by default. If the counter needs a landing, one soft hit (`click-soft.mp3` from the kit SFX) 9 to 14 dB under the
voice, placed by its peak. No ticking per digit.

## Default assertions

`tools/motion/assets/forms/place-stamp/assertions.json`, in short:
- L2: place at least 36 px and its glyphs at most 4 % of frame height (`limits.stamp_height_pct`), lines at least
  22 px; on
  paper, no shadow of any kind; over footage, no white halo or stroke (a soft dark shadow is allowed until the creator decides).
- L3: readable by 0.8 s; stays inside the 16:9 safe box (54 px margin); the counter only climbs, never passes
  `mile_to`, and
  reads exactly `mile_to` by T-0.7 s (or lands on `land_at_s` when a cue is given); no static window over 3 s.

## Knobs the creator may tweak

Wording of the place and the date line (date format), counter on or off, count length, position (`lower-left`,
`top-left`), `on_paper`, size within 2.5 to 4 % of frame height.

## Approved examples

- The Joshua Tree style sample v10s used `place_stamp` with mileage; the creator on v10s (2026-10-18): "This is a much better
  vlog... The rest looks all right." The sample as a whole is not approved and the vlog pack is a trial.
- Its sibling, the example vlog day titles (`tools/assets/brand/editorial_titles.py`, Newsreader + Inter, "1 · Editorial serif" picked
  2026-10-13), shipped in the cut the creator approved on 2026-10-14 ("This is great").
- No place stamp is logged in the graphics bank yet.

## Rejects (the creator's words)

- 2026-10-17, N002 on v09: "The fonts are so big and so ugly, like the title logo." Stamps stay at or under 4 % of
  frame height.
- 2026-10-13, example vlog v05 (Helvetica through PIL): "the font is very mediocre". Brand fonts only.
- 2026-10-18, N007 (about the map labels, applied to all type): "remove that white shading around the fonts and
  everything."
- 2026-10-18, v10s-b (agent review, not the creator's words): the dark scrim on paper read as a grey smudge (on paper: ink, no
  shadow); the stamp ran into the next shot's print (overlays end with their shot).
- Data: "3,000 miles later!" is a speaker's line; the estimate is about 1,950 mi and unverified. A counter shows verified
  miles or nothing.

## Current tools

- `tools/editing/vlog/graphics.py` `place_stamp`: plain and mileage, over footage (dark radial scrim plus a dark *(optional Wave 2, if installed)*
  text-shadow) or `on_paper` (ink, no shadow).
- `tools/editing/vlog/check_vlog_picture.py`: `text-size` (stamps at or under 4 %, measured from the alpha), *(optional Wave 2, if installed)*
  `text-over-picture`.

## Open

- Over footage, `tools.editing.vlog.graphics` keeps a dark text-shadow and scrim for legibility; `vlog-family` grammar says type over *(optional Wave 2, if installed)*
  footage is "white with an outline". Whether over-footage stamps keep any shadow after N007 is the creator's call (also listed
  in `../craft-canon.md` §14). The default assertion allows a soft dark shadow and forbids every light one.
