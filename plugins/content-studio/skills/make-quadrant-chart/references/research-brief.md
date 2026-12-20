---
type: reference
description: The brief a content-researcher gets for a quadrant chart's data, and the files it must return.
tags: [quadrant-chart, research, brief]
---

# Research brief for a quadrant chart

Fill the brackets and hand this to `content-researcher` (model: opus).

> Topic: [title]. Across: [measure, unit, which way is "more"]. Up: [measure, unit].
> Sources to try first: [named datasets]. Accessed date: today.
>
> 1. Find the primary source for each measure (the dataset itself, not an article about it). Note its date, coverage, what it measures and what it does not, and its licence. If the full set is available (every occupation, every model on the leaderboard), save it as `population.csv` (`id,x_value,y_value`), so items are ranked among everything, not only among the ones we show.
> 2. Write `items.csv` with 80-130 candidates, the most recognisable first (the order is the pick priority): `label` (what a stranger calls it, 2 words where possible, at most about 28 characters), `icon` (one emoji that means it at a glance, never reused) or `image` (a logo-kit path), `x_value`, `y_value` (raw numbers, no units), `x_source`, `y_source` (URL plus the row or table), `note` (anything odd: a merged category, an estimate). Leave out any item missing a sourced value on either axis. Never guess.
> 3. Write `sources.md`: each dataset with URL, date accessed, method in plain words, what a high value does and does not mean, every estimate, and anything excluded and why.
> 4. Write `topic.json` (fields in `tools/writing/posts/quadrant_build.py`'s docstring): the title as a question to the reader, a one-line dek with `{n}`, axis words with arrows (the wash side is the side the chart is about), one short source line per measure. Leave out corner captions.
> 5. Report 5 items that land somewhere surprising, with their values.
>
> Don't render, post or contact anyone. Paid data needs the creator's OK first.

Then run `python3 -m tools.writing.posts.quadrant_build <topic dir> --render` and read `picks.csv` before judging the chart.
