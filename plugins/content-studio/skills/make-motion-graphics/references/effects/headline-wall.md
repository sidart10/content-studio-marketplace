# headline-wall

Two to six cards (a headline, a post, a quote) pin up on the wall around his head, dealt one after
another with a small tilt and an accent pin; they sit behind him, so his hair crosses their edges, and stay above the
brow line. A search bar types the question across the top in front, with its key word highlighted.

Module: `tools/editing/editorial/th_effects/walls.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

"Everyone is saying", proof that a thing is real. Real, checked content only: who wrote or said it, never invented quotes.

## Fields

| Field | Default | What it does |
|---|---|---|
| `cards` | required | 2 to 6 of `{type: headline|post|quote, source, text}`; `*word*` highlights; 44 characters |
| `search` | none | The typed question, `*word*` marks the key word; 40 characters |

No `label` (lint rejects one). Behind-layer text is auto-marked `data-layout-allow-occlusion` by the builder (the check sees the cut-out video as
opaque). The key word is one `<mark>` round its letters: one per letter overlapped its neighbours.

## Example

```json
{"kind": "headline-wall", "at": 39.6, "search": "is my AI *learning* me", "cards": [{"type": "headline", "source": "the creator Short", "text": "Your AI isn't learning you"}], "out": 42.6}
```

Preview: `python3 -m tools.editing.editorial.effect_preview headline-wall [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 08). His cards scatter across the whole room. Ours cluster round the head in the creator's headroom.
