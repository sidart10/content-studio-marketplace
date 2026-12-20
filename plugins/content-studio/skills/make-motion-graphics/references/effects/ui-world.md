# ui-world

The room above his shoulders becomes a quiet paper app canvas (soft bottom edge), a small wordmark with an
accent chip, and a prompt box whose placeholder gives way to typed text; the send button darkens when it is in.

Module: `tools/editing/editorial/th_effects/walls.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

Asking an AI, "you just type". Subtle on a white wall; strongest on a darker room.

## Fields

| Field | Default | What it does |
|---|---|---|
| `text` | required | The prompt, 34 characters |
| `mark` | none | Wordmark text, 18 characters (text only, no logo) |
| `placeholder` | "How can I help you today?" | Before typing |
| `line` | chin + 60 | Where the canvas has faded out |
| `speed` | `0.035` | Seconds per character |

No `label` (lint rejects one). Its control row is `.ctl`: a `.row` class collided with the builder's rows form and broke the box.

## Example

```json
{"kind": "ui-world", "at": 12.62, "mark": "Telegram", "placeholder": "Message the agent", "text": "Remind me to call a speaker at 6", "out": 18.5}
```

Preview: `python3 -m tools.editing.editorial.effect_preview ui-world [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 03). His canvas copies Claude's UI. Ours is the editorial kit's paper and Inter with a text wordmark.
