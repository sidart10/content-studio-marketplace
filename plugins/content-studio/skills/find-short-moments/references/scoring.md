---
type: reference
description: How find_moments.py scores a candidate span, with first-guess weights. Change the weights in the script's WEIGHTS table and note the reason here.
---

# Moment scoring

A candidate is a span of whole sentences, 20 to 100 s long, on the final master. The total is a weighted average of these factors (0 to 1). When there is no retention data, retention drops out and the other weights are rescaled.

| Factor | Weight | 1.0 means | Lower when |
|---|---|---|---|
| Stands alone | 0.25 | The first line opens clean | It opens on "it/this/that/they" (0.3), refers back ("as I said", "remember", "this one", 0.2), opens on "so/and/but" (0.75), or has an early pronoun in a short line (0.55) |
| Hook | 0.25 | The first line has a question (+0.35), a contrast or negation (+0.3), a number (+0.2), speaks to "you" (+0.15), and is 14 words or fewer (+0.2) | The first line runs past 25 words (-0.2) |
| Closure | 0.15 | The last line ends a sentence and a pause of 0.3 s or more follows | It stops mid-sentence (x0.5) or runs straight into the next word (x0.7) |
| Visual coverage | 0.10 | A sketch page or pop is on screen for the whole span | The span is mostly A-roll |
| Length | 0.15 | 45 to 90 s | It falls toward 20 or 100 s (down to 0.4). Changed 2026-10-12 from 20-50 s after the creator pushed back; shorts-pattern-analysis has <50 s at 0.71x and 65-100 s better |
| Retention | 0.10 | Viewers held 50% better than the video's average across the span | They held worse than average (0.5 = average) |

A span that starts within 2 s of a chapter start gets +0.03.

**Lane:** 70% or more visual coverage is a demo Short. 30% or less is a story Short. In between, it needs a fix (see `../../plan-short-visuals/SKILL.md`).

**Picking:** the highest score goes first. A later candidate is skipped when it overlaps a chosen one by 25% or more of the shorter span (was 30% until 2026-10-21). A span that opens on a back-reference or mid-thought is skipped when its earlier-start variant exists; the variant competes on its own score. The top `--top` picks are `ranked`; the next 5 are `reserve`.

## Clip rules (2026-10-21)

Methods restated from two MIT-licensed clip tools, OpenShorts and AutoClip; no code copied. The creator's guard rails in `../SKILL.md` win where they differ (length 20 to 100 s, not 15 to 60 s; no hook text card; no emoji or "POV:" hooks; flash-forward only with his OK).

| Rule | What the script does | Source |
|---|---|---|
| Overlap 25% | Two picks may share less than 25% of the shorter span. At 50%, two clips sharing 25 s of 59 s both survived and the same punchline came out twice. | OpenShorts `clip_selection.py` `dedupe_overlapping` |
| Start earlier, never cut the payoff | When the opening line scores under 0.75 for standing alone (it opens on "it/this/that", refers back, or has an early pronoun), or opens mid-thought (a connective, "and/so/but/because/or/like", or a list step, "First, / Second, / Next, / Finally,", carrying straight on from the sentence before: no chapter start within 2 s and less than 1 s of pause; added 2026-10-21 after #8 opened on "And you can actually go out there right now"), the candidate points (`better_start`) to the span that starts at the nearest earlier sentence that opens clean and not mid-thought, at most 20 s back and never past 100 s in total, with the same end. That span records `variant_of` and `start_moved_s`. | OpenShorts detail prompt ("move the START earlier, never by cutting the ending short"); AutoClip `boundaries.py` (start moves back at most 20 s to where the idea begins) |
| End on the answer | A span never ends on a question that the next sentence (within 2 s) goes on to answer: that question opens the next topic. The span one sentence shorter is scored instead. | AutoClip `boundaries.py` `_drop_trailing_question`; `clip_finder.py` ("one complete point, from its first sentence until the answer is finished") |
| New beat opens clean | The same connective at a chapter start or after a pause of 1 s or more opens a new beat: it scores 1.0 for standing alone, not the soft 0.75 (2026-10-21; the 11:23 chapter "So the next time your agent forgets something..." lost to a later start without it). | Follows from the mid-thought rule |
| Chapter's first line starts the next idea | A span never ends on a sentence that starts within 2 s of a chapter; the span one sentence shorter is scored instead (2026-10-21; #7 ended on the 11:23 chapter's first line and blocked that chapter's own Short). | Same reasoning as AutoClip `_drop_trailing_question` |
| End on the payoff, not the setup | A span never ends on a line that sets up the next one when speech follows within 2 s: a tail promise ("I can show you", "let me show you", "here's how", "watch this", "take a look", "for example", "like this"), a line ending on a colon, or a short "Here's why." / "Here's the thing." (5 words or fewer). A longer "Here's how I like to edit my videos." is a complete line (the creator quoting what he tells the agent), so it is not a setup. The span one sentence shorter is scored instead (2026-10-21; #4 ended on "...and I can show you" with the demo after the cut). | Same reasoning as AutoClip `_drop_trailing_question` |
| Word-snapped handles | `cut_in` = first word start minus up to 0.35 s, `cut_out` = last word end plus up to 0.45 s, each at most half the silence to the neighbouring word, so no other word is cut in. `first_word_start` and `last_word_end` keep the exact word times. Spans already sit on word edges, so OpenShorts' ±1.5 s search for the nearest word is not needed. SRT word times are spread evenly across each cue, so handles between words inside one cue are near zero. | OpenShorts `snap_clip_to_words` |
| First 1.5 s | `first_1_5s` is `visible_event` when a sketch page covers at least half of the first 1.5 s, `face` when the camera A-roll does (the plan's `pieces`, or list entries of kind `a-roll`/`face`), `visible_event` when another graphic arrives, else `unknown`. `first_1_5s_source` says which. A flag for the agent, not a filter; the face framer can fill `unknown` later. | AutoClip `docs/research/2026-10-what-drives-views` finding 2 (a face or a visible event by about 1.5 s; the opening is decided when the in-point is chosen) |
| Same point | Every pick and reserve has an empty `point` and `same_point_as: null`. The agent writes one plain line per candidate; the same line (case and punctuation ignored) or an explicit `same_point_as` means the same point. `dedup-points` keeps the higher score of each group, lists the others in `same_point_dropped`, and refills `ranked` from `reserve`. A yes/no call rather than a score because closed choices were stable across runs where continuous measurements were not. | OpenShorts detail prompt (DIVERSITY: never two clips that make the same point, tell the same story or land the same joke); `layout_picker.py` (categorical, not measurement) |

The 2-second test (OpenShorts) stays the agent's question in SKILL.md step 3: would the first 2 seconds stop a cold viewer?

## moments.json fields (schema 2)

Top level: `rules` (the constants above plus counts `dropped_trailing_question`, `dropped_setup_end`, `dropped_chapter_opener_end`, `earlier_start_variants` and `mid_thought_openers`, counted over spans), `ranked`, `reserve`, `same_point_dropped`, and `dedup` after `dedup-points` runs. Per candidate, beside the schema 1 fields: `id` (`s<first sentence>-s<last sentence>`), `first_word_start`, `last_word_end`, `cut_in`, `cut_out`, `first_1_5s`, `first_1_5s_source`, `point`, `same_point_as`, and on variants `variant_of` and `start_moved_s`. `start` and `end` stay the exact word times, so existing readers are unchanged.

## Second validation (2026-10-21, AI memory video, read-only run)

Same inputs as the first run, old script against new, top 10. Ranks 1 to 7 are identical. Old #9 ended on "...these memory files, get saved?", a question the next line answers; the new #9 runs on to the answer (5:19-6:46). Old #8 (2:33-3:40) and old #10 (0:27-1:51) shared 28% and 27% of their length with #3 (1:29-2:52), so the 25% rule drops them. Both replacements are earlier-start variants: #8 (2:48-3:34) starts on "And you can actually go out there right now" instead of "These are the instructions...", and #10 (0:27-1:33) starts on "When it forgets..." instead of "That thing doing all of this is called the harness." Thirteen of the fifteen picks open on a sketch page by 1.5 s; two open on the camera.

## Third validation (2026-10-21, mid-thought openers, AI memory video, read-only run)

Same inputs, top 10, before against after. Old #8 (2:48-3:34, opens "And you can actually go out there right now") is no longer ranked: its idea starts at 2:37.40 ("Before your messages even get there, it fills up the bottle usually in this order"), skipping "Like, you are a helpful assistant" (mid-thought) and "First, its own instructions" (list step). That variant (2:37-3:40, 63 s) is reserve #12: its first line scores 0.15 as a hook, and the version with the old end shares 25.4% with #4 (1:29-2:52), which already holds 2:37-2:52. Old #2 (11:28, "But ask yourself, did it ever get saved?") now starts at the 11:23 chapter ("So the next time your agent forgets something, don't just assume it's broken"), rank 3. Old #7 ends at 11:23.30 instead of on that chapter's first line. "But the bottle can only hold so much" (3:52 chapter start) rises from #4 to #2. Old #9 (5:19-6:46) gives way to "So now, where does all of this stuff..." (6:21 chapter start, 24 s) at #8, and a new #10 runs 4:39-6:08 (88.8 s). Ranks 1, 5, 6 and the old #10 are unchanged. #4 ended on "...and I can show you", a setup line with the demo after the cut; the setup-line rule (same day) fixes it: #4 now ends at 2:48.14 on "Like, you are a helpful assistant, here are all the tools that you have." (1:29-2:48, 78.9 s, score 0.821, still #4), and the 2:37 variant becomes 2:37-3:34 (57 s), still reserve #12. In this video only that one line counts as a setup; "Here's how I like my thumbnails" (5:28) and "Here's how I like to edit my videos" (7:21) are quoted examples and are left alone. Everything else in the top 10 is unchanged.

**Story clip:** the best candidate of 15 s or less. When none exists, trim the top candidate's first sentence.

## First validation (2026-10-12, AI memory video)

Four of the five hand-picked Shorts in `publish/shorts-package.md` appear in the top 10. Two start on the same line ("The model is not learning anything about you"; "So the next time your agent forgets..."); two overlap. The cold open was not ranked, which is reasonable because it repeats the long video's opening. Raw whisper words produced misheard names in the quotable lines, so the reconciled captions SRT is now the preferred input.
