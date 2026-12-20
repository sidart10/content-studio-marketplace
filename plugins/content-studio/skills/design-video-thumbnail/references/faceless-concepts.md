---
type: reference
description: How to make thumbnails and covers without the creator's face - idea-led concepts (document, object, public figure made safe, comparison, reaction card), mockups before renders, and the plate route.
tags: [thumbnails, covers, faceless, concepts, antioch-creative, packaging]
---

# Faceless thumbnails

Added 2026-11-18 after the creator pointed at ant (@antxoch, Antioch Creative) as "how we should be making our thumbnails" and asked for thumbnails apart from the ones with his face. In AI commentary the story is often a company, a paper or a product, so the thing can carry the click without a face. The creator's face is still the default for long-form (`thumbnail-patterns.md`); a faceless concept goes in the set only when the object tells the story better than his face plus the object would.

## The rule ant's work shows

**One idea that raises a question, built from a trusted or recognisable thing, with one word or none.** The title does the arguing; the thumbnail only sets up the question.

Reference: "Harvard Just Discovered AI Isn't Actually Working" (2026-11, 15K-subscriber channel, 1.1M views in 3 days, 8.5% CTR, 78.6x outlier). The word HARVARD in a newspaper serif across a real-looking research paper, a famous face peeking through a tear in the paper. ant's own account of how it was made:
- **Cultural hacking:** pair a trusted name (Harvard) with a figure everyone recognises; instant familiarity plus curiosity.
- **Ideas from outside YouTube:** the idea came from a Pinterest image of eyes peeking through torn paper, rebuilt with a Harvard paper.
- **Mockups first:** four rough layouts of the same idea before choosing a direction.

## The craft bar (the creator, 2026-11-18)

ant's Harvard thumbnail is a **photograph of a physical scene**: real paper with grain, a torn edge with depth and shadow, a real recognisable face, soft editorial light, a newspaper-serif masthead, a muted palette. The first NVIDIA mockups were flat CSS posters (a drawn chip, spec tables, poker-chip circles) and the creator rejected them outright ("what rubbish are u recommending me"). So:
- Never show the creator drawn, vector or CSS-built objects as a cover or thumbnail, not even as a "rough mockup". Every option he sees is photoreal: generated photographic plates, real photos, real paper and objects.
- Mockups differ in idea and framing, not in finish. Four cheap photoreal drafts (one paid batch, cost stated first) beat four free flat layouts.
- No infographic clutter: no spec tables or labels on a cover; one masthead or word, one object, one question.
- Before showing anything, put it next to the reference (the Harvard thumbnail) at phone size and ask whether it belongs on the same shelf. If not, it doesn't go to the creator.

## Faceless concept types (templates in `../assets/thumbnail-templates.yaml`)

| Template | What carries the click | The creator's niche example |
|---|---|---|
| `document-set` | A real paper, memo, filing, announcement or chart, rebuilt big with the institution's name as the word | A METR or Stanford AI Index page, torn open; a leaked-memo page with one line circled |
| `object-hero` | The thing itself, huge and perfectly lit, product-photo style (MKBHD) | The RIVA 128 chip with a "NOT TESTED" tag; the glasses on a bare table |
| `public-figure-safe` | A real person shown safely: from behind, silhouette, hands, the jacket, eyes behind torn paper, or a credited press photo | Jensen from behind in the 90s lab, small, the chip as hero |
| `censored-group` | A row of real people with bars over the eyes, one face clear: "these people did it" | ant's "it's their fault" (554K views); only for a claim the video proves |
| `reaction-card` | A tweet, review or headline card next to the object; the public reaction is the claim | A 1-star review card on a product; a real post card beside the logo |
| `before-after` (existing) | Two states, one cue; each side takes one colour of the pair | Old vs new logo; a number that changed |

## Gates (on top of the skill's gates)

- **Honesty:** every visible word and every real document is something the video backs up (`claims:` with proof lines). A rebuilt document must say what the real one says; never invent a paper, a quote or a headline. Censor bars and "it's their fault" framing need a claim the video proves and the creator's `honesty_signoff`.
- **Real people:** never generate a photoreal face of a living public figure. Use a credited press photo (rights noted, `no_sid_face_ok: true` in the spec), or show them from behind, as a silhouette, or by a detail. Generated scenes contain no people.
- **Logos and institution names** come from the logo kit or are typeset; never let a model invent a mark or a crest.
- **Colour pair** still applies (`colour-theory.md`): a field and a pop 120–180° apart, never a black field.
- **No overlay text** (the creator, 2026-11-20 and 2026-11-22). Heavy orange capitals "ruined everything"; the same images re-set in NVIDIA-cover serif bars were still "horrible... ruining all of the images". A faceless thumbnail is the photograph alone: the YouTube title sits beside it and does the arguing. Any word must be a physical thing inside the photo (a typed card, a placard, a masthead on a real paper, a handwritten note), generated or typeset as part of the scene, never a caption, bar, tag or headline laid on top. The NVIDIA story cover's caption bars belong to that Short's cover (a vertical cover carries its title by convention), not to 16:9 faceless thumbnails.

## Method

1. **Find the question.** From the locked script, name the trusted thing (institution, paper, product, person) and the question it raises. Write it as "what's behind / inside / wrong with X?".
2. **Start from the inspiration bank.** Run `python3 -m tools.thumbnails.inspo_bank find <words>` or `devices`, and `sheet --device <d>` to see a shelf of conceptual photos, photo edits and magazine covers (`thumbnail-studio/inspo/`, README there). If nothing fits, look on niche sites (Are.na first, then Behance, magazine covers, art photography), add the good finds with `inspo_bank add`, then build from them.
3. **Take the idea and staging from the reference; render it in the channel's cinematic look.** Write a short **reference read** first (what the photo swaps or twists, the hero object, how much of the frame it fills, where the empty space is), so the draft visibly comes from the reference. Then shoot it our way: a dark, moody room or seamless, one directional light with real shadow and depth, one warm pop against cool teal or navy, real materials, film grain. History: on 2026-11-20 the creator first said the 2026-11-19 drafts (knolling grid of SOUL.md cards, laptop under a bell jar, laptop in a cloud, robotaxi wrapped in barrier tape, steering wheel on a plinth) were "vastly differing" from their references; the redo copied each reference's pale, flat studio look faithfully, and he then said the 2026-11-19 cinematic drafts "were still the best outputs so far". So the reference supplies the idea; the look stays ours. Show each draft beside its reference so the link is visible. We rebuild the idea ourselves; the third-party image itself is never sent to a model.
4. **Make 4 photoreal drafts** (one paid batch, cost stated first), and show each one beside its reference at the same size. Score each pair on the read: a draft whose idea or staging no longer comes from the reference is a miss and is redone before the creator sees it. Never flat, drawn or CSS placeholders (craft bar above). Then run the virality pre-screen on the batch (below, `viral_grade`) and show its grades beside the drafts. Pick the direction with the creator, then finish.
5. **Make the plate:** `.venv/bin/python -m tools.thumbnails.generation.make_prop <name> --full-frame --desc "<what it is>" --prompt "<the scene, the hero object filling the frame>"`. `--full-frame` drops the "empty space for a person" rule, so the hero fills the frame. It is a dry run with cost until `--yes`. Documents are better typeset as an HTML `image` layer from the real source than generated, so the words are exact.
6. **Write the spec** with no `subject:` block (`concept-spec.md`), the plate, no text layers (see No overlay text), logos as `logo` layers and any real photo as an `image` layer. Run `make_thumbnail.py`; every render passes `review-video-thumbnails`.
7. **A/B variants are the same idea framed differently** (ant makes 2–3 per video): a tighter crop, the word moved, the tear bigger. Three *different* ideas still fill the Test & Compare slots; a faceless idea can be one of them next to two face ideas, which also tests face against no face.

## Shorts covers

A Short's cover is made by `social-derivatives`. Since 2026-11-18 the creator's face is optional on covers: the cover carries one aesthetic, intriguing idea, and at least one of the 2–3 cover ideas pitched is faceless (`shorts-profile.md`, "An idea on the cover, face optional"; it replaces the 2026-11-14 face-on-every-cover rule). Archive Story covers built from the story's own scene (the NVIDIA cover) are one faceless kind. The same rules apply: a short title, the hero object big, a visual question.

## Virality pre-screen (2026-11-23)

The creator asked whether drafts are graded on virality. `python3 -m tools.thumbnails.checks.viral_grade` puts each draft in a blind set with a real hit (2x+ its channel's median views) and a real flop (0.6x or less) from one channel, faceless where possible, from the bank (`inspo/_viral/2026-11-23-faceless/`, 178 thumbnails from 18 photo-led explainer channels; rebuild with `viral_grade bank <handles>` when it is over a month old), plus 20 control sets. The `thumbnail-critic` agent ranks and scores them (`studio-plugin/agents/thumbnail-critic.md`); `viral_grade score <run>` unblinds and writes `research/viral-grades/<run>/grades.md`. Read the control line first: grades count only at 60%+ hits first and p < 0.05 against chance; otherwise they are advisory. Do not tell the creator to brighten a draft for being dark: on 211 same-channel pairs, brightness, contrast, colour and clutter did not separate hits from flops (`viral_grade metrics`). Record the creator's picks with `viral_grade pick <run> <ids> --said "..."`; `viral_grade calibrate` reports agreement. Grades rank drafts for the creator; they never pick or block one.
