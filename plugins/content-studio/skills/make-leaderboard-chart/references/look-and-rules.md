---
type: reference
description: The leaderboard post's look, layout and wording rules, and the creator's notes.
tags: [leaderboard, design, creator-notes]
---

# Look and rules

The house look (`studio-plugin/references/post-styles/README.md`): black and muted gold, 1080x1350, set by `render_explainer`'s gold palette and `"layout":"chart"`. Don't override it per topic.

- **Rows.** 6-10, ranked (best or worst first, stated in the dek: "Lower is better."). Logo, name, one short grey note (the second number or the maker), a muted bar, a thin range whisker, the big number right-aligned and rounded to whole numbers.
- **One gold row.** `highlight` only the row that carries the story (the surprise), never the winner by default.
- **Words.** Two-line title as a question the measure answers; a one-line dek that defines the measure in plain words; a small axis line above the bars; one source line naming the source, the version, the read date, what the bar is and what the line is.
- **Whisker.** Only from a published range (a CI, or the spread across a model's settings), labelled as what it is in the source line. No whisker when the source gives one value.

## Wording traps

- Say what the number is a share *of*. "Makes up an answer 59% of the time it doesn't know" is right; "wrong 59% of the time" is false (hallucination rate is wrong ÷ non-correct answers).
- Name models, not families or apps (Fable 5.2, GPT-6.2 Sol), and say one company's test when it is.

## The creator's notes

- 2026-11-30, first topic (AA-Omniscience hallucination rate, 10 models, Fable 5.2 in gold as the most accurate model that still bluffs): "awesome continue". Approved.
