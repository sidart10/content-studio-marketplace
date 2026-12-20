---
type: reference
description: Colour theory for the creator's thumbnails. Build every thumbnail on two colours 120-180 degrees apart on the wheel, a large field and a small pop, chosen on purpose in the concept spec and checked by colour_pairs.py.
tags: [thumbnails, colour, design, packaging, calibration]
---

# Colour theory for thumbnails

Added 2026-11-05 at the creator's request, after he sent Linden Chasteen's reel "Color Theory is a cheat code for business YouTube" (instagram.com/reel/DbSnOgxvnj6) and said our current thumbnails suck.

## What the reel claims
- The best thumbnails (MrBeast, Alex Hormozi and other business channels) are built on **two main colours far apart on the colour wheel**: orange and green, red and blue, pink and blue, yellow and blue.
- That spacing gives the strongest contrast, so the thumbnail catches the eye in the feed.
- He says the pairs are "one-third of the way across" the wheel. His own examples run from a third of the way across (about 120°: red/blue, orange/green) to straight opposite (180°: yellow/blue). So the rule we use is **120–180° apart**, not strictly complementary.

## What we measured (2026-11-05)
`tools/thumbnails/checks/colour_pairs.py` finds the main colour (the strongest 90° arc of saturated pixels) and how much of the frame sits 120–180° away from it (the partner).

| Set | Partner colour ≥ 2% of frame |
|---|---|
| The reel's 4 examples | 4 of 4 (10–26%) |
| 40 outliers from our style sets (Riley Brown, Brendan Jowett, MKBHD) | 24 of 40 |
| The creator's live thumbnails ("This is all it remembers", "AI hacked this") | **0 of 2** (0.0% and 1.9%) |

- Both of the creator's thumbnails are **orange (his skin and the warm key light) on black and grey**, with nothing cool against them. "This is all it remembers" is also the least colourful dark frame we measured (colourfulness 36; the dark-studio outliers reach 50–80).
- Total colour isn't the issue. Brendan's white-studio winners have only 4–20% colour, but there is always a second hue: a red word against a blue logo, a teal screen against warm skin.
- So the rule is a second colour on purpose, not more saturation. That also keeps the creator's house look (`prompt-guide.md`): the 2026-10-12 rejections were saturated blue *and* pink with neon glow, two loud colours and no neutral.

## The method
1. **Start from what is fixed.** The creator's skin is always in the frame and reads as orange, so a **cool field** (deep blue, navy, teal) is his free partner, the classic orange-and-teal. The hero logo is fixed too: pick the field against it.
   - Claude orange / Anthropic clay → deep blue or teal field
   - Hugging Face yellow → blue or violet field
   - OpenAI black-and-white → the logo is neutral, so the pair comes from the field and the light (teal field, warm key on the creator)
   - Muse / Meta blue → warm field (amber, orange), or keep blue and pop orange
2. **One colour is the field, the other is the pop.**
   - Field: the background, set or light, a large area, deep and slightly muted.
   - Pop: the hero object, the caption accent word and a rim or practical light, a small area at full strength.
   - Everything else is neutral.
3. **Let the pair carry the story where it can.** Before and after, old and new, broken and fixed: give each side one of the two colours, like the reel's "24 HRS" orange brain against the "12 MIN" green brain. Then the colour says the contrast before anyone reads a word.
4. **Never black as the field.** YouTube's dark mode is #0F0F0F, so a near-black field disappears into the page. Use deep navy or deep teal instead: it still reads as dark and moody, but it has a hue. Our dark-desk outliers that win (Brendan's navy sets) do exactly this.
5. **Keep his face natural.** Neither colour tints his skin; the pop light goes on the rim and the objects, not the face. Face-lock restores his face anyway, and a tinted face would clash with the restored one.

## In the pipeline
- **Concept spec:** every spec names its pair under `colours: {field: "...", pop: "...", why: "..."}` (`concept-spec.md`). Score it with the idea: a pair that also tells the story beats a merely pretty one.
- **Generation:** `python3 -m tools.thumbnails.generation.make_presenter_edit styled --style colour-pair,<house-style> --colours "<field>,<pop>"`. The `colour-pair` style set (10 MKBHD and Brendan outliers with a partner colour on 8–21% of the frame) carries the look; `--colours` adds the instruction to the prompt. `styled` and `rebuild` print a colour line for every output.
- **Checks:** `tools/thumbnails/checks/check_thumbnail.py` reports `colour` (warn when the partner range holds under 2% of the frame). It is a warn, not a fail: about a third of proven outliers win without a pair. A thumbnail with no second colour needs a reason, recorded in the spec as `colours: {none: "<why>"}`.
- **Re-calibrate** when Test & Compare results come in: record which slot had a pair in `python3 -m tools.thumbnails.thumbnail_studio result`, and update the table above.
