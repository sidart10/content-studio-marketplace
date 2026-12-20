# Independent motion review protocol

## Scoring

Score every assigned dimension from 1 to 5:

- 1: broken
- 2: weak
- 3: usable with issues
- 4: production-ready
- 5: exemplary and reusable

Run reviewers independently and aggregate only after all scores are complete. The designer cannot review its own work.

## Reviewer roles

### story_brand_reviewer

- concept clarity
- visual storytelling
- brand fit
- motion-language discipline
- recall

### craft_legibility_reviewer

- After Effects craft
- visual hierarchy
- text readability
- mobile legibility
- system repeatability

### integrity_feasibility_reviewer

- factual integrity
- UI authenticity
- narrative utility
- production feasibility
- production efficiency

## Gate 0: input readiness

Require a creative brief, source-of-truth script or claim, brand direction, evidence classifications, and delivery formats.

Veto when the message, provenance, or delivery format is missing.

## Gate 1: concept and rough frames

Run `story_brand_reviewer` and `integrity_feasibility_reviewer`.

Pass only when:

- concept clarity and factual integrity are each at least 4,
- each reviewer totals at least 20/25,
- no dimension is below 3.

Veto when the viewer cannot explain the point in one sentence, illustration is presented as proof, motion beats have no narrative job, or the concept depends on reading labels.

## Gate 2: styleframes, animatic, and motion proof

Run all three reviewers.

Pass only when:

- story and brand total at least 21/25,
- craft and legibility total at least 20/25,
- integrity and feasibility total at least 21/25,
- concept clarity, brand fit, After Effects craft, mobile legibility, factual integrity, and production feasibility are each at least 4.

Veto when key text is unreadable on a phone, timing or composites look unfinished, playback is confusing, identity relies only on palette, UI truth is fabricated, or the proof cannot scale beyond one heroic build.

## Gate 3: production lock

Run `craft_legibility_reviewer` and `integrity_feasibility_reviewer` on the reusable package.

Pass only when another operator can rebuild it from documented rules, it survives three topic swaps, and its revision cost fits the pipeline.

Veto when timing rules are undocumented, asset provenance is unclear, or a copy change breaks the system.

## Iteration

- Convert every score below 4 into one revision ticket.
- Group tickets as message, story, craft, brand, legibility, integrity, or feasibility.
- Revise one hypothesis per cycle.
- Return to the earliest gate that could have prevented a veto.
- Re-run the failed gate before continuing.
- After two failures in one dimension, change the concept or system instead of polishing.

## Optional viewer test

At Gate 2, show once on a phone to five target viewers. Pass when four can state the message, four can read the key text without replay, four recognize the intended brand feeling, and none mistake simulated evidence for authentic capture.
