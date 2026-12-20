---
type: reference
description: The bad / better / best post's look, layout and wording rules, and the creator's notes.
tags: [bad-better-best, prompting, design, creator-notes]
---

# Look and rules

The house look (`studio-plugin/references/post-styles/README.md`): black and muted gold, 1080x1350, set by `render_explainer`'s gold palette and `"layout":"chart"`. Don't override it per topic. Format reference: Ruben Hassid's Fable 5.2 post (`2026-11-carousels/one-pagers/refs/x-rubenhassid-fable-prompting-guide.jpg`, study row 8).

- **Three boxes, top to bottom.** Each is a chat box with a small header (coloured dot, "Bad prompt" / "Better prompt" / "Best prompt", a grey why-line on the right) and a model picker plus send button at the foot. Bad is faint, Better is grey, Best has the gold border.
- **Highlights.** `**phrase**` paints the change. Better highlights the one change the post is about; Best repeats that same phrase so the eye follows it down. No other highlights.
- **Placeholders.** `[the result]` in grey shows what the reader fills in. Best is a template, Bad and Better are concrete examples of one task.
- **Fit.** The ladder module grows the box text to fill the page (up to 30px) after the web fonts load, then spreads the gaps and centres. If the self-check flags overflow, cut words in Best; never shrink the type below the default.
- **Words.** Two-line title "How to prompt <model>,\nfrom <maker>'s own guides"; a one-line dek; one source line naming the guides and the read date, ending "Prompts in our words."
- **The tasks.** Use an everyday work task anyone recognises (a slide, an email, a summary), not a coding task, unless the guide is only about code.

## Wording traps

- These are the vendor's recommendations, not test results. Say so in the LinkedIn text.
- Name the model the guide is for (GPT-6.2 Astra), not the app or family.
- Paraphrase lines into plain words, but never add advice the guide doesn't give.

## The creator's notes

- 2026-12-02, first topic (GPT-6.2, from OpenAI's API and Codex guides; Bad drops "be concise", Better and Best highlight "When I review it, I'll check:"): "yes lets do it". Approved.
