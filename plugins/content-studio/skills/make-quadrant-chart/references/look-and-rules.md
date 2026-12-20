---
type: reference
description: The quadrant chart's look and layout rules from the creator's rounds on the AI-jobs trial, icon choices that failed, and the creator's notes.
tags: [quadrant-chart, design, creator-notes]
---

# Look and rules

The house look (`studio-plugin/references/post-styles/README.md`): black and muted gold, Inter Tight titles, a 2048x1700 page so people can zoom. The builder sets all of this; don't override it per topic.

- **Layout.** Lines cross at the exact centre (ranks, not raw values) so the four quadrants are equal. Small title top-left, handle top-right, one-line dek, one-line source. No tick numbers, no notes inside the plot, no corner captions that repeat the axis words.
- **Items.** An icon (emoji, logo-kit logo or face) with a small label centred directly under it, never beside it and never moved; no bare dots, no bold labels. Plenty of air: drop an item rather than squeeze it. 30-45 items, at least 5 in each quadrant.
- **Colour.** Icons in black and white; the side the chart is about gets a soft gold wash and gold-tinted icons (`"icons": "split"`), and its axis label is gold.
- **Flags and logos keep their colours** (`"icons": "none"`): greyed flags turned France, Italy and Peru into plain stripes (first countries build, 2026-11-30).
- **Icons that failed:** a hammer for judges (reads as a tool, a construction job), fire for welders, a teddy bear for childcare workers, ghostly greyscale faces (massage therapists, skincare). Prefer an object people use in the job over a face; check every icon in greyscale.

## The creator's notes (AI-jobs trial)

- 2026-11-29, round 1, dots with bold labels: "super super ugly".
- 2026-11-30, round 2, 45 crowded icons with labels beside them: "so crampped i cant tell what dot represents what ... the quadrants seem off in sizes".
- 2026-11-30, round 3, off-white like the reference: "this isnt in my style? where it our design style?"
- 2026-11-30, round 4, house look with split icons: "sorta better". In the discussion that followed: the topic repeats Marco's 8.3M chart, so make something new; he wants this repeatable on fresh topics with good research ("create a set up and skill where this is repeatable and can be built w good research on fresh topics").
- 2026-11-30, first fresh topic (countries ahead on AI for their income; flags in colour, diagonal fixed with the residual measure, `must` headline countries): "yeah much better i think so this is good too". Skill approved.

## Lessons from building charts

- 2026-11-30, countries: when one measure mostly follows the other (AI use follows income, R² 0.72), the raw chart is a diagonal with empty corners and says nothing new. Plot the first measure against what the second predicts ("ahead or behind for its income") and say so in the dek. Rank among the candidates, not the whole population, when the recognisable items all sit at one end of it. Mark the handful of headline items `must` so the picker places them first.
