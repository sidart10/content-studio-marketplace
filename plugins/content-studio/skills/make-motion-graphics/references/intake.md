# Intake: from the creator's words to a spec card

Intake turns one request into a filled `spec.json` without a round of questions. Constrain facts, assets, tokens and
timing; leave the motion vocabulary to the recipe and the craft canon. Vague words get the model's default motion,
so every mood word is translated into the pack's tokens below.

## Steps

1. **Copy the request verbatim** into `request`, with `caller` and the caller's placement, aspect, duration or cue,
   and style hint. The creator's words stay as he said them, typos included.
   **Where it will be posted decides the aspect.** If the request doesn't say, ask before any styleframe: "for the
   long video, or to post on its own?" A graphic the creator wants to post goes out 9:16 first (the creator, 2026-10-22: "I wanted
   one, to be honest, in vertical so I can post this video", after a 16:9-only atlas).
2. **Find the form** in `forms/index.md` (the router table owns the intent cues). If the request is a hand-off
   (a diagram or explainer mechanism, a whole editorial Short, captions), stop and return it to the caller with the
   owning skill named.
3. **Pick the style pack**, first match wins: the caller's hint; the project manifest (`visual_style`,
   `design_system`); the format default in the table below.
4. **Fill defaults** from the form table, then the pack table. The pack decides the look; the form decides the
   structure. Overrides go in `style.overrides`, and only for tokens the pack allows.
5. **List the data** (rule below). Every fact on screen is an `inputs[]` entry with its source.
6. **Search the bank**: `python3 -m tools.motion.mmg find --form <form> --style <pack>` and
   `python3 -m tools.motion.explainer.graphics_bank find "<the request>" --semantic`. Approved pieces, rejects and swipes go in `references`.
7. **Decide whether to ask** (rule below), then `python3 -m tools.motion.mmg new` and `python3 -m tools.motion.mmg validate`.

## Defaults per form

Durations are the whole graphic, holds included. `forms/<form>.md` wins where it says more.

| Form | Duration | Placement and export | Data it needs (each with a source) | Notes |
|---|---|---|---|---|
| route-map | 6 to 8 s (Phase 0: 6.5 s) | full-frame; `mov-4444-alpha` for Resolve | road geometry from `tools/motion/runtime/route.py` (OSRM) or a GPX; stops at public centres from `<banks>/geo/places.json` (`python3 -m tools.motion.mmg new --stops "starting city,Joshua Tree"`, each with its source); leg miles from OSRM legs; base map and terrain credit | one eased progress drives the line tip and the camera; zoom on its own curve; labels appear just behind the tip; board rows A atlas, B topo, C dusk, D dusk tilted 34° |
| place-stamp | 3 to 4 s | overlay; `mov-4444-alpha` | place name; date from the footage bank or EXIF; miles for the odometer variant | vlog stamps 2.5 to 4 % of frame height |
| kinetic-number | 2 to 4 s plus a breathing hold | overlay or sub-composition | the number, its unit and its source | tabular figures; lands on its beat with no overshoot; display size about a tenth of the frame width or more |
| title-card | 3 to 5 s (quote about 5 s) | overlay or full-frame; `quote` is always full-frame | exact copy; whose words if it is a quote; the speaker's word times for a quote (`quote_cue_s`, `quote_word_times`) | vlog chapter titles at most 9 % of frame height, titles at most 12 %; a quote card starts with rows print, road and counter |
| photo-moment | 0.5 to 1 s per photo | overlay; ProRes with sync SFX | the photos (private images: consent rules apply); if optional Wave 2 `search-footage` is installed, find them with `python3 -m tools.footage.footage_bank search "<moment>" --kind photo --shoot <id>` | wraps `tools/motion/explainer/snapshot_burst.py` until ported |
| chart | 4 to 6 s | sub-composition or full-frame | every value with its source and date | bars start from zero; values never overshoot; at most 3 rows or bars in an editorial Short |
| callout | 1.5 to 3 s | overlay on a real capture | the capture; highlight rectangles from `tools/editing/editorial/find_text_boxes.py`, never estimated | arrow, circle or highlight, one per moment |
| post-card | 3 to 5 s | sub-composition | a real capture of the post (`gather-broll`) | real captures only; never a recreated post presented as real |
| ui-recreation | 4 to 8 s | sub-composition or full-frame | the real page or product, captured with `gather-broll` | rebuilt from the real page (copy, colours, traced logo); cursor demos land on real controls |
| lower-third | 3 to 4 s hold | overlay; `mov-4444-alpha` | exact name and title | long-form starts from the approved VD-002 look |
| transition | 0.4 to 0.8 s | full-frame over a cut | none | one family per style; in a vlog, dissolves only where time passes, no whips or glitches |
| logo-reveal | 2 to 3 s | overlay or full-frame | the real logo from the logo kit | late in the plan; no invented marks |

A sub-composition is not rendered for delivery: the caller mounts `build/`; a `draft` mp4 is made for review only.

## Defaults per style pack

| Pack | Status | Canvas | Type | Palette | Motion and limits |
|---|---|---|---|---|---|
| `vlog-family-v1-16x9` | trial | 1920x1080, 30 fps | Newsreader for titles and map labels, Inter for small caps and figures, Source Serif 4 Italic for subtitles | paper `#ECE5D8`, ink `#2B2620`; the accent `#C8643C` is never a route line; muted map palette | in 0.7 s, out 0.5 s, rise 14 px; title at most 12 %, chapter at most 9 %, stamps 2.5 to 4 % of frame height |
| `editorial-v1-9x16` | approved for Shorts | 1080x1920, 30 fps; content box x 96 to 984, y 220 to 1580 | Inter 500 to 800, tight tracking | ink `#191714`, paper `#FAFAF8`; the accent is the creator's brand blue `#5B8CFF` (since 2026-10-20); a subject company's colour stays on its own logos and UI | enter expo.out 0.45 s with blur; elements expo.out 0.3 to 0.42 s; the camera is always moving; centred |
| `sketchnote-v1-9x16`, `sketchnote-v0` | approved for Shorts; trial | hand-off | | | pages and pops go to `design-explainer-motion` |
| Long-form 16:9, not sketchnote | no pack yet | 1920x1080, 30 fps | the channel `DESIGN.md` (Newsreader, Inter) | channel tokens | treat as a new look: three directions on the board, and say so |

Format defaults: a vlog uses `vlog-family-v1-16x9`; an editorial Short uses `editorial-v1-9x16`; a sketchnote Short
hands off; long-form non-sketchnote is a new look.

## Mood words to tokens

Translate every adjective into pack tokens before building, and record the words in `mood_words`.

| The creator says | Means, inside the pack |
|---|---|
| classy, posh, muted, quiet | desaturated base, ink, slate or olive lines, serif labels, small type, slow camera |
| cinematic | low-key relief or footage, ivory line work, a longer camera move, a slight vignette |
| clean | paper ground, one family (Inter), generous negative space, no texture |
| punchy, snappy | shorter durations, expo.out entrances of about 0.12 to 0.45 s, a scale-contrast payoff |
| pop | not a token: ask which moment it is for (below) |

## At most one question

Ask one question, in one message, only when one of these is true:
- the form cannot be told from the request and the caller's context;
- a fact needed on screen has no source and cannot be fetched for free;
- two readings would change the viewer job (what the viewer should take away).

Never ask about anything with a default: duration, easing, fonts, palette, position.

Examples:
- "make it pop": ask "Which moment is this for, and what should the viewer take from it?"
- "use the clean-object look": no question. Refuse it (`rejected.md`, 2026-10-12, "one of the cheapest motion
  graphics I've ever seen") and offer the approved packs.
- "a kinetic title for 3,000 miles": decided: a speaker's quote. The creator chose "quote a speaker's line" on 2026-10-18, so the card is
  title-card `quote` (full frame, rows print, road and counter) with no question:
  `python3 -m tools.motion.mmg new VID-YYYY-MM-example-vlog title-card-3000-miles --form title-card --variant quote --request "a
  kinetic title for 3,000 miles" --decided "quote a speaker's line"`. The decision is recorded on the card (`decisions[]`) and
  the router reads it on every card of the project. With no decision recorded, the router still prefers `quote` for a
  number-led title and asks the one question "Show 3,000 as whose words, or a measured total?" (record the answer with
  `python3 -m tools.motion.mmg log <spec> --decided "<his words>"`), because the facts disagree (below). The attribution is not settled:
  diarization puts "3000 miles later!" in speaker_1, possibly the creator's own voice, while "Kamaal! Kamaal!" is a speaker's
  (`edit/v10-sample/make_edit.py`), so `said_by` stays unconfirmed and the card names no one until the creator confirms who
  said it. `python3 -m tools.motion.mmg validate` fails "3,000" as `number_unsourced` until it is an input with a source, or the quote with
  `said_by`.

## The data-truth rule

- Geometry (roads, borders, positions), numbers (miles, prices, counts, percentages, scores), dates and on-screen
  names are inputs. Each has `source` and `verified` in `inputs[]`; `python3 -m tools.motion.mmg validate` fails a number without a source
  and a route stop without a `source` for its coordinates. `python3 -m tools.motion.mmg frames` fetches the OSRM road before L0, so the
  miles line is checked against the real route, and the builder fails a miles line that disagrees with `route["miles"]`.
- A model never draws the road, picks a number or guesses a date. A first map with the right style and the wrong
  road is the known failure.
- Sources, in order: the creator's own data (a GPX or trip log, kept local and git-ignored); `tools/motion/runtime/route.py` (the OSRM
  planned route, "Route © OpenStreetMap contributors (OSRM)", which the creator chose on 2026-10-18); Natural Earth for
  borders; the locked script's claim ledger or the project's facts files (for example
  `edit/v05/facts-mileage.json`); footage bank dates and EXIF; captures from `gather-broll`.
- An unverified number is shown only as someone's attributed words. an attributed spoken estimate works as his quote;
  as a fact it conflicts with the estimated, unverified 1,950 miles.
- Privacy: trips that start or end at home use city centres, never street addresses; raw GPX never leaves the Mac.
  Stops come from `<banks>/geo/places.json` (public centres, each with its USGS GNIS or Wikipedia source);
  a place that is not there is added with its source first.
- Family footage: an image or clip from a shoot (`inputs[].shoot`, a path under a registered shoot root, or anything
  under a project's `edit/`) needs the shoot's recorded `agent_vision` consent before `python3 -m tools.motion.mmg frames`, `critic-prep` or
  `sheet` will show it.
- Rights: every OSM-derived route carries the ODbL credit; the terrain credit stays on screen; logos come from the
  logo kit.
