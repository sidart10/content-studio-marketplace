# comment-ask

An Instagram-style comment bar rises into the headroom: a round accent avatar with an initial, "Add a comment…" and a
dimmed Post button. The keyword or question types in, Post lights up and presses, the field empties and the comment
rises into a thread above the bar; then a reply bubble from the creator (an ink avatar with his initial) appears under it.
With `drop: true` the keyword first falls in as giant letters above the bar, then the bar types it and the letters
lift away as it posts.

Module: `tools/editing/editorial/th_effects/ui_apps.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

The spoken ask at the end of a Short, shown as the real action: a comment keyword for a resource (bofu,
write-short-script rule 20, comment-resource) or the comment question tied to the thesis (tofu). The creator's ask rules
apply: one ask, last, after the thesis; never "link in bio" on an original Short; the reply must be true (only promise
a DM if one is really sent). Use `drop` when the keyword is the whole beat; leave it off for a question.

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `text` | required | The keyword or question typed into the bar, 1 to 28 characters (10 with `drop`) |
| `drop` | `false` | The keyword falls in as giant Inter 900 letters above the bar first. On a lean-in line (head top above the letters) they sit on a paper slab over the hair, like `giant` |
| `reply` | none | The creator's reply bubble, 30 characters max. No reply, no bubble |
| `from` | `"the creator"` | The reply's name; its first letter is the reply avatar |
| `initial` | `"Y"` | The commenter's avatar letter (the viewer, "you"). Avatars are plain circles with an initial, never a photo of the creator |
| `placeholder` | `"Add a comment…"` | The empty field's text |
| `speed` | `0.06` | Seconds per typed character |
| `type_at`, `post_at`, `reply_at` | derived | Cue the typing, the Post press and the reply to spoken words; by default typing starts 0.35 s after the cue (after the drop with `drop`), Post 0.3 s after the last character and the reply 0.55 s after Post |
| `y` | from the head band | Block top; leave unset |

No `label`: the keyword is the message (lint rejects one). Size: 888 × 272 px (thread 168 px over a 104 px bar),
centred; top = max(`ctx.safe_top`, head band − 282). Timing: bar 0.35 s expo.out, letters power3.out staggered
0.05 s (they fall in from the top edge of their own mask, so no letter ever starts above the safe box), the posted comment 0.38 s expo.out, the reply 0.35 s expo.out; a hold over 2.5 s after the reply drifts.

## Example

```json
{"kind": "comment-ask", "at": 41.2, "text": "MEMORY", "drop": true, "reply": "On its way to your DMs"}
```

Preview: `python3 -m tools.editing.editorial.effect_preview comment-ask [--start 19]`.

## Justyn reference and how ours differs

His comment CTA and comment drop (`raw/effects-reel/17-comment-cta.jpg`, `18-comment-drop.jpg`, catalogue #17 and
#18): a white bar with a grey person silhouette types "EDIT" and gets a "Sent. Check your DMs." reply; in the drop
version the keyword lands as giant letters above an empty "Add a comment… Post" field.

We take the device only. One kind covers both of his (`drop` switches the giant letters on). Ours is the creator's paper,
ink and accent in Inter: an accent initial for the viewer and an ink initial for the creator instead of a silhouette, his
words never (the reply is ours to write per video), and the posted comment and reply build a short thread above the
bar so the viewer sees the whole exchange. His letters bounce in; ours land with power3.out.

## Two different asks (2026-10-19 rebuild)

The creator: the comment CTA and the comment drop looked the same; they should not. Reference: the CTA types the keyword
into the bar, posts, the bar becomes the posted comment (handle, "now", heart), a reply bubble types "Sent. Check
your DMs." and the heart fills. The drop shows an empty bar while giant keyword letters land above it, then the
letters fall into the field and become the typed text before it posts. Ours now follows both: `drop: false` (CTA
with `reply`) and `drop: true` (letters fall into the field; keyword of 8 characters or fewer).
