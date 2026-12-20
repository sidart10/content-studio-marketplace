# cover

A magazine cover: a masthead (Inter 900 caps) rises letter by letter out of a mask behind his head, low
enough that his hair covers its foot; a hairline frame round the page sits behind him too; two small-caps kickers run
above the masthead's ends. A cover line under the chin appears only when there is room (never on a close-up).

Module: `tools/editing/editorial/th_effects/depth.py`. Status: built 2026-10-19, previewed at normal and lean-in
headroom, on the effects sampler; waiting on the creator's watch.

## When to use

The thesis word, a named idea ("HARNESS"). It takes the soft landing hit like `giant`.

## Fields

| Field | Default | What it does |
|---|---|---|
| `text` | required | One word, 8 letters at most |
| `word_at` | `at` | When the letters rise |
| `kickers` | none | A pair, left and right, 18 characters each |
| `line`, `kicker` | none | Cover line (34 characters) and its small label; dropped when the chin leaves no room |
| `tone` | `dark` | `dark` ink for light rooms, `light` paper for dark rooms |
| `frame` | `true` | The hairline frame |

No `label` (lint rejects one). With no headroom on the line the masthead moves in front at the top of the safe box, like `giant`'s slab.
Never set the creator's name in it (his name is never high-contrast serif; ours is Inter anyway).

## Example

```json
{"kind": "cover", "at": 0.2, "word_at": 3.2, "text": "HARNESS", "kickers": ["The AI issue", "Memory week"], "out": 5.8}
```

Preview: `python3 -m tools.editing.editorial.effect_preview cover [--start 19]`.

## Reference and how ours differs

From the tenfoldmarc study (`<banks>/research/creator-studies/2026-10-tenfoldmarc/effects-catalogue.md`, effect 16). His masthead is a high-contrast Didone serif in cream. Ours is Inter in ink or paper, per the editorial kit.
