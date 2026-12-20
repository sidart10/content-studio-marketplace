# Editorial 9:16 v1: grammar

The second approved Shorts look, beside sketchnote 9:16 v1. Real material carries the picture; motion connects it. Approved by the creator on 2026-10-13 after the Meta Muse Wonder test Short ("no i love this video this is very good"; "we can make this sort of permanent, yes"). Brand entry and values: `<brand>/styles/editorial-v1-9x16/`. Builder: `studio-plugin/skills/compose-editorial-short/`.

## When to use it

| What the Short does | Default style |
|---|---|
| Reports a launch or news, demos a product, compares X vs Y, takes an industry view | editorial |
| Explains how something works (a mechanism, a deep explainer) | sketchnote |
| Personal story or pure opinion | either (mostly face); pick per video |

The packet's `format` field (launch, demo, opinion, story, cutdown) is not the same thing: launch and demo almost always mean editorial; opinion and story depend on the topic.

A single page from the other style inside a video is an exception, recorded as a `style_exception_note` on that beat of the visual plan.

## Scenes are jobs, not widgets

Every editorial beat does one of six jobs. The form changes with the story; the job does not.

| Job | What it does | Forms built (scenes.json `form`) | Forms to build when a video needs them |
|---|---|---|---|
| source | Shows where a claim comes from: the real page, post or doc, zoomed to the line, with measured highlights | `page-zoom` | tweet or post card, changelog, repo, pricing table |
| show | Shows the thing itself | `footage` (official film, screen recording, generated B-roll, stills with a slow push) | |
| compare | Puts numbers side by side | `bars`, `rows` | big-number count-up, price columns |
| change | What was true, what is true now | `headline` with a `change` tag (strike, then the new state) | old vs new screenshot, version diff |
| structure | Shows how the pieces fit | `cards-split` (twin top, cards below) | timeline, players map, steps |
| presenter | The creator on screen | `presenter` (full twin with chips and a closing tag), `cards-split` | camera A-roll |

Picture forms (built 2026-10-22 for the ai-security-race Short, `tools/editing/editorial/ed_forms.py`; the creator: "It should be able to do a lot more"): `tiles` (a grid of sites, the hits flipping red, a logo pin), `counter` (a number rolling from one value to another with a step chip), `icons` (browser windows lighting with a logo, rows of people), `logo-wall` (real logos snapping into tiles, a count-up, a kicker), `squeeze` (a timeline bar of days collapsing to hours), `race` (two lanes surging toward a finish line), `checklist` (ticks with drawn device icons), `stack` (real headline cards landing one by one). The stage split can also carry the race above the presenter (`race` on `stage-split`). Reach for these before rows or a page zoom.

Build a new form only when a script needs it, write it into `tools.editing.editorial.build_composition`, and add it to this table. A one-off scene for a single story can be written by hand in the composition, then harvested into the builder if the creator likes it.

## Grammar (fixed for every editorial video)

- **Real material first.** Every claim on screen comes from its source: footage, a capture, or numbers rebuilt from the real page and credited on screen. Third-party pages (leaderboards) are rebuilt with a source line, not shown as screenshots.
- **Camera always moving.** Footage and presenter shots push in slowly (1.14 or 1.10 to 1.0); pages drift; zooms use power3.inOut. Nothing sits dead still for more than 3 s.
- **Cuts.** Scenes rise in (y +560, blur 18 to 0, expo.out, 0.45 s) and lift out (y -480, blur 14, expo.in, 0.2 s). Headlines exit on a zoom-blur. The close folds its chips, pulses the tag and whips it out before the end.
- **Easing.** expo.out and power3 only. No bounce, elastic or back easing, no grid paper, no floating objects on blank pages.
- **Safe zone.** Content and text stay inside x 96-984 and y 220-1580 (channel DESIGN.md, Portrait video); the builder lays everything out inside that box.
- **Centring.** Every title, chip row, tag, card row and caption is horizontally centred (the creator, 2026-10-13: "all the visuals need to be properly centered"). The builder centres by construction; do not add fixed left margins.
- **Type.** Inter only, weights 500 to 800, tight tracking (-0.02 to -0.035 em). Titles 76 to 80 px, rows 54 to 62 px, scores 124 px, source lines 26 to 32 px in graphite.
- **Colour.** Ink `#191714` on paper `#FAFAF8` or white; graphite `#6F685E` for sources. One accent in every video: the creator's brand blue `#5B8CFF` (shorts-profile "Colour", 2026-10-20; the subject company's colour, used until then, was "very dull" as Claude orange). Company colours stay on their own logos; in comparisons each side keeps its own brand colour (series a and b).
- **Highlights.** Accent at 20% opacity, drawn left to right on the spoken word. Rectangles come from `tools.editing.editorial.find_text_boxes` (OCR), never from estimated character positions.
- **Captions.** The locked script's words, phrase-timed from `timing.json`: a dark pill whose bottom sits at y 1580 (box x 90-990, up to two lines, so it grows upward from 1580 and never leaves the channel safe zone) on full frames; top at y 880 on the split seam, none on a scene that carries its own labels.
- **The ask.** Shorts end with one short spoken ask after the thesis by default (write-short-script rule 20): a comment question tied to the thesis or follow for more. On screen it is the close's `cta` pill (white, accent icon), which takes the caption's place for the ask. The creator can turn it off per video (`cta.no_ask_reason`; the Meta Short has none).
- - **Captions move with the voice.** Word-by-word by default (the creator 2026-10-15: "more punchy ... moving on which word it is on"): the phrase pill pops in, upcoming words sit dimmed, and each word turns the accent colour and kicks up on its spoken time, then settles to white. Timed from the narration's word timings (`caption_words` in scenes.json).
**Credits.** Footage carries a top credit line ("Video: Meta", "AI-generated", "the creator's screen"); numbers carry a source line; page zooms carry their source in a header band across the top of the frame (solid to y 276, fading out by 380), never a floating label over the page's text. The builder refuses footage without a credit, numbers without a source line, a page zoom without its source and a headline without the page it rebuilds.

## Pictures before text (the creator, 2026-10-22)

On the ai-security-race rough v1 the creator said "It's just text everywhere. Why are there no other visuals in our editorial setup?... It should be able to do a lot more." Rows, headlines and page zooms are the source layer, not the whole Short. Every non-face beat names what the viewer sees besides words: a data picture of the number (grid, counter, clock, map, logo wall), real footage, a real screen, or a motion graphic from `make-motion-graphics`. A beat that is only a text card needs a reason in the visual plan. Rows-form text is measured and centred by the builder (`row_sizes`), and `check_layout.py` fails `misaligned` rows.

## Generated material

Image and video models are allowed where no real material exists (an idea, a mood, a metaphor such as "where the money is"). They are never evidence: no generated product screens, headlines, people, logos or numbers. Label a generated shot "AI-generated" whenever a viewer could take it for real. Billed generation goes into the visual plan's `generation_budget`, which the creator approves once per video.

## Worked example

`<projects>/VID-YYYY-MM-example/assets/motion/short/scenes.json` (v4, the published reference Short) uses every built form. Earlier builds are archived under that project's `_archive/motion/`.

## Checks before the creator sees it

`tools.editing.editorial.build_composition` lint (contiguous scenes, credits and sources), `npx hyperframes check`, `check_layout.py` (no overlapping or crowded text, nothing covering a page's lines), a frame probe of every cut and change, `tools.editing.editorial.verify_short_render` (format, -14 LUFS, no black frames, transcript match). Lessons with their history: `compose-editorial-short/references/lessons.md`.
