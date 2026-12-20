# Forms: the router table

Intake (`../intake.md`) reads the creator's request, checks `hand-offs.md` first, then finds the form here. The form decides the structure (what moves, in what order, from which data); the style pack decides the look. Each form has a recipe (`<form>.md` beside this file) and, once its builder exists, a params schema and default assertions under `../../assets/forms/<form>/`. A request that fits no row is a one-off: say so, run the concept loop (styleframes first, the creator picks) and record it as a candidate form.

## How to route

1. **Hand-offs first.** Diagrams, explainer mechanisms, sketchnote pages, captions, subtitles, whole editorial Shorts, channel-wide pieces (end screens, stings, bookends, title kits), thumbnails, Short covers, and colour grading are owned elsewhere (`hand-offs.md`). Stop and send them back to the caller with the owner named.
2. **Match the cue.** The creator's words in the left column are examples, not keywords. When two forms fit, pick by the viewer job: orient (where, when) → `route-map` or `place-stamp`; measure (how far, how much) → `kinetic-number`; mark (a new day, chapter, title) → `title-card`; prove (show the source) → `post-card`, `callout`, `chart`; show how → `ui-recreation`; name (who) → `lower-third`; connect two shots → `transition`.
3. **Explanations and flows.** A graphic that explains across several script beats, runs over 15 s, or shows a mechanism or flow (what one part sends, asks, or hands to another) is an explanation first and a form second: route through `design-explainer-motion`'s three concepts, Concept Gate, and animatic (or the Story gate in `../../SKILL.md`) before styleframes. Use `system-diagram` for flows where something visibly travels each link; `connector-map` is only for lineage and relations (who built on what). An approved look does not exempt a new explanation.
4. **Variant.** Take it from the request; otherwise the first row of the form is the default. A title led by a quoted estimate routes to `quote` unless a `measured` decision is recorded in `decisions[]` (and verified in `inputs[]`).
5. **Style pack.** The caller's style hint wins; otherwise the default below for the video's format. A look in `<brand>/rejected.md` or the pack's rejects is refused at L0. A vertical request (9:16, Short, Reel) never receives a 16:9 pack without asking.
6. **Status.** `ready`: a builder exists today. `recipe-only`: build from the named registry blocks via `tools/motion/runtime/project.py`; the first approved exemplar becomes the builder.

## Router

Renderer values are the spec's `build.renderer`: `hyperframes` (default) or `resolve` (only when optional Wave 2 Resolve integration is installed and editability is required). Packs live under `<brand>/styles/`.

| Intent cues | Form | Variant | Renderer | Default style pack | Builder |
|---|---|---|---|---|---|
| "animated map from A to B", "show the drive", "map for this leg" | route-map | regional | hyperframes | documentary-v0-16x9 | ready: `tools/motion/runtime/forms/route_map.py` |
| "whole trip", "overview map", "all three regions" | route-map | national | hyperframes | configured pack | recipe-only (optional Wave 2 vlog map helper if installed) |
| "walk around town", "drive through the park" | route-map | local | hyperframes | configured pack | recipe-only |
| "location title", "where we are", "place name" | place-stamp | plain | hyperframes | configured pack | ready: `tools/motion/runtime/forms/place_title.py` / `date_stamp.py` |
| "mileage", "how far so far", "mile counter" | place-stamp | mileage | hyperframes | configured pack | optional Wave 2 vlog helper if installed |
| "odometer", "rolling digits" (on a place card) | place-stamp | odometer | hyperframes | configured pack | recipe-only |
| "date stamp", "camcorder date" | place-stamp | date | hyperframes | configured pack | ready: `tools/motion/runtime/forms/date_stamp.py` |
| "count up to", "big number", "stat" | kinetic-number | count-up | hyperframes | editorial-v1-9x16 (Shorts); configured 16:9 pack | recipe-only |
| "odometer", "digits rolling" | kinetic-number | odometer | hyperframes | configured pack | recipe-only |
| "departure board", "split-flap" | kinetic-number | split-flap | hyperframes | per video | recipe-only |
| "chapter card", "chapter title" | title-card | chapter | hyperframes | configured pack | ready: `tools/assets/brand/editorial_titles.py` |
| "chapter strip", "date the chapter" (documentary) | title-card | chapter-strip | hyperframes | documentary-v0-16x9 | ready: `tools/motion/runtime/forms/title_card_chapter_strip.py` |
| "Day 2 title", "day card" | title-card | day | hyperframes | configured pack | ready: `tools/assets/brand/editorial_titles.py` kind `day` |
| "opening title", "film title" | title-card | opener | hyperframes | configured pack | ready: `tools/assets/brand/editorial_titles.py` kind `title` |
| "end card", "closing title" | title-card | end | hyperframes | configured pack | ready: `tools/assets/brand/editorial_titles.py` kind `end` |
| "quote line on screen", "attributed estimate" | title-card | quote | hyperframes | configured pack | ready for styleframes: `tools/motion/runtime/forms/quote_title.py` |
| "kinetic title" | title-card | kinetic | hyperframes | configured pack | recipe-only |
| "episode title" (long-form talking video) | title-card | episode | hyperframes | channel brand (`build-channel-brand`) | ready via `tools/assets/brand/editorial_titles.py` |
| "photo burst", "snapshot" | photo-moment | snapshot | hyperframes | configured pack | ready: `tools/motion/explainer/snapshot_burst.py` |
| "this photo as a print", "still with a slow push" | photo-moment | print | hyperframes | configured pack | optional Wave 2 vlog helper if installed |
| "collage", "photo grid" | photo-moment | collage | hyperframes | configured pack | recipe-only |
| "bar chart", "compare three models", "benchmark" | chart | bar | hyperframes | editorial-v1-9x16 | ready inside editorial Shorts (`compose-editorial-short`); standalone recipe-only |
| "line chart", "trend over the year" | chart | line | hyperframes | editorial-v1-9x16 | recipe-only |
| "timeline", "how it happened" | chart | timeline | hyperframes | editorial-v1-9x16 | recipe-only |
| "lineage", "who built on what", "connector lines" (relations only; single beat <= 15 s) | chart | connector-map | hyperframes | documentary-v0-16x9; editorial-v1-9x16 | ready: `tools/motion/runtime/forms/chart_connector_map.py` |
| "system diagram", "node diagram", "how the parts talk" (flows; Story gate first if multi-beat) | chart | system-diagram | hyperframes | editorial-v1-9x16 | ready: `tools/motion/runtime/forms/chart_system_diagram.py` |
| "tilt onto a list", "the steps" (documentary) | chart | tilt-list | hyperframes | documentary-v0-16x9 | ready: `tools/motion/runtime/forms/chart_tilt_list.py` |
| "a new badge arrives", "biggest rise yet" (documentary) | chart | badge-rise | hyperframes | documentary-v0-16x9 | ready: `tools/motion/runtime/forms/chart_badge_rise.py` |
| "highlight this line", "underline the sentence" | callout | highlight | hyperframes | editorial-v1-9x16 | recipe-only (OCR rects: `tools/editing/editorial/find_text_boxes.py`) |
| "circle this", "point at it", "arrow to button" | callout | circle, arrow | hyperframes | editorial-v1-9x16 | recipe-only |
| "show the X post", "that comment" | post-card | x-post, comment | hyperframes | editorial-v1-9x16 | recipe-only (real capture: `tools/assets/broll/capture_page.py`) |
| "blog post", "headline from site" | post-card | article | hyperframes | editorial-v1-9x16 | recipe-only (`page-zoom` inside editorial Shorts) |
| "launch page", "highlight what the page says" (documentary) | post-card | document | hyperframes | documentary-v0-16x9 | ready: `tools/motion/runtime/forms/post_card_document.py` |
| "exact words on a card", "quote card" (documentary) | post-card | torn-quote | hyperframes | documentary-v0-16x9 | ready: `tools/motion/runtime/forms/post_card_torn_quote.py` |
| "rebuild the UI", "settings screen" | ui-recreation | ui | hyperframes | editorial-v1-9x16 | recipe-only |
| "cursor clicking Share", "cursor demo" | ui-recreation | cursor-demo | hyperframes | editorial-v1-9x16 | recipe-only |
| "lower third", "name and title" (long-form) | lower-third | long-form | hyperframes | channel brand (`build-channel-brand`) | `make-motion-graphics` HyperFrames template / `editorial_titles.py` |
| "name tag", "who this is" | lower-third | name-tag | hyperframes | configured pack | ready: `tools/assets/brand/editorial_titles.py` kind `name` |
| "transition", "day change", "light leak" | transition | leak | hyperframes | configured pack | ready: `python3 -m tools.editing.longform.render_transition leak` |
| "whip to the next place", "push through" | transition | whip, push | hyperframes | configured pack | ready: `python3 -m tools.editing.longform.render_transition whip`, `push` |
| "logo reveal", "brand close" | logo-reveal | wordmark | hyperframes | channel brand (`build-channel-brand`) | recipe-only |
| "canvas engine" | canvas | page | hyperframes | editorial-v1-9x16 | ready: `tools/motion/runtime/forms/canvas.py` |
| "transit map", "metro map", "career map" | canvas | page | hyperframes | transit-map-v1-9x16 | ready: `tools/motion/runtime/forms/canvas.py` with `tools/motion/runtime/engines/transit-map/` |
| "explain how it works", "diagram", "sketchnote page", "pop" | hand-off | | | | `design-explainer-motion` (`hand-offs.md`) |
| "3D shot", "in Blender", "exploded view" | hand-off | | | | `make-3d-shots` (if Wave 2 is installed) |
| "Manim", "maths animation", "gradient descent" | hand-off | | | | `make-math-animation` (if Wave 2 is installed) |
| "react to my hands", "follows my hands", "birds around me", "swarm" | hand-off | | | | `make-reactive-effects` (if Wave 2 is installed) |
| "captions", "subtitles" | hand-off | | | | `tools.editing.vertical.burn_captions`, editorial `caption_words` (or optional Wave 2 `subtitle_cues`) |
| "make the Short", whole editorial Short | hand-off | | | | `compose-editorial-short` (`hand-offs.md`) |
| "end screen", "intro sting", "bookend" | hand-off | | | | `build-channel-brand` (`hand-offs.md`) |
| "thumbnail" | hand-off | | | | `design-video-thumbnail` (`hand-offs.md`) |
| "Short cover", "Reel cover" | hand-off | | | | `social-derivatives` (`tools.packaging.covers.make_short_covers`) |
| "LUT", "grade", "colour grade" | hand-off | | | | `grade-video` (if Wave 2 is installed) |

Defaults by format, when no pack is named: Shorts → `editorial-v1-9x16` for news, launch, demo and comparison, sketchnote (hand-off) for explainers; documentary → `documentary-v0-16x9`; long-form talking video → channel brand (`build-channel-brand`).

## Files per form

| File | Holds | Read by |
|---|---|---|
| `references/forms/<form>.md` | viewer jobs, renderer, starting blocks, inputs and sources, beats, camera, sound, assertions, knobs, approved examples, rejects, current tool | the agent |
| `assets/forms/<form>/params.schema.json` | JSON Schema (2020-12) for the spec's `form_params` | `python3 -m tools.motion.mmg validate` (L0) |
| `assets/forms/<form>/assertions.json` | the form's default L2 and L3 assertions | `python3 -m tools.motion.mmg check` (merged with pack + piece) |
| `assets/forms/<form>/template/` | recipe-owned HTML/code when the builder is not a `tools/motion/runtime/forms/*.py` module | the builder |

## Assertion files

```json
{
  "form": "route-map",
  "version": 1,
  "selectors": {"route": "#route", "tip": "#tip"},
  "assertions": [
    {"id": "frame0-full", "kind": "appearsBy", "level": "L2", "severity": "error", "selector": "#base", "bySec": 0,
     "why": "Full frame at 0 s"}
  ]
}
```

- `id`: unique in the file; piece assertions override by reusing `id` or drop with `{"id": "...", "off": true, "reason": "..."}`.
- `level`: `L2` (measured layout) or `L3` (motion). `severity`: `error` blocks; `warn` reports a review flag.
- `when` (optional): `variant`, `placement`, `sits_over`, `aspect`, `pack`, `has_param`, `param`.
- Times are seconds from the graphic's start or `"end"`, `"end-1.5"`, `"param:<key>"`, `"param:<key>+0.2"`.
- Values may use `{"token": "<dotted path in tokens.json>", "default": n}`.
- Text is located by `data-role` (`title`, `label`, `number`, `sub`, `credit`, `caption`).

### Kinds

| Kind | Fields | Passes when | Runs in |
|---|---|---|---|
| `appearsBy` | `selector`, `bySec` | visible (opacity >= 0.5) by `bySec` | HyperFrames `check` |
| `before` | `a`, `b` | `a` first appears strictly before `b` | HyperFrames `check` |
| `staysInFrame` | `selector`, optional `marginPx` | box stays on canvas / inside margin | HyperFrames `check` / probe |
| `keepsMoving` | optional `withinSelector`, `maxStaticSec` | no static window > `maxStaticSec` | HyperFrames `check` |
| `reaches` | `selector`, `bySec`, `target`+`tolerancePx` or `value` | reaches and holds target/value | probe |
| `followsGeometry` | `selector`, `geometry`, `samples`, `tolerancePx` | path stays within tolerance of input geometry | probe (planned) |
| `labelTrailsTip` | `labels`, `anchors`, `tip`, `minLagSec`, `maxLagSec` | label appears after tip passes anchor | probe |
| `landsOnCue` | `selector`, `at`, `toleranceSec`, `event` | appears or settles within tolerance of cue | probe |
| `noOvershoot` | `selector`, `value`, optional `scaleMax` | never passes `value` or `scaleMax` | probe |
| `monotonic` | `selector`, `direction` | never reverses direction | probe |
| `finalHoldBreathes` | `withinSelector`, `fromSec`, `minPx`, `maxPx` | subtle motion during hold, no freeze | probe |
| `minTextPx` | `roles`, `px` | visible text renders >= `px` | probe |
| `maxTextPct` | `roles`, `pct`, `measure` | glyph/font height <= `pct`% of canvas | probe |
| `noHalo` | `roles`, `forbid`, `allowDarkShadow` | no white halo, stroke, or light glow on glyphs | probe |

## Rules every form shares

- Data truth: geometry, numbers, dates, and names come from `inputs[]` with a source.
- Full frame at 0 s for full-frame and paper placements. Overlays over footage are readable by 0.8 s.
- The taste list in `../../SKILL.md` and banned list in `../craft-canon.md` §11 apply to every recipe.
