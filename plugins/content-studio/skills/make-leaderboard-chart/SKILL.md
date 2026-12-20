---
name: make-leaderboard-chart
description: "Make one of the creator's measured-leaderboard posts (Paweł Huryn's 'subscription vs API' format: 6-10 ranked rows, each a logo, a name, a bar, a range whisker, one big number and a one-line footnote, in the house look) on a fresh topic, end to end: pick a measure nobody has charted for the current lineup, read every value from one named, dated source, render it with render_explainer's leaderboard module, check fit, draft the X and LinkedIn text and hand the creator the image. Use when the creator asks for a leaderboard, a ranked bar chart post, 'which AI is best/worst at X', 'rank the models/plans/tools by X', or new topics for this format. Not for 2x2 scatter posts (make-quadrant-chart), Bad / Better / Best prompt posts (make-bad-better-best), carousels (make-carousel), one-page explainers with several modules (render_explainer directly), motion-graphic charts in videos (make-motion-graphics), or posting (publish-video, only on the creator's send it)."
---

# Make leaderboard chart

Run tool commands from the checkout root. `references/` paths are relative to this skill.

Status: **approved** 2026-11-30 on its first topic, "When AI doesn't know the answer, how often does it make one up?" (AA-Omniscience hallucination rate, 10 models): the creator, "awesome continue".

One format, one look, one renderer. What makes it worth posting is a number people didn't know about tools they use, read honestly.

## Steps

1. **Pick a fresh topic.** Read `references/topic-bank.md` (the test, the candidates, the ones that failed and why). For each candidate, check the numbers can be read today from a published source (not estimated from plan pages or messages) and search X and the web for an existing chart of the same measure on the current lineup (the in-app browser on X search when it is signed in, `social_research`, web search on x.com). Bring the creator up to 3 topic cards (title as it would appear, the measure and its source, 6 example rows with values, the surprise, the freshness result) and let him pick. Never build a topic he hasn't picked. Record candidates and results in the bank.
2. **Research the rows.** Hand `references/research-brief.md` to a `content-researcher` subagent (model: opus), or read the source yourself when it's one table. One source and one definition for every row; the value, the whisker and the footnote each say what they are. The brief lands in `<banks>/research/creator-studies/2026-11-carousels/one-pagers/examples/`.
3. **Re-read the numbers yourself** from the live source on build day (benchmarks re-score), and write down anything that moved.
4. **Register and build.** `idea_bank add` + `decide --verdict make --sid-said "<his words>"`, then `standalone_post new <idea> --sid-said "<his words>" --format x-post linkedin-post`. Write the spec as `images/leaderboard.json` in the post folder (`"layout":"chart"`, one `leaderboard` module; rows ranked, `display` rounded to whole numbers, `low`/`high` only where a real range exists, a logo from the logo kit, a short note per row, `highlight` on the one row that carries the story). Render: `python3 -m tools.writing.posts.render_explainer <spec> --out <scratch> --as onepager`, copy `onepager/png/onepager-01.png` to `images/final/<slug>.png`.
5. **Check before the creator sees it.** Open the PNG. The dek and the source fit on one line each; no note touches its bar; every logo means its row (add the maker in the note when the model name alone won't: "Meta · …"); the title asks a question the measure answers, never a stronger one (`references/look-and-rules.md`, "Wording traps"). Fit problems are fixed by cutting words or rows, never by shrinking type.
6. **Write the post text** (`write-social-posts` rules): X lowercase with acronyms in capitals, a claim-led first line with the surprise, under ~40 words; LinkedIn says what the measure is, what stood out (3-4 lines with numbers), how to read the bar and whisker, and that it's one source. Fill `post.yaml` (point, stage, claims with every number, three hooks each). Run `social-humanize` (`tools.writing.clean_text`, `tools.writing.check_text`) and `python3 tools/writing/posts/validate_post.py <post folder>` until no FAIL, then `standalone_post export`.
7. **Show the creator** the image (embed the PNG), what was re-checked, the freshness result, the caveats and both drafts. His notes go into `references/look-and-rules.md` ("the creator's notes") the same turn, plus the memory note `one-page-explainers.md` and `python3 -m tools.analytics.learnings fold`.
8. **On post day** re-read the numbers once more; if any moved, re-render before sending.

## Gates

- Nothing is posted, scheduled or sent without the creator's "send it"; posts go out through `publish-video` (`tools.posting.post_content`).
- No paid data, subscriptions or measurement runs without the creator's OK on the cost.
- No estimated values. A row without a published number is left out; a whisker without a published range is left off.
- Logos only from the logo kit (`<banks>/third-party-logos/<slug>/<slug>-white.png`).
