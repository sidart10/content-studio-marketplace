# Recipe: the chart is the hook

Status: **trial**. Its first carousel goes to the creator for review; it becomes approved only when he approves it.

Why it might work: one striking real chart carries the story; a line that breaks away or a bar that dwarfs the rest makes people stop, and the slides around it explain it (Scientific American's record-heat chart 7.5x, Vox's food-stamp chart 5.6x in the 2026-11 research). Uses the chart look the creator approved for one-pagers (2026-11-28/29). Teardown section 4: "charts appear once, as the turn".

## Use for

A number that moved in a way people don't expect: a company's revenue, a cost that fell, a benchmark gap that closed. Needs primary data (a filing, the company's own figures, a named dataset) with dates.

## Content, and where it comes from

| Need | Where it comes from |
|---|---|
| The numbers | a primary source (SEC filing, company results, a named dataset such as Epoch AI), every point dated; estimates said as estimates |
| The chart | the `chart` slide kind (render_explainer modules: `line`, `bars`, `pairs`, `stat`), real values only, units on the chart |
| Context and faces | press photos (Google Images → Lens, credited) of the people or product behind the number |
| What it means | the project's research and the creator's angle; one counterpoint when the number hides something (e.g. revenue up, losses too) |

## Slide order (6-8)

1. **cover**: the striking fact in one line over a real photo of the company's person or product ("Anthropic made $0.38 billion in a quarter. 18 months later, $17 billion."), or a `stat` slide with the number.
2. **chart**: the chart itself, full width, one title naming what to notice; source under it.
3-5. **photo** or **headline**: why it moved, one reason per slide, sourced.
6. **chart** or **stat** (optional): the counterpoint or the second number that changes the reading.
7. **photo** or **text**: the payoff, what it means (slide before the close).
8. **close**: one line, credits.

At most two chart slides; every other slide has a photo or one big line. Never a run of text cards.

## Checks (on top of the shared ones)

- Every point on the chart matches its source; the axis starts where it honestly should (`from_zero` when sizes are compared).
- The title names the one thing to notice; the chart's key point is labelled.
- A number that hides a cost shows the cost too.
- Alignment: every number, label and chart end sits inside the 84px side margins, and before→after pairs stack one under the other (the renderer does this on story slides). The fit check now flags anything that crosses a margin; look at slides 2-7 at phone size anyway.

## The creator's notes

- 2026-11-29, on slide 5 of the Anthropic carousel: "things are not aligned it seems ... we want to avoid such things in the future". The two before→after pairs sat side by side, the left numbers filled their column, so the columns were uneven and the two numbers read as one run-on line; slide 2's end label also ran past the right margin. Fixed in the renderer (pairs stack, end label moves above the dot when it won't fit) and the fit check now catches both.
