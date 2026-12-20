---
name: make-bad-better-best
description: "Make one of the creator's Bad / Better / Best prompt posts (Ruben Hassid's prompting-guide format: three chat boxes stacked, a bad prompt people really write, a better one with the change highlighted, a best one to copy, in the house look) from a fresh official prompting guide, end to end: pick a vendor guide nobody has boiled down yet, quote every line the boxes rest on, write the three prompts in our words, render them with render_explainer's ladder module, check fit, draft the X and LinkedIn text and hand the creator the image. Use when the creator asks for a bad/better/best post, a 'how to prompt <model>' image, a prompting-guide post, a prompt template image, or new topics for this format. Not for ranked bar charts (make-leaderboard-chart), 2x2 scatter posts (make-quadrant-chart), carousels (make-carousel), text-only posts (write-social-posts), or posting (publish-video, only on the creator's send it)."
---

# Make bad / better / best

Run tool commands from the checkout root. `references/` paths are relative to this skill.

Status: **approved** 2026-12-02 on its first topic, "How to prompt GPT-6.2, from OpenAI's own guides" (OpenAI's "Using GPT-6.2" and "Prompting GPT-6.2 in Codex"; the gold highlight on "When I review it, I'll check:"): the creator, "yes lets do it".

One format, one look, one renderer. What makes it worth posting is one change the vendor's own guide asks for that most people's prompts miss, shown in a prompt people can copy.

## Steps

1. **Pick a fresh topic.** Read `references/topic-bank.md` (the test, the candidates, the ones that failed and why). A topic is an official prompting guide (model maker or tool maker) for a model or feature people use, ideally under 3 weeks old. Search X and the web for an existing Bad / Better / Best or template image of the same guide (the in-app browser on X search when signed in, `social_research`, web search on x.com and linkedin.com, the latest posts of Ruben Hassid and Paweł Huryn). Bring the creator up to 3 topic cards (title as it would appear, the guide and its date, the one change the Better box highlights, the freshness result, the overlap with Ruben's posts) and let him pick. Never build a topic he hasn't picked. Record candidates and results in the bank.
2. **Research the guide.** Hand `references/research-brief.md` to a `content-researcher` subagent (model: opus), or read the guide yourself when it's one page. Every line in the Better and Best boxes rests on a verbatim quote with its URL and read date. The brief lands in `<banks>/research/creator-studies/2026-11-carousels/one-pagers/examples/`.
3. **Re-read the guide yourself** on build day (vendor pages change without a date) and write down anything that moved.
4. **Register and build.** `idea_bank add` + `decide --verdict make --sid-said "<his words>"`, then `standalone_post new <idea> --sid-said "<his words>" --format x-post linkedin-post`. Write the spec as `images/ladder.json` in the post folder (`"layout":"chart"`, one `ladder` module of three steps; `**phrase**` marks what changed, `[placeholder]` marks what the reader fills in; the model name in `picker`). Render: `python3 -m tools.writing.posts.render_explainer <spec> --out <scratch> --as onepager`, copy `onepager/png/onepager-01.png` to `images/final/<slug>.png`.
5. **Check before the creator sees it.** Open the PNG (copy it to a new name first; the Read tool caches images by path). Nothing overlaps the dek; the boxes fill the page without a big gap; the type is readable on a phone; one highlight per box at most and the gold one is the change the post is about; the source line fits one line and ends "Prompts in our words." Fit problems are fixed by cutting words, never by shrinking type (`references/look-and-rules.md`).
6. **Write the post text** (`write-social-posts` rules): X lowercase with acronyms and model names' capitals kept, a claim-led first line with the vendor's surprising advice, under ~40 words; LinkedIn says which guides, the one change and the vendor's own example, the rest of the template in plain lines, and that these are the vendor's recommendations, not test results. Fill `post.yaml` (point, stage, claims with every quote's source, three hooks each). Run `social-humanize` (`tools.writing.clean_text`, `tools.writing.check_text`) and `python3 tools/writing/posts/validate_post.py <post folder>` until no FAIL, then `standalone_post export`.
7. **Show the creator** the image (embed the PNG), what was re-read, the freshness result, the caveats and both drafts. His notes go into `references/look-and-rules.md` ("the creator's notes") the same turn, plus the memory note `one-page-explainers.md` and `python3 -m tools.analytics.learnings fold`.
8. **On post day** re-read the guide once more and re-check for a new image of the same guide; if a line moved, fix the box and re-render before sending.

## Gates

- Nothing is posted, scheduled or sent without the creator's "send it"; posts go out through `publish-video` (`tools.posting.post_content`).
- Only official guides from the model or tool maker. A blog's or creator's tips are not a source.
- No line in Better or Best without a quoted source line behind it. The wording is ours and the source line says so; never present it as the vendor's template.
- Vendor advice is not a measurement: never say a prompt "scores", "performs" or "works X% better" unless the guide publishes the number.
- Don't copy Ruben's prompts or a topic he has already done; our box must differ in its highlighted change.
