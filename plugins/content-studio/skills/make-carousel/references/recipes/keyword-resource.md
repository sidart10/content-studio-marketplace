# Recipe: repo explainer with a comment keyword

Status: **approved** (the creator, 2026-11-29: "yes not bad"; a mild yes like same-frame, so watch how it performs).

Why it might work: a saveable how-to that ends on "comment a word and I'll DM you the link" (godofprompt and similar, 12-21x in the 2026-11 research). The only recipe that uses slide counters and "save this". Teardown recipe R9.

## Use for

A tool or repo with a live DM offer (`python3 -m tools.posting.platforms.instagram.comment_dm offers` shows it ACTIVE and approved, with its keyword). No live offer, no keyword carousel: use another recipe.

## Content, and where it comes from

| Need | Where it comes from |
|---|---|
| What it does and why it matters | the project's script, research and what people say about it (the repo README, issues, posts) |
| Screens | real screenshots: the repo page, the app or result running, the setup command; from the project's assets or captured fresh in the browser. Never mocked |
| Commands | exactly as the README gives them, in the `command` slide kind (mono card per step, `label` + `lines`, no from/when header) with the key part underlined; download file names are shown as file names, not as commands |
| The keyword and wording | the project's `publish/social/dm-offer.md`, word for word; the keyword is never changed here |

## Slide order (7-9)

1. **cover**: a real screen of the result plus one claim with a time or privacy stake ("Meeting notes that never leave your laptop"). A busy screenshot goes above the title with `"layout": "top"` instead of behind it; pick one that fills the top 820px.
2. **photo**: what it does, with a real screenshot (title "01 / What it does").
3-6. **photo** or **command**: one step per slide, the command or the screen, one line of why (titles "02 / ...").
7. **photo**: the result screen (the payoff; it sits on the slide before the close).
8. **close**: "Comment [KEYWORD] and I'll DM you the link." in the gold accent, plus "Save this for when you set it up."

The keyword is in capitals, exactly as in the offer, on the close and in the caption's first lines.

## Checks (on top of the shared ones)

- The DM offer is ACTIVE and approved before the carousel goes to the creator; its keyword matches word for word.
- Every command runs as written in the README today.
- No claim the README or a real run doesn't back.
- Posting it means attaching the new post to the offer (`set-up-dm-offer`), which waits for the creator's OK with the post.

Reference carousel: `<projects>/VID-YYYY-MM-example/publish/social/carousel-keyword/` (2026-11-29).

## The creator's notes

- 2026-11-29: approved as made ("yes not bad"). Re-check the README before each one: Yogurt's research was stale (Parakeet, ~3.9k stars).
