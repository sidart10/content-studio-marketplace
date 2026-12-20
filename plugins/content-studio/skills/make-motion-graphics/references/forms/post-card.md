# Post card

A real post, comment or article brought on screen as itself: an X post, a YouTube comment, a headline from the page.

- **Status:** `recipe-only`. The editorial grammar lists "tweet or post card" as a form to build; page zooms of real
  articles are built inside editorial Shorts (`page-zoom`).
- **Renderer:** HyperFrames.
- **Default style:** `editorial-v1-9x16`. In a sketchnote Short, real screenshots are taped onto the page by
  `design-explainer-motion` (the taped-screenshot form).
- **Placement:** full-frame, an overlay over footage, or a sub-composition in an editorial Short.

## Viewer jobs

- **Prove:** someone really said this, here, on this date.
- **Source:** where the claim comes from, with the source visible.

## Variants

| Variant | Material |
|---|---|
| `x-post` (default) | an X post: avatar, name, handle, text, date, optional metrics |
| `comment` | a YouTube or Reddit comment |
| `article` | a headline and first lines from the real page, zoomed to the line |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - block `x-post`: animated X post card with metrics; fill it from the real post.
  - block `yt-comment-card`: comments typing on over footage, avatar pop, likes row.
  - block `reddit-post`: a Reddit post card with votes and comments.
  - component `testimonial-proof-card`: a quote revealed per line through a soft mask (pacing reference for long text).
  - component `ui-focus-zoom`: zoom to the key line of a captured page and hold (`article`).
- Avoid: blocks `instagram-follow`, `tiktok-follow` and component `x-follow-card` (calls to action, not proof),
  block `news-ticker`.
- Read: `~/.claude/skills/motion-graphics/categories/tweet/module.md` and `.../webpage/module.md` (frozen local
  avatar and media, never a remote URL; stop on a blocked capture).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| The post or page | `tools/assets/broll/capture_page.py` (capture with its URL and date), or the creator's screenshot | Real captures only; the card is rebuilt from the captured text, character for character |
| Avatar, media | frozen from the capture into the build's assets | never fetched at render |
| Metrics | the capture, with its capture date | numbers as captured; no rounding up |
| Highlight rectangles | `tools/editing/editorial/find_text_boxes.py` | never estimated |
| Rights | provenance and usage basis recorded by `gather-broll` | credit line on screen |

## Beats

The card enters already moving (`expo.out`, 0.3 to 0.42 s, rise 30 to 80 px); the text is on the card when it arrives
(type-on only when the typing is the point); the key phrase highlights on its spoken word; metrics count up only if
they matter, never overshooting. Exit with the pack's lift-out.

## Camera

A slow push in on the card (editorial `push_in`, up to 1.08 to 1.14) or a zoom to the key line, then a hold that drifts.

## Sound

One soft hit as the card lands, 9 to 14 dB under the voice.

## Default assertions (until `assets/forms/post-card/` exists)

- L2: the card's text matches the capture exactly (L0 compares `copy[]` with the capture); the source credit is on
  screen in the header band; label text at least 64 px on 9:16; nothing covers the card's text.
- L3: the card `appearsBy` 0.45 s; the highlight `landsOnCue` within 0.1 s; metrics `noOvershoot`; `keepsMoving` with
  `maxStaticSec` 3.0 (editorial bans static holds over 3 s).

## Knobs the creator may tweak

Which post, which line is highlighted, metrics on or off, card scale, light or dark theme as captured.

## Approved examples

- Page zooms of real posts and essays inside `VID-YYYY-MM-example / editorial-short` (Anthropic's essay,
  OpenAI's post, rebuilt verbatim when the page rendered client-side; v4, "This is good.").
- Taped screenshots in a sketchnote Reel: `VID-YYYY-MM-example / b4` (styleframe B, 2026-10-17:
  "I think B looks the best. I think B looks the cleanest."); sketchnote stays with `design-explainer-motion`.

## Rejects (the creator's words)

- Memory video, on `v16-system-prompts` (logged in the graphics bank 2026-10-12): "Even the GitHub repo screenshot that you have, I feel like you
  are putting it on top of some other image. There's this weird line that is there."
- 2026-10-11, memory video side cards: "u can cover the whole screen, dont have to just be on the side like that, it
  doesnt look as nice".
- Banned list: placeholder cards and stock UI kits.

## Current tools

- `tools/assets/broll/capture_page.py` (captures), `tools/editing/editorial/find_text_boxes.py` (OCR),
  `tools/editing/editorial/build_composition.py` `page-zoom` (inside a whole Short).
