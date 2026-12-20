---
type: reference
description: The style registry for carousels and quote cards made from a copy spec (slides.json, card.json). One JSON file per look; the renderer picks one at render time, so the words never depend on the look. Adding a style is adding a file here.
updated: 2026-10-18
---

# Post styles

A carousel or quote card is two things kept apart (creator note, plan 2026-10-18):

- **The words:** `slides.json` or `card.json`, written by `write-social-posts` (or `social-derivatives`) from the format
  guides `../post-formats/carousel.md` and `../post-formats/quote-card.md`. No colours, fonts or positions in them.
- **The look:** one file in this folder, chosen when rendering:
  `python3 -m tools.writing.posts.render_slides <slides.json|card.json> --out <dir> [--style <name>] [--pdf <name>]`.
  Without `--style`, the spec's own `"style"` key, then the file here with `"default": true`, is used.

| Style | File | Status |
|---|---|---|
| sketchnote | `sketchnote.json` | default: the channel sketchnote kit (`<brand>/styles/sketchnote-v0`) |

## Adding a style (no code)

Copy `sketchnote.json` to `<name>.json`, change the values, set `"default": true` on at most one file, and render a
spec with `--style <name>`. `python3 -m tools.writing.posts.render_slides --check-styles` fails on a missing font or object folder, two defaults,
or a missing key. Keys:

| Key | What it sets |
|---|---|
| `paper`, `dots` (or null), `ink`, `muted`, `accent`, `highlight`, `blocked` | colours (`tools/packaging/social/social_kit.py`) |
| `font_path`, `uppercase` | the one lettering font (licensed for this use) and case |
| `object_dirs` | named folders of drawn objects a slide may use (`"object": "mochi/check.png"`) |
| `byline` | the small name in each slide's footer |
| `sizes` | pixel sizes for cover, title, line, example, close and card text (the renderer shrinks to fit, never below 60%) |
| `example_box` | fill and tilt of the worked-example box |
| `css` | extra CSS for this look only (classes: `.cover-claim`, `.ptitle`, `.plines`, `.example`, `.close-line`, `.card-text`) |

Episode carousels cut from a video keep their own `publish/social/build/style.json` (the episode's look); this
registry is for stand-alone posts and any copy spec rendered without an episode look.

## Chart explainers: one-pagers and data carousels (2026-11-28)

The creator's serious post look (<brand>/DESIGN.md, "Posts and one-pagers") has its own renderer, because these posts are
built from charts, not text slides: `python3 -m tools.writing.posts.render_explainer <explainer.json> --out <dir>
[--as onepager|carousel|both] [--palette gold|mono] [--pdf <name>]`. One spec renders both forms. The one-pager stacks the
modules on one 1080x1350 image; the carousel gives each module its own slide, with a cover and a takeaway/sources close.
Modules: `bars`, `line`, `pairs` (before → after), `stat`, `steps` (system diagram), and drawn visuals: `orbit` (the model with its tools around it), `grid` (17 squares become 1), `minis` (a row of small charts), `ceiling`, plus `row` to set two side by side. Palettes live in `explainer/`:
`gold.json` (B, default) and `mono.json` (A); `light.json` is an off-white trial for the quadrant trend, not picked yet. A
`quadrant` module (2x2 scatter on two real measures: an emoji per item with a small label under it, lines crossing at a
stated median, soft wash, no overlaps) with `"layout": "chart"` and `"page": [2048, 1700]` makes the single-image quadrant
post (trial 2026-11-29/30: `examples/quadrant-ai-jobs/`). The creator's notes: dots with bold labels "super super ugly"; 45 crowded
icons with labels beside them "so cramped... the quadrants seem off in sizes". Round 3 rules: place by rank so the lines
cross at the exact centre, `"labels": "under"` (every label centred under its own icon, never moved), ~25-30 items with
170 px between icons (drop a job rather than move a label), no tick numbers or notes inside the plot. Spec format: the
docstring of `tools/writing/posts/render_explainer.py`.
Worked examples: `.../2026-11-carousels/one-pagers/examples/harness-vs-model.json` (charts only) and `harness-vs-model-visual.json` (with drawn visuals; the creator wants these, 2026-11-29).

**The look (creator note, 2026-11-29):** the charts-only one-pager (`harness-vs-model.json`, 1080x1350) is the reference: headline, one hero bar chart, one before→after row, one takeaway. He judged it "way cleaner and easier to understand" than versions with drawn visuals (ring diagram, squares, small-chart rows, ceiling), even on a taller page. Default to charts only; the drawn-visual modules stay in the renderer but are not used unless he asks.

**One-off data charts: fix the spacing, keep the chart form (creator note, 2026-12-18):** a 1080x1350 chart of four thin bars, each wrapped in a header, a note line, a takeaway paragraph and a long source block, read as "very ugly ... so awkward as a graphic size", and he could not tell how to read it. Redrawing it as four rings was "even worse, the last one was better ... just fix the spacing and think like a designer". So keep the plain chart (bars for shares) and design it: headline of two lines with no orphan words; rows of equal height that fill the page; thick bars (about 80px) as the biggest thing in each row; one alignment grid (names left, totals right, both on one baseline); one caption line under each bar; a shared reference mark where it helps (a line at half); one two-line footer. No per-row notes or takeaway paragraph; those go in the post text. Never swap to a novelty chart form to fill a tall canvas.

## Story carousels: magazine / archive photo story (2026-11-29)

The strongest carousel format in the 2026-11 research. `python3 -m tools.writing.posts.render_story <story.json> --out <dir> [--palette gold|mono] [--pdf <name>]`: cover (full-bleed photo + headline), photo slides (black-and-white archive photo + <=35 words), real emails with the key line underlined in gold, big quotes on black, a close with every credit. Every photo needs its credit. First example: `<project>/publish/social/carousel-story/story.json`.

The creator's notes on the first draft (2026-11-29): every photo shows a person's clear face or the real thing the slide names; no abstract stand-ins (a satellite map of Menlo Park for "a private dinner" meant nothing to him). Faces come from a Google Images search first (name + year, Lens for the credit), never cropped out of a panel or group shot. Email cards sit centred on the slide, and the key line takes a plain gold underline.

**Quadrant charts (creator note, 2026-11-30: the dots-and-bold-labels version was "super super ugly").** Every item is an icon (emoji, logo or face) with a small label under it, never a bare dot with a bold label; small title, faint grid, soft tint toward the bad side, lots of air. Put the render next to the reference (`creator-studies/2026-11-carousels/one-pagers/refs/x-quadrant-compilation-2026-11-29.jpg`) before showing the creator.
Round 2 (creator note, 2026-11-30: "so crampped i cant tell what dot represents what ... the quadrants seem off in sizes"): the axes cross at the centre and the four quadrants are equal (rank positions or a scale centred on the cross); the label always sits directly under its own icon; about 30 items spread across all four quadrants, dropped rather than squeezed; no tick numbers or notes inside the plot.
Round 3 (creator note, 2026-11-30: "this isnt in my style? where it our design style?"): a borrowed format still wears the house look, black + muted gold, never the reference's look alone. Quadrant icons go black-and-white with the accent side tinted gold (`"icons": "split"`), like the carousels' black-and-white photos.
Quadrant posts are made through the `make-quadrant-chart` skill (topic, research, `tools.writing.posts.quadrant_build`, checks); its `references/look-and-rules.md` now owns these rules and the creator's notes.
