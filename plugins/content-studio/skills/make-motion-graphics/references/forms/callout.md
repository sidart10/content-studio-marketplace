# Callout

A mark that points at something real on screen: a highlight drawn behind an exact line of text, a circle around a
control, an arrow to it.

- **Status:** `recipe-only`. The parts exist: OCR-exact highlight rectangles from
  `tools/editing/editorial/find_text_boxes.py`, and the highlight inside editorial `page-zoom` scenes.
- **Renderer:** HyperFrames. The Resolve OGraf title `creator-keyword-callout` (VD-002 annotation language) exists for hand
  placement in long-form edits.
- **Default style:** `editorial-v1-9x16`: accent at 20 % opacity, drawn left to right on the spoken word.
- **Placement:** an overlay on a capture, a page zoom or a screen recording; or a sub-composition inside an editorial
  Short.

## Viewer jobs

- **Prove:** this exact sentence or number on the real page is the source.
- **Point:** look here now (a control, a field, a line of code).

## Variants

| Variant | Mark |
|---|---|
| `highlight` (default) | a marker band behind a line or phrase, swept on left to right |
| `circle` | an ellipse drawn around a target |
| `arrow` | a short arrow drawn to a target, with an optional small label |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - component `inline-highlight`: a marker-style band behind text through a CSS scale variable (`highlight`).
  - block `mk-callout-highlight`: word-by-word emphasis driven by one scalar, to sync with a voice.
  - component `yt-feather-highlight`: dims the frame except a feathered ellipse that can glide between targets.
  - component `yt-circle-pointer`: a draw-on ellipse around a target (drop its countdown chip).
  - component `outline-draw`: a rounded outline that draws clockwise around a region.
  - component `vox-annotate`: a keyword marked while a thin connector draws to a small label.
  - component `cursor-annotate`: a pen hand-draws a loop, underline or arrow around a region.
  - component `ui-focus-zoom`: the camera zooms and pans to an anchored region and holds.
- Sketchnote only (hand off to `design-explainer-motion`): components `hw-callout-circle`, `hw-arrow`, `hw-underline`,
  `hw-box-label`, `marker-highlight`.
- Read: `~/.claude/skills/motion-graphics/categories/webpage/module.md` (highlights swept on, never pre-applied; anchor
  to real element positions) and the rules `coordinate-target-zoom.md`, `css-marker-patterns.md`.

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| The page or screen | `tools/assets/broll/capture_page.py` (capture), a screen recording, or editorial `page-zoom` material | real material only |
| Target rectangle | `python3 -m tools.editing.editorial.find_text_boxes <capture> --phrase "..."` (Apple Vision OCR), or the element's measured box from the captured DOM | never estimated from character positions |
| Cue | the spoken word | the mark lands on the word |

## Beats

Zoom to the line first (editorial `zoom`: `power3.inOut`, 0.6 to 0.7 s, at most 2x), then the mark draws on its word:
highlight sweep 0.3 to 0.42 s `expo.out`; circle or arrow draw 0.3 to 0.5 s `power2.out`. One mark at a time; the
previous mark dims or clears before the next.

## Camera

The zoom that frames the target is the camera; it holds while the mark draws, then drifts slightly.

## Sound

None, or one soft hit where a circle closes. No pen or scratch sounds on the draw.

## Default assertions (until `assets/forms/callout/` exists)

- L2: the mark's box matches the OCR rectangle within 4 px (`reaches` with the OCR box as target); no chip, kicker,
  label or caption covers a line of the page (`check_layout.py` page-line check); the target sits above the caption
  band; centred on 9:16.
- L3: the mark `landsOnCue` on its word within 0.1 s; `before`: the zoom settles before the mark draws; `keepsMoving`
  with `maxStaticSec` 2.5.

## Knobs the creator may tweak

Which phrase, mark type, accent strength (around 20 %), zoom level up to 2x, hold length.

## Approved examples

- Editorial page zooms with OCR highlights: `VID-YYYY-MM-example / editorial-short` (2026-10-13) and
  `VID-YYYY-MM-example / editorial-short` (v4, "This is good.").

## Rejects (the creator's words)

- 2026-10-13, Haiku v3: the floating source label "is covering certain parts of the screen". Sources live in a header
  band across the top.
- 2026-10-12, OpenAI–HF v1: text "overlapping over other text".
- 2026-10-11, memory video: text-only pops "just look awkward".
- 2026-10-12, clean-object kit's extruded keyword boxes: "one of the cheapest motion graphics I've ever seen".
- 2026-10-13: "all the visuals need to be properly centered man" (Meta); "shouldn't this be centered?" (OpenAI–HF b08).

## Current tools

- `tools/editing/editorial/find_text_boxes.py` (OCR rectangles), `tools.editing.editorial.build_composition` `page-zoom`,
  `check_layout.py`.
- `tools/editing/resolve/ograf` `creator-keyword-callout` (Resolve, placed by hand). *(optional Wave 2, if installed)*
