# Concept spec (input to tools/thumbnails/composition/make_thumbnail.py)

One YAML file per thumbnail idea, saved at `thumbnail-studio/videos/<VID>/concepts/<concept>.yaml`. Paths are absolute or relative to the studio root. Working examples are the three Claude-memory concepts in `videos/VID-YYYY-MM-example/concepts/`.

```yaml
concept: youre-not-special          # kebab-case; renders become youre-not-special-v1.png, -v2 ...
video: VID-YYYY-MM-example
slot: B                             # optional Test & Compare slot
idea: An army of identical robot clones. You're not special to your AI.
template: crowd-metaphor            # id from assets/thumbnail-templates.yaml
colours:                            # the pair, 120-180 degrees apart (references/colour-theory.md); or {none: "<why>"}
  field: deep navy                  # large area: background, set, light
  pop: warm orange                  # small area: hero object, caption accent, rim light
  why: "orange clones (copies) against the navy of the one real you"
title: ""                           # paired title; the creator picks titles (empty = check warns)
title_proof: ""                     # where the video backs the title up
claims:                             # every visible word must appear here with its proof
  - text: "YOU'RE NOT SPECIAL"
    proof: "script.md:115 'The same model ... same for everyone.'"
plate_text: []                      # words baked into the image: a prop or plate (e.g. a chat screen), and for a generated (baked) thumbnail the exact headline the model wrote. Required when subject.baked is true and there are no text layers (or no_text_ok: true); check_thumbnail OCRs it. Also needs claims
honesty_signoff: ""                 # only with the creator's words, for accusation-style wording
no_sid_face_ok: false               # true only if a detected face is not the creator (e.g. a photo of someone else, with rights)
background: "#000"
plate:
  image: props/clones-1280.png
  size: [1280, 720]                 # optional resize of the plate
  offset: [0, 0]                    # optional placement
  darken: [880, 20, 1290, 760]      # optional ellipse darkened behind the creator
  darken_strength: 0.8
subject:                            # omit when the creator isn't in the thumbnail
  source: likeness/compositing/02391-cheeks-black-eyes-wide-4x.png   # must resolve to a ledger "yes"
  mode: matte                       # lighten (dark plate behind him) | matte (busy plate)
  scale: 1.05                       # the creator's image height as a multiple of 720
  src_x: 0.488                      # horizontal centre in the source (0-1)
  dst_x: 913                        # where that centre lands on the 1280 canvas
  top: -0.01                        # crop from the top, as a share of his height
  baked: false                      # true = plate already contains the creator (legacy plates); source is still required
layers:                             # drawn in order, on top of plate + the creator
  - {type: shade, side: left, strength: 0.9, stop: 52}
  - {type: text, text: "YOU'RE NOT\n[SPECIAL]", x: 56, y: 170, size: 128, accent: "#A8E6FF"}
  - {type: text, role: detail, style: sub, text: "(to your AI)", x: 62, y: 440, size: 40, color: "#c9d6e6", shadow: false}
  - {type: logo, slug: openai, variant: white, x: 878, y: 438, w: 118, rotate: -6, opacity: 0.88, blend: soft-light}
  - {type: chip, role: detail, text: "you.md", x: 388, y: 522, size: 28}
  - {type: image, src: props/sticky.png, x: 40, y: 400, w: 260, rotate: 4}
  - {type: bubble, text: "Sorry… who are you?", x: 80, y: 120, size: 40, bg: "#fff", color: "#111"}
```

## Generated thumbnails (the default since 2026-10-12)
When the whole image came from `tools/thumbnails/generation/make_presenter_edit.py` (the default `styled` then `rebuild`, or a `variant`) and the creator rated it "yes", the image is both plate and subject:

```yaml
plate: {image: <presenter-edits>/2026-10-12/paper-big-02183-gpt25-1.png, size: [1280, 720]}
subject: {source: <presenter-edits>/2026-10-12/paper-big-02183-gpt25-1.png, baked: true}
claims:
  - text: "FROM CHATBOT TO AGENT"      # must match the caption exactly, glyphs included
    proof: "script-working-draft.md:41"
layers:
  - {type: text, text: "FROM CHATBOT\nTO [AGENT]", x: 470, y: 22, size: 84, color: "#1A1A1A", accent: "#9E0B22", shadow: false}
```
Logos and objects are already in the generated image, so a baked spec usually has only the caption layer. Caption rules: `prompt-guide.md`.

## Layers
| type | What it draws | Key fields |
|---|---|---|
| `text` | Headline (Impact, uppercase) or `style: sub` (Inter) | `text` (`\n` = new line, `[word]` = accent colour), `size`, `color`, `accent`, `shadow` |
| `chip` | White monospace label, e.g. a file name | `text`, `size` |
| `bubble` | Rounded chat bubble | `text`, `bg`, `color`, `size` |
| `logo` | A mark from the logo kit (`logos/`) | `slug`, `variant` (color, white, black, tile, wordmark-white, wordmark-black), `w`, `rotate`, `opacity`, `blend` |
| `image` | A prop or cutout | `src`, `w`, `rotate`, `opacity`, `blend` |
| `shade` | Gradient for text legibility | `side` (left, right, top, bottom), `strength`, `stop` (%) |

Mark small labels `role: detail`. They don't count toward the word limit, and their phone-size check warns instead of failing.

## What a run writes
- `renders/<concept>-v<N>.png`: the thumbnail
- `renders/<concept>-v<N>.html`: the exact layout, so it can be reopened and tweaked
- `renders/<concept>-v<N>.checks.json`: results from `review-video-thumbnails`
- `renders/.layers/`: helper images for the checks (plate only, the creator's matte, text mask, overlay mask)
- a `render` event in `history.jsonl`

Use `--scratch /tmp/dir` for experiments that shouldn't enter history.
