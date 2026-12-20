# checklist

An ink card in the headroom: a small-caps title with an accent dot, an "N of M" counter, a progress line,
then two to four rows that type in fast; each row's circle fills with an accent tick on its cue and the counter and
line step on.

Module: `tools/editing/editorial/th_effects/panels.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

Steps, "three things", the contents of a video.

## Fields

| Field | Default | What it does |
|---|---|---|
| `rows` | required | 2 to 4 strings or `{text, at}` (at = when it ticks); 24 characters |
| `title` | "Steps" | 22 characters |

No `label` (lint rejects one). Ticks default to spreading across the line; give each row its spoken word as `at`.

## Example

```json
{"kind": "checklist", "at": 29.6, "title": "In this video", "rows": [{"text": "What gets saved", "at": 30.2}, {"text": "Where it lives", "at": 31.3}, {"text": "How it comes back", "at": 33.4}], "out": 34.8}
```

Preview: `python3 -m tools.editing.editorial.effect_preview checklist [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 07). His sits top left. Ours is centred (the creator's rule).
