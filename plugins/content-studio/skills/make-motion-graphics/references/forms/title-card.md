# Title card

Words that mark a moment: a chapter, a day, the film's title, the end, or a person's own line set as the title.

- **Status:** `chapter`, `day`, `opener` and `end` are `ready` (`tools/assets/brand/editorial_titles.py`
  kinds `day`, `title`, `end`; `tools/editing/vlog/graphics.py` kind `chapter_card`). `quote` is ready for styleframes *(optional Wave 2, if installed)*
  (`tools/motion/runtime/forms/quote_title.py`, concepts `print`, `road`, `counter`). `kinetic` is `recipe-only`. `episode`
  (long-form talking video) is the July Core Video Kit `title` (VD-002), rendered by `produce-video-assets`.
- **Renderer:** HyperFrames; `hyperframes` only for `episode`.
- **Default style:** `vlog-family-v1-16x9` with the "Editorial serif" look: a big Newsreader line, small spaced Inter
  caps, lower-left over footage.
- **Placement:** an overlay over footage (`mov-4444-alpha`), or full-frame on black or paper (`end`, `quote`). A
  `quote` card is always full-frame: `python3 -m tools.motion.mmg new` writes it full-frame at 5 s with the three rows `sf-print`,
  `sf-road` and `sf-counter` (`quote_concept` print, road, counter; the counter row's `numeral_value` from the
  request's number), and `python3 -m tools.motion.mmg validate` fails any `quote_concept` card placed as an overlay.
- **Params:** `tools/motion/assets/forms/title-card/params.schema.json`. **Assertions:** `tools/motion/assets/forms/title-card/assertions.json`.

## Viewer jobs

- **Mark:** a new day, place or chapter; where we are in the story.
- **Name:** the film (opener) and its close (end).
- **Voice:** a person's own words as the title (`quote`), attributed and timed to their voice, so a line like a speaker's
  "3,000 miles later!" reads as his, not as a measured fact. A title led by a number routes to `quote` unless the creator has
  recorded that the number is a measured total (`decisions[]`, `python3 -m tools.motion.mmg new` or `log --decided`); with nothing
  recorded the router asks "Show 3,000 as whose words, or a measured total?".

## Variants

| Variant | Look | Tool today |
|---|---|---|
| `chapter` | optional eyebrow, a Newsreader line, lower-left, at most 9 % of frame height | `tools.editing.vlog.graphics` `chapter_card` *(optional Wave 2, if installed)* |
| `day` | "DAY 2" eyebrow, "The Coast", a date line; a short rule draws in; `pos: top` over full-frame graphics such as photo bursts | `tools/assets/brand/editorial_titles.py` `day` |
| `opener` | the film's title, eyebrow optional | `tools/assets/brand/editorial_titles.py` `title` |
| `end` | centred on black, optional small line under it | `tools/assets/brand/editorial_titles.py` `end` |
| `quote` | the spoken line in quotation marks, "— my dad" under it; concepts `print` (the moment as a print on paper, the quote word by word in Source Serif italic), `road` (a still or clip full frame, the quote lower-left in Newsreader over a soft bottom shade), `counter` (an ink odometer rolls to the number, then the rest of the quote) | `tools.motion.runtime.forms.quote_title` |
| `kinetic` | a numeral or word as the title, with one supporting move (for example "miles" tracking out along a hairline route) | none yet |
| `episode` | the long-form episode title, July kit | `tools/assets/brand/editorial_titles.py` (or legacy kit if present) |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - component `titlecard-calm`: a restrained kicker and headline that fade upward and drift almost imperceptibly; the
    nearest match to the Editorial serif motion.
  - component `titlecard-lockup`: kicker, a centred line and a hairline rule drawing; reference for `end`.
  - component `tracking-in`: a letter-spacing reveal (the "miles" tracking out in `kinetic`).
  - component `separator`: the hairline rule with a seek-safe progress reveal.
  - components `per-word-rise`, `soft-blur-in`, `focus-blur-resolve`: word or line reveals for `quote`.
  - component `svg-stroke-trace`: a hairline route under a numeral.
  - component `number-wheel`, block `split-flap-board`: the odometer or split-flap title concepts.
  - component `testimonial-card`: a quote revealed at reading pace; pacing reference for `quote` (its avatar and
    handle chrome are not used).
- Avoid: component `headline-slam` and component `char-slam-explode` (three-frame landing shake), block `yt-prism-title`
  (red and blue fringe is an RGB split), blocks `glass-shard-title`, `wireframe-portal-title`, `canopy-part-title`
  (spectacle), blocks `hw-title`, `hw-write-title` (a hand-lettered chapter card was rejected), component
  `kinetic-center-build` (kinetic type lost the Shorts bake-off).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Title, eyebrow, date line | `script.md` (a vlog's story and spine) or the creator's words | Exact strings in the spec's `copy[]`; the build may not change a character |
| Dates | EXIF and scene cards | "SATURDAY, 25 MAY" style; check the day against the footage |
| Quote | the transcript line, verbatim, with its clip and time (`analysis/who-said-what.json`) | Shown as the speaker's words; never as the trip's measured total |
| Attribution | the public name ("my dad", "my mom") | No first names of family in public text unless the creator says so |
| Still or clip for `quote` `print` or `road` | the footage bank, with the shoot's `agent_vision` consent for any frame read | Family frames never go to a cloud model |

## Beats

`tools/assets/brand/editorial_titles.py` (the creator's pick, 2026-10-13): rise 24 px and fade in, `power3.out` 0.6 s; the rule draws over
0.5 s; hold; fade out 0.4 s. `tools.editing.vlog.graphics` `chapter_card`: rise 14 px, `power2.out` 0.7 s, 0.12 s apart; fade out *(optional Wave 2, if installed)*
0.5 s `sine.in`.

| Variant | Typical length |
|---|---|
| `chapter`, `day`, `opener` | 3.0 to 3.5 s |
| `end` | as long as the music needs (the example vlog closing card ran 6 s with the music fading) |
| `quote` | the line plus its reading time (about 17 characters a second, at least 1 s), about 5 s |

`quote`: the first word lands with the speaker's voice (within 0.1 s), words follow his rhythm, the attribution comes
0.3 s or more after the line completes, and the hold breathes (a slow push 1.00 to 1.035, or the counter's roll
settling). `python3 -m tools.motion.mmg build` passes `form_params.quote_cue_s` (his first word) and `quote_word_times` (every word,
seconds from the graphic's start, from the caller's word timings) to `quote_title.page(cue_s=, word_times=)`.
`counter`: the digits roll with `power3.out` over about 2 s and never pass the number.

## Camera

None on an overlay: the title rides the shot. Full-frame `end` and `quote` keep a slow drift or push (1.00 to 1.02 to
1.05, `sine.inOut`) so the hold never freezes.

## Sound

None; the music or the sync sound carries it. A J-cut into the next scene is the editor's call. No bookend bump (the
July sonic "bump at the end was too harsh").

## Default assertions

`tools/motion/assets/forms/title-card/assertions.json`, in short:
- L2: chapter at most 9 % and any title at most 12 % of frame height; eyebrow and lines at least 22 px; full frame at
  0 s on full-frame pieces; no light halo, stroke or glow, and no shadow at all on paper or black.
- L3: the title is readable by 0.8 s; it stays inside the 16:9 safe box (54 px margin); a quote's first word lands on its cue
  within 0.1 s and the attribution comes after the line; a counter only climbs and never passes its number; full-frame
  holds breathe.

## Knobs the creator may tweak

Wording, eyebrow on or off, size within the pack limits, position (`lower-left`, `top-left`, `centre`), hold length,
rule on or off, the quote's concept (`print`, `road`, `counter`), quotation-mark style. `tools.motion.runtime.forms.quote_title` lays out its
own concepts and reads only the words, the attribution, the image, the concept and the word times: on a `quote` card
`position`, `eyebrow`, `sub`, `over`, `rule`, `hold_s`, `unit`, `quote_marks: false` and any `style.overrides` make
`python3 -m tools.motion.mmg frames` and `build` exit 3 until the recipe reads them.

## Approved examples

- example vlog vlog: type look "1 · Editorial serif" picked 2026-10-13 (`<projects>/VID-YYYY-MM-example-vlog/edit/type-looks/look-A.jpg`
  and `look-A-title-full.jpg`); the cut with these titles approved 2026-10-14 (v26c): "This is great… I honestly would
  want the titles throughout, but this is also fine." That project's `memory.md` records the "throughout" wish as
  captions, covered by an uploaded SRT, not as more title cards.
- July Core Video Kit `title` and `chapter` (VD-002, VD-001), approved 2026-07-20/21 (long-form only). Newsreader
  approved as the display serif on 2026-07-18.
- `quote`: the creator's decision for "3,000 miles later!" (2026-10-18): "quote a speaker's line". The three concepts are on the
  next board (`edit/v10-sample/opening/make_title_board.py` in the parents' trip); none is picked yet. The attribution
  is unconfirmed: diarization puts "3000 miles later!" in speaker_1, possibly the creator's own voice, and only
  "Kamaal! Kamaal!" in a speaker's (`edit/v10-sample/make_edit.py`), so the card names no one until the creator confirms who said it.
- No title card is logged in the graphics bank yet.

## Rejects (the creator's words)

- 2026-10-17, N002 on v09: "The fonts are so big and so ugly, like the title logo."
- 2026-10-13, the four A/B edit treatments, including a hand-lettered chapter card: "Literally every single one of them
  was not good. All of them were terrible."
- 2026-10-13, example vlog v05: "the font is very mediocre".
- July 2026: bookends v0.2 "2/10"; motion proof 01 rejected as SaaS-like.
- 2026-10-12: kinetic type lost the Shorts bake-off ("I like the first one the best").
- 2026-10-12: the drawn end page on long-form; the creator asked to drop it and stay on his face "like we did in the original".
- 2026-10-18, N007: "remove that white shading around the fonts and everything."

## Current tools

- `python3 -m tools.assets.brand.editorial_titles <spec.json> <work-dir>`: kinds `day`, `name`, `title`, `end`;
  1920x1080 ProRes 4444; still on HyperFrames 0.8.124 and GSAP from the memory-video folder until the Phase 2 migration.
- `tools/editing/vlog/graphics.py` `chapter_card`. *(optional Wave 2, if installed)*
- `tools/motion/runtime/forms/quote_title.py` `page(concept, quote, attribution, image, seconds)`.
- `tools/assets/brand/editorial_titles.py` (or legacy kit if present) (July kit `title`, `chapter`) and the Resolve OGraf
  title `creator-chapter-card` (placed by hand; scripted placement crashes Resolve 21.1.1).

## Known gaps before the first delivery

Integration run of `tools.motion.runtime.forms.quote_title` concept `counter` on the vlog pack, 2026-10-18 (not yet shown to the creator):
- The 150 px numeral measures 12.3 to 12.6 % of frame height (the comma's tail included; checked against the pixels
  of a still), over the pack's 12 % title limit, so `title-not-huge` blocks at L2.
- The quote row is not centred: the hidden "miles later!" still takes its width, so the visible numeral sits left of
  centre until the words fade in (HyperFrames layout `container_overflow` on `.row`).
- Both are recipe choices for the styleframes, not checks to loosen.
- Open in `tools.motion.runtime.forms.quote_title`: the counter's frame 0 is a lone opening quote mark on paper (`frame0-empty`), noted in its
  docstring. Since 2026-10-18 the numeral has a fixed width, so it no longer slides as the digits roll.

## Facts for quoted spoken estimates

When a script quotes an anecdotal estimate on camera alongside an unverified measurement, record `decisions: [{about: "<quoted value>", decided: "quote", ...}]` on the card so the title attributes it as the speaker's words rather than a measured fact. Keep any separate measured line sourced to verified data only.
