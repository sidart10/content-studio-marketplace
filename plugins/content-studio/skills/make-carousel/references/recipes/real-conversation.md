# Recipe: a real conversation, told as a story

Status: **rejected** (the creator, 2026-11-29, on the base vs chat carousel: "this one is terrible, i don't like it"). Don't use it. A new attempt needs the creator's ask and a different design: the trial was seven mono text cards in a row with no pictures.

Why it might work: the same question to two AIs (or one AI over several turns), escalating, with the key line marked, so the reader swipes to see what it says next (airesearches in the 2026-11 research). Teardown recipe R8.

## Use for

A behaviour that real runs show better than an explanation: a base model against a chat model, a model before and after a setting, a model refusing then complying. Needs real, logged runs (prompt, model, settings, date) from the project's evidence, or new runs that cost nothing (local models) or that the creator approves.

## Content, and where it comes from

| Need | Where it comes from |
|---|---|
| The exchanges | the project's evidence folder (`evidence/*/runs.json`): exact prompts and outputs, never reworded; trimmed only with an ellipsis |
| How each is shown | a real screenshot of the app when the run was in an app (Claude first in examples); for API or local runs, the logged text set in the `email` kind (mono card: `from` = who said it, `when` = model and date), key line underlined in gold, never red |
| Why it happens | the project's script and research, one line, sourced |

## Slide order (7-10)

1. **cover**: the outcome promised, over a real picture: the app screenshot, or for local or API runs the model's own page captured fresh, with `"layout": "top"` (a `stat` over a dimmed screenshot read as noise in the trial). Keep the title to two lines so it clears the credit ("I asked two AIs how to fix bitter coffee. One answered. The other wrote a quiz.").
2-7. one real exchange per slide, escalating; the key line underlined; a short title saying what to notice.
8. the one-line explanation of why (the payoff, on the slide before the close).
9. **close**: one line, how it was run (model, date, local or app), credits.

## Checks (on top of the shared ones)

- Every output is word for word from the log, with its model, settings and date in the source line; no cherry-picking without saying so (give the tally when a run was repeated).
- Chat output: Markdown symbols and emoji are dropped and the source line says so; the words stay as logged.
- Model names are the real model (Qwen3-1.7B-Base), not a brand.
- Readable on a phone: at most about 60 words of output per card.

Rejected carousel (kept for reference only): `<projects>/VID-YYYY-MM-example/publish/social/carousel-conversation/`.

## The creator's notes

- 2026-11-29: "this one is terrible, i don't like it". A wall of logged text in mono cards, one after another, is not a carousel he wants.
