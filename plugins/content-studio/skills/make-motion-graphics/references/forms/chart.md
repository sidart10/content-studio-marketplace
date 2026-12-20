# Chart

Numbers drawn as a shape that builds in reading order and lands the exact values: bars, a line, or a timeline.

- **Status:** `recipe-only` as a standalone graphic. Inside a whole editorial Short the forms `bars` and `rows` are
  built and approved (`tools/editing/editorial/build_composition.py`); a 9:16 chart inside an editorial Short
  stays there.
- **Renderer:** HyperFrames.
- **Default style:** `editorial-v1-9x16` (Shorts). Long-form has no approved chart look; VD-003 diagrams were rejected,
  so the first long-form chart needs styleframes and the creator's pick.
- **Placement:** full-frame, or a sub-composition mounted by `compose-editorial-short`.

## Viewer jobs

- **Compare:** side by side, one message per chart ("one chart, one message").
- **Prove:** the numbers come from a named source shown on screen.
- **Change over time** (`line`, `timeline`): what was true, what is true now.
- **Connect** (`connector-map`): who connects to whom, and how firmly the link is known. Relations, not flows.
- **Flow** (`system-diagram`): what one part sends, asks or hands to another, shown by something travelling the link.

## Variants

| Variant | Use for |
|---|---|
| `bar` (default) | two to five values side by side (benchmarks, prices) |
| `line` | a trend over time, one or two series |
| `timeline` | dated events in order (a history, a launch sequence) |
| `connector-map` | products or people as badges on a ground, a pulse on the one being talked about, lines drawing out to what it connects to (Johnny Harris effect A made the creator's own); lineage and relations only, one beat, 15 s or less |
| `system-diagram` | a mechanism or flow told as one living diagram: items move along links, boxes fill and empty, pulses run on the line that names them (below) |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - component `chart-story`: one chart builds from data in reading order and lands the exact values (bars, line with
    area, donut, progress); the default start.
  - block `data-chart`: bar plus line with staggered reveal and NYT-style type (proven in the HyperFrames charts demo).
  - block `mk-line-graph`: one or two series draw on with value labels riding the draw front (`line`).
  - component `animated-bar-chart`: a compact data card with bar growth and callouts.
  - block `bar-chart-race`: ranked bars overtaking over time (only for a real time series).
  - component `beat-timeline`: titled rows pinned to labels on a master timeline (`timeline` skeleton).
  - component `decline-chart`: a line drawing down as its value counts down (a falling metric).
- Avoid: block `heatmap` (a shader orb, not a chart), block `oscilloscope-trace` (CRT look).
- Read: `~/.claude/skills/motion-graphics/categories/charts/module.md`, `~/.claude/skills/hyperframes-creative/references/data-in-motion.md`,
  and the rule `stat-bars-and-fills.md`.

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Values, labels, units | the facts register or claim ledger; the page captured with `tools/assets/broll/capture_page.py` | Every value has a source; third-party pages (leaderboards) are rebuilt with a source line, the screenshot marked `reference-only` |
| Series colours | each side of a comparison in its own brand colour (editorial grammar) | the accent is the subject company's colour, one per video |
| Landing times | the spoken words (`tools.editing.editorial.narration_timing` for Shorts) | each bar or point lands on its word |

## Beats

Editorial `bar_grow`: `power3.out`, 0.55 s, a second series 0.08 s behind. Enter with `expo.out` 0.3 to 0.42 s, rise
30 to 80 px. Value labels sit outside a filled bar (blend modes made labels vanish) and inside the frame near max.
`line`: the line draws left to right with `stroke-dashoffset`, the value label riding the draw front. `timeline`: one
event per spoken mention; the camera pans along the line rather than squeezing every date into one frame.

## Camera

Full-frame: a slow push after the last value lands (1.00 to 1.04). `timeline`: one lateral pan, no stops between
stations (component `pan-stations` shows the move).

## Sound

One soft hit when the deciding value lands, 9 to 14 dB under the voice. None per bar.

## Default assertions (until `assets/forms/chart/` exists)

- L2: every value label inside the frame and the content box; no text within 24 px of other text; label size at least
  64 px on 9:16 (pack minimum); full frame at 0 s (axis or first bar on screen).
- L3: each value `landsOnCue` on its word within 0.1 s; values `noOvershoot` and are `monotonic` while growing;
  `before` keeps reading order; `keepsMoving` with `maxStaticSec` 2.5; the final hold breathes.

## Knobs the creator may tweak

Which values appear, order, series colours within the brand rule, axis on or off (hidden by default; shown muted only
when magnitude is the message), hold length.

## Connector map (`connector-map`)

- **Not for flows or long explanations (2026-11-14).** A connector-map rope only draws out; nothing ever travels it,
  so it cannot show a tool call, a request or a hand-off. A line between parts that the script says *sends*, *calls*,
  *returns* or *hands* something is a `system-diagram` link, where the thing visibly travels it on its word. A
  connector map carrying most of a Short (Short 1 of the agents series: one evidence board for 106 s, a red string
  that never carried anything, tape labels doing the explaining, STAND-IN cards) is rejected; any graphic over 15 s or
  several beats goes through the Story gate in `../../SKILL.md` first. The motion critic vetoes `static_connection`,
  `label_explains`, `repeat_frame` and `placeholder_visible`, and `python3 -m tools.motion.mmg check` fails placeholder copy.

- **Line grammar.** A solid line is a documented link (in the AI-history video: documented *implementation* lineage,
  per its AGENTS.md), drawn as the beaded rope with an accent edge glow. A dashed line is convergence only (the same
  idea, no documented link): a plain dashed rope, no beads, no glow. Every line is an `inputs[]` entry with its
  source; a quote on a line is the speaker's attributed words. A legend sits on screen from 0 s.
- **Motion comes from a motion recipe**, not hand-copied numbers: cite the study's `recipe.json` as an input with
  role `motion recipe` (`tools/motion/runtime/recipe.py`; `python3 -m tools.motion.mmg validate --repin` pins its sha256 and warns when the study is
  remeasured or no rebuild has proved it yet). Effect A's: pulse rise about 0.04-0.58 s, both lines start on the
  pulse peak and draw on sine.out to about 3.0/3.15 s, the camera pushes 2.46% a second the whole time, beads every
  23 px.
- **Builder.** `tools/motion/runtime/forms/chart_connector_map.py` (promoted 2026-10-26 from the hand-built
  `VID-YYYY-MM-example/assets/motion/chart-connector-openclaw-cold-open/builder.py`): badges, edges with a
  solid/dashed flag, pulses and labels that pick the side away from every badge, all in `form_params`.
- **Taste from the first one (2026-10-21).** One hero badge (the subject, larger); logos about 64% of the badge so
  products read at phone size; labels at the pack minimum; the camera never stops.
- **A whole world is a backdrop, not the content (2026-10-22, rejected).** The Agent Atlas world (about 40 products
  on invented continents, labels about 22 px, silent) read as noise. The creator: "the map looks horrendous... I don't
  see, understand anything here." One subject per frame, at most about 6 labelled badges on screen at once, every
  label at or above the pack minimum, and nothing on screen the viewer hasn't been told about yet. An invented
  geography (companies as continents) needs saying out loud; never show it without the line that explains it.

## System diagram (`system-diagram`)

A whole explanation told as one living diagram: how a system works, what talks to what, what fills up, what breaks.
This is the grammar for every flow between parts, whatever the look (a paper or collage board too): **each link
carries something.** When the voice says one part sends, calls or returns, an item visibly travels that link, a box
fills or a pulse runs along it, on that word; a line that never carries anything is decoration and the critic vetoes
it (`static_connection`). A multi-beat diagram passes the Story gate in `../../SKILL.md` before its styleframes.
Technique from a Dwarkesh Patel reel (analysis only, `<banks>/research/creator-studies/2026-11-references/DdZ5L2sAu85/recipe.md`);
the layout, colours and icons are ours. The creator on the practice board, 2026-11-13: "awesome i like this".

- **One world, one camera.** Every shot of a video is a camera position over the same diagram, so a later shot picks
  up where the last one left off. For several shots in one video, keep one `world` and give each card its own
  `events` window and `camera` keys.
- **A shape means one thing for the whole video.** Ring with an icon = an actor (model, user, data, web, doc, tool);
  box = a container (a window, a sandbox, a server); dots or dash rows = the stuff inside it; small square = one
  message, agent or job; line = a connection. Write the legend in the card's `viewer_job` or notes before the scene.
- **Colour is state.** Everything is the look's ink; the accent (the creator's blue) means active, attended or compromised,
  and only that. Hollow means emptied or forgotten.
- **Almost no words.** The voice and captions explain. At most one or two labels (`label` on a node, box or item),
  each listed in `copy[]`. No numbers on screen without a source in `inputs[]`.
- **Slow, constant motion.** Things arrive on expo.out, states change on a smooth ease, the camera eases from key to
  key and breathes between them. Leave the caption band clear (content above y 1580 on 9:16).
- **Scene format and builder.** `tools/motion/runtime/forms/chart_system_diagram.py` (its docstring is the reference):
  `form_params.world` (nodes, boxes, fields, items, links), `events` (appear, vanish, draw, undraw, on, off, hollow,
  solid, fill, move, pulse) and `camera` keys. A long scene is easier to generate than to type: see
  `<banks>/research/motion-system/samples/2026-11-13-system-diagram/make_card.py`.
- **Looks** (styleframe row ids): `sf-night` (black field, loose dots), `sf-paper` (editorial paper, dash rows),
  `sf-slate` (the same diagram on a slate table, seen at an angle). The creator has not picked a default yet, so a new card
  still shows the three rows.
- **Limits today.** Drawn on a canvas, so the layout probe sees no text or shapes: check stills by eye. No curved
  links, no logos inside nodes (a real company logo goes in as an image only when the kit holds it), no per-shot
  captions. It makes graphic shots; a whole Short in this style is still cut by `compose-editorial-short`, which
  places each rendered shot as a full-frame card.

## In progress

- `VID-YYYY-MM-example / chart-connector-openclaw-cold-open` (connector-map, look B "Paper atlas", the creator's pick
  over a night map and app tiles). Proof verified; the creator: "The proof looks good. Keep it as is until I record the cold
  open." Not approved yet: re-cue to word times, then his watch in the cut.

## Approved examples

- `VID-YYYY-MM-example / editorial-short`: `bars` and `rows` (2026-10-13, "no i love this video this is very
  good"; worked example `assets/motion/short/scenes.json` v4).
- `VID-YYYY-MM-example / editorial-short`: `rows` with kickers and per-row `at` (v4, "This is good.").

## Rejects (the creator's words)

- 2026-07-20, Core Video Kit review: "the diagram are horrendours" (VD-003). A long-form chart is not a VD-003 diagram.
- 2026-09-28, AI-history board: the card layout of separate blocks and empty lanes was rejected.
- 2026-10-13, Haiku v3 collisions: "can we create some checks for those things?" (now `check_layout.py`).
- 2026-10-18, chat and Cowork Reel, thin icons: "They're just terrible."
- Editorial lessons: bar numbers near max ran off the frame; labels on a filled bar disappeared; if every Short uses the
  same bars and rows, the third looks templated.

## Current tools

- `tools/editing/editorial/build_composition.py` (`bars`, `rows`; refuses values past a chart's max and more
  than three rows).
- `tools/editing/editorial/check_layout.py` (overlap and crowding every 0.2 s).
