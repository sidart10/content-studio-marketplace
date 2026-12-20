# window-reveal

The take pulls back (scale 0.5) into an app window on paper: a title bar with dots and a wordmark above
it, a "rendering" strip with a waveform filling under it, and a task panel overlapping its left edge whose rows spin
and tick one by one. Panel and window sit centred as one group. Then it pushes back to full frame.

Module: `tools/editing/editorial/th_effects/panels.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

What an agent did, a process with steps. Once per Short.

## Fields

| Field | Default | What it does |
|---|---|---|
| `rows` | required | 3 to 6, strings or `{text, at}`; 22 characters |
| `title` | "Working on" | Panel header |
| `mark` | none | Title-bar text |
| `status` | "rendering" | Strip label |
| `scale` | `0.5` | 0.42 to 0.6 |

No `label` (lint rejects one). Needs 2.4 s or more. Pending rows are graphite at 75% and ticks are ink on the accent, for contrast. The window's
shadow is listed before the paper spread in one box-shadow (the first shadow paints on top).

## Example

```json
{"kind": "window-reveal", "at": 18.56, "mark": "Agent", "rows": ["Read your message", "Checked its memory", "Set the reminder"], "out": 22.9}
```

Preview: `python3 -m tools.editing.editorial.effect_preview window-reveal [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 11). His copies the Claude desktop window. Ours is a plain window in the kit.
