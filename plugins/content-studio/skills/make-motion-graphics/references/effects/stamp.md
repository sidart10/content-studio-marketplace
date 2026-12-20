# stamp

A rubber-stamp badge slams into the headroom: a thick outlined rounded rectangle with a thin inner rule, one all-caps
word in Inter 900 and an optional small caps line, tilted a few degrees. It drops from 1.6× to full size on expo.out,
jolts for two frames like an ink press, and a faint ring of ink spreads out from its edge.

Module: `tools/editing/editorial/th_effects/objects.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

A verdict on one word: shipped, approved, verified, rejected, done, "official". The slam lands on the spoken verdict.
Use sparingly; it is the loudest of the headroom effects.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | The slam starts at `at`; the builder removes it at `out` (the last effect holds to the end) |
| `text` | required | The stamped word, 1 to 12 characters (shown in caps; long words shrink) |
| `sub` | none | Small caps line under the word, 24 characters max |
| `rotation` | `-6` | Tilt in degrees, within ±12 |
| `size` | from the word | Word size in px (118 max by default) |
| `label` | none | A small line above the stamp (placed by the module; moves below an index-panel when one is up) |
| `y` | from the head band | Stamp top; leave unset |

Size: word size + 68 px tall (+32 with `sub`), width from the word, centred. Top = max(`ctx.safe_top` (or below the
label), head band − height − 10), with room kept on both sides for the tilted corners. Timing: scale 1.6 → 1 and the
tilt settling in 0.3 s expo.out; at 0.12 s a 2-frame offset jitter (+6/−4 px, then −4/+3 px, then rest); the ink
ring 0.4 s expo.out. No bounce, elastic or back ease. Border and word use a deeper shade of the accent
(`color-mix` 72% accent with ink) on a paper fill, so the ink reads on any footage and passes 3:1.

## Example

```json
{"kind": "stamp", "at": 21.4, "text": "Shipped", "sub": "Live today"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview stamp [--start 19]`.

## Justyn reference and how ours differs

From his "3 styles" reel notes: a stamp badge thumped onto the frame. We take the device only. His lands with an
overshoot; ours is the brief the creator's kit allows (scale down on expo.out plus a 2-frame jitter), in the creator's accent and
Inter on paper, with words written per video.
