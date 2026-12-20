# shell

The app around the model. Rebuilt on 2026-10-19 from the creator's sampler note N009 ("put me in a phone and then have this
thing happening above it"): the creator sits small in a phone at the bottom of the frame on paper (`frames.phone_parts`, a
synced copy of the take, so no matte can show through him), and the stage above holds the chip, the app window drawing
round it and the tag. Captions step out while he is small; he grows back over a 0.9 s sine ease. The first version
shrank the bare take and showed grey backdrop bands going in and out.

 the creator steps down to the bottom of the frame on paper (the take and cut-out scale to 0.76 with
their lower edge kept on the frame's), and the top half becomes the stage: an ink chip labelled "AI model" appears, an
app window draws itself round it (the outline first, then the page and the title bar with its app label), and a tag
("= harness") lands on the closing word. Then the stage lifts out and he grows back to full frame over 0.9 s.

Module: `tools/editing/editorial/th_effects/panels.py`. Status: built 2026-10-19 after the creator's sampler v02 note;
waiting on the creator's watch.

## When to use

"The app around the AI model", the harness versus the model, any line about what wraps the model. Built because no
kind illustrated that line (the creator, sampler v02 N007: "the app around the AI model, I think, should have a graphic
there"). Once per Short. Use it only when the line is about the model and its wrapper; the effect says what the line
says (README rule 0b).

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Steps down at `at`; grows back over 0.9 s from max(at + 1.3, out − 0.95). Needs 2.2 s or more (step down, chip, window, tag, step back) |
| `core` | `"AI model"` | The chip's label, 16 characters at most |
| `app` | `"the app"` | The title-bar label, 18 characters at most |
| `tag` | none | The tag that lands last, 16 characters at most |
| `core_at` | at + 0.35 | When the chip appears |
| `app_at` | core_at + 0.45 | When the window starts drawing (put it on "the app around") |
| `tag_at` | app_at + 0.85 | When the tag lands |
| `scale` | `0.76` | The creator's size while he is low |

No `label` (lint rejects one). How it works: a `NEEDS_CUT`, `BACKDROP` and `RESTAGE` kind, so the builder mounts the
cut-out and a backdrop, and auto punch-ins skip the line. The paper fill has a head-shaped hole (`_head.face_hole`)
feathered at the shoulders, with side strips, so the take's own face and shoulders show where the matte drops them.
Captions step out while the creator is low and come back 0.6 s after he starts growing back (the green-screen rule: no
captions on his face).

## Example

```json
{"kind": "shell", "at": 31.2, "out": 34.6, "core": "AI model", "app": "the app", "tag": "= harness"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview shell [--start 19]`.

## Reference and how ours differs

Ours, not from a reference creator: it answers the creator's sampler v02 note. It reuses the green-screen step-down and the
window-reveal app window in the editorial kit (ink chip, paper window, one accent on the tag).
