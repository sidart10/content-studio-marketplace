---
name: write-social-posts
description: Write standalone written posts not cut from a video (X post, X long post, X thread, X Article, LinkedIn post, carousel or quote card), from an idea, month-plan slot, card line or take. Picks the format from the format guides, drafts in short punchy lines in the creator's voice first, records the point, sourced claims and hook alternates, runs the per-format validator, renders carousels and cards, and puts the week's drafts on one review page. Use when asked to write, draft or fill posts, threads, Articles, carousels or quote cards, "this week's posts" or "turn this idea into a post". Not for a locked video's social package or Short cover (social-derivatives), scripts (write-short-script, write-video-script), planning (plan-content-month), replies, comments or DMs (social-reply, social-comment, social-dm), cleaning captions (social-humanize) or posting (publish-video).
---

# Write Social Posts

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Turn one idea into one or more written posts that sound like the creator, carry something with stakes, and pass the checks his format guides set, then hand the week's drafts to him in one batch. Nothing posts from here.

Why this skill exists: the creator's written formats each have their own hooks, shape and length, and he only trusts rules that came from evidence (his own posts and outside writers, scored against each account's median). Those rules live in the format guides; this skill applies them the same way every time and checks the result.

## What the creator picks (blind rankings, 2026-10-18)

The creator ranked this skill's drafts blind against plain drafts (with the format guides, no skill), twice. The plain drafts won 9 pairs to 4. They were written straight through, in first person, whereas planned drafts read stiffer. So the writing step is **draft first, check after**. The winning reasons — "stays on the idea, shows the real thing, clearer opening, less forced story" — define what the draft has to do:

1. **Argue the idea's own point.** The post says what the idea's title and angle say. Don't slide to a neighbouring point because it's easier to evidence ("agent builders forgot software engineering" lost when it became "missing checks").
2. **Open on that point, in the creator's voice.** The first line carries the point, usually first person and concrete ("The fixes that made my agents reliable weren't better prompts"), not a generic third-person slogan. An anecdote opens only when the result is the point.
3. **Show the real thing.** One real artifact in every post: the command, the code, the file line, the actual error or refusal message, the setting the reader will see. A code example on every carousel slide won; quoting the script's real refusal won.
4. **Don't bend the point to fit a story.** Use the creator's example only when it shows exactly this point; a plain example the reader can check beats his story stretched to fit.
5. **Explain the thing as the reader meets it.** The agent's tools, the app's setting, the button, not the plumbing under it. Write for someone who has never seen the creator's setup: avoid internal names ("checks", "the script", "gate", phase names like `script_locked`, file or tool names), use everyday words for what they do ("some stages need my sign-off"), and describe what happens without announcing jargon labels.
6. **The creator's own setup only from a record.** His setup, habits or experience appear only when a record says so (his words in a memory note, a manifest, a script he recorded); never inferred from how the workspace is built. No record: ask him or leave it out.
   **And not only his content studio** (batch notes, 2026-10-21: "you have to stop quoting only AI content work. I do so many different things ... If you want to get to know all the other things I do, you can just ask me"). His video pipeline is at most one example per weekly batch. Before a batch, check `VOICE.md` "Point of view on AI" and the other work on record; when a post's best example isn't there, ask him in the batch instead of reaching for the studio again.

7. **Full content, short punchy lines, by default** (first real batch, 2026-10-18: "They are really long texts", "one sentence length is too long"; a cut-down redo lost the content, then "Full content, short punchy lines, like that S7. Redo the batch that way and fix the rule."). Keep every example, number and the real artifact; write each sentence short (about 12 words, none over 20), one or two per paragraph, each adding a fact, number or turn. Long explaining sentences read like a script. A thread only when he asks or an approved plan slot says x-thread (that slot is his ask); otherwise it becomes an X long post. His models: "OpenAI's own AI agents hacked Hugging Face this summer. They built a secret group chat to do it. And they got zero points for it." and "I've talked to Claude every day for 3 years. ... One page. Not even full." Not every post needs it: "that is not a necessity for every single thing. It's for some things." A personal story, a nuanced explanation or an Article can use longer sentences; say why in the batch. The validator warns on a sentence over 20 words.

From now on the creator's weekly batch reviews are the test: record each verdict with his words (step 7) and fold what he corrects back into this section.

## Read first

1. `studio-plugin/references/post-formats/README.md`: the 14 rules every format shares, the stage table, the posting routes. Then the guide for each format you write (`x-post.md`, `x-long-post.md`, `x-thread.md`, `x-article.md`, `linkedin-post.md`, `carousel.md`, `quote-card.md`). The guides are approved (the creator, 2026-10-18); where this file and a guide disagree, the guide wins.
2. `studio-plugin/references/hook-principles.md` §1-6 and §10 "Written hooks".
3. `<brand>/VOICE.md` (words) and `audience-profile.md` (who it's for, pillars, stages).
4. `studio-plugin/skills/social-derivatives/references/ai-tells.md`.

## Inputs

- **An idea:** `python3 -m tools.research.ideas.idea_bank show <idea>`. Its `angle`, `evidence` (with source URLs), `asks` (the audience's words), `notes`, `pillar`, `stage` and the creator's words in `decisions` are the source material. Only an idea creator marked `make` or `shortlisted` becomes a post.
- **A calendar slot:** a slot in a month plan the creator approved (`<banks>/content-calendar/plans/YYYY-MM-plan.json`) carries the date, platform, stage, hook theme and ask already chosen. Keep them unless the guide says the format doesn't fit, and then say so.
- **A topic the creator names with no idea behind it:** add it first (`python3 -m tools.research.ideas.idea_bank add "<title>" --angle "..." --source sid --format x-post|linkedin-post`), then `decide` only with his words.

## Workflow

### 1. Pick the format

Use the format the creator names or the approved plan slot's format (an x-thread slot is his ask for a thread). Otherwise a would-be thread becomes an X long post (rule 7 above). Beyond that, pick from the guides' "when to pick it" tables and the idea's stage, and say why in one line with the guide's evidence. The short version:

| The idea is... | Format | Stage |
|---|---|---|
| one flat claim, one reframe of a jargon word, or one real screenshot with a take | X post | TOFU |
| a result or story that needs its numbers, steps or twist | X long post (the default on X) | TOFU/MOFU |
| a complete post 1 plus 2-4 genuine extras (the prompt, the link, the proof) | X thread (rarely; post 2 keeps 15% of readers) | TOFU/MOFU |
| a build report or a claim that needs 1,000+ words and will be saved | X Article | MOFU |
| a personal result or lesson told in full, first person | LinkedIn post | TOFU/MOFU |
| a complete saveable resource, one checkable trick slide by slide, or a photo set | carousel (Instagram + LinkedIn document) | MOFU/BOFU |
| proof (a real screenshot) or one line worth keeping, never the caption repeated | quote card | TOFU |

One idea can go out as several pieces (an X long post and a LinkedIn post), one per platform. Don't make a carousel because the idea had sections; the creator's carousels so far run at 0.28x his median (carousel.md). A launch relay or a video plug is the floor on every platform; give it a number or stakes for the reader, or don't post it.

### 2. Open the post

```
python3 -m tools.writing.posts.standalone_post new <idea> --sid-said "<his words>" \
    [--format x-long-post linkedin-post] [--slot <banks>/content-calendar/plans/2026-10-plan.json:S7]
```

It creates `<projects>/standalone-posts/posts/<POST id>/post.yaml` with the pieces, pillar, stage and default ask, and links the idea. `set <POST> --platform x --format x-thread` changes a piece later.

### 3. Gather, briefly

Read the idea (angle, evidence, asks, notes, creator words), the format's guide and `VOICE.md`. For an X Article, run the wave check first (`x-article-guide.md`: top recent Articles in the niche via search) and record `wave_terms` on the piece; a field guide also records its `one_idea` and `article_type: field-guide`. Find the creator's take on record (`creator_said` (or legacy `sid_said`), notes, past posts on the topic); when there is none, ask 2-3 short questions, or in a batch mark the line `[creator's take?]`. Find the one real artifact the post will show (rule 3) and read it from the repo or the source page, so you can quote it. That's all the preparation: no claims table or hook list yet.

### 4. Write the draft first

Write the post straight through the way the creator would, in his first person, full content in short punchy lines (rule 7): the point in the first line, the real example, sentences that connect, the caveat beside the claim, the guide's shape and length for the format. Write it as a post, not as a fill-in of the guide's skeleton. Then reread it once against the six rules above and the AI-tells list, and fix what fails. Draft files sit beside `post.yaml`, one per platform, plain text with no frontmatter:

- `x.md`, `linkedin.md`: the post exactly as it will appear.
- **Thread:** posts separated by a line holding only `---`. Post 1 is complete on its own (claim plus the key number); no `1/` numbering.
- **Article:** `# Title` first, `## ` claim or question headings, a TLDR or "what you should actually do" close.
- **Carousel:** made by `make-carousel` (the creator, 2026-11-29), which picks the recipe, sources the pictures and renders it; this skill writes the captions. The older copy spec below is history: `carousel/slides.json` (cover claim, slide titles, a worked example on every point slide, up to 3 lines per slide counting that example, the close, alt text; see `assets/slides.example.json`) plus a caption draft per platform (`instagram.md`, `linkedin.md`). The words never mention the look.
- **Every post carries one image** (the creator, 2026-10-22, after a week of text-only posts: "none of these had like any posts, carousels, quote posts in them in any capacity?"). A text post (X post, X long post, LinkedIn post) gets one 4:5 image built from its own content: a sourced comparison as bars, the post's steps as a short checklist with a Mochi sticker icon per item (`<banks>/icon-kits/mochi-icons/png/`, list items as `{"text", "icon"}`; the creator picked stickers over numbers 2026-10-22), real app logos beside named products, or its one line, made with `tools.packaging.covers.poster` (`"canvas": "4x5"`, the cover looks) into `publish/social/<POST>/image/spec.json` and `out/frame-01.png`. Never a new claim, never the post's first line repeated word for word. A post that goes out with a real video (a demo, a side-by-side) needs no extra image: the video is its visual (the creator, 2026-10-22: "it was not needed to create an image because the video that we had sufficed"). On X the image means posting by hand (paste file) unless the direct X OAuth client with media upload is configured.
- **Quote card:** `card/card.json` (`text`, optional `key`, `alt`) plus a caption that says why it's true or where it came from, never the card's words again.
- **Links:** X goes in a self-reply (`reply:` in the piece), LinkedIn in the first comment (`first_comment:`, and the post says "link in the comments"), Instagram says "link in bio".
- **The ask** fits the stage (`ask:` in the piece): TOFU `thesis` (end on the point; the default) or `comment-question` only when readers can answer from their own week, never a follow line (`follow` is a Shorts ask; hook-principles §10); MOFU `thesis`, `long-video` or `comment-question`; BOFU `comment-resource` only when `resource:` names a real resource, otherwise it is MOFU. One ask.

### 5. Then the record

Only after the draft exists, fill `post.yaml` from it, so the creator can check the post quickly in the batch:

- `point:` the post's point in one sentence. If it isn't the idea's point, the draft drifted: fix the draft, not the sentence.
- `claims`: every fact the finished draft leans on, `{id, text, source, kind}` with `kind` `url` (a primary source), `idea-evidence` (the idea's evidence entry with its URL), `own-post` (his post and its numbers) or `sid` (his own experience, with the record in `source`). Check every "who shipped / invented / first" claim and every number at its source (README rule 7); a claim that doesn't hold comes out of the draft.
- `hook_options`: the draft's own first line as one option, plus two alternates with a different theme each (result, problem, belief, trend, question), each with its curiosity and identification line (HP§3, HP§10); `hook:` points at the draft's line unless an alternate is clearly better, and then the draft changes too. Never a group callout, never a hook the creator already posted.

### 6. Clean, check, export

1. `python3 -m tools.writing.clean_text <draft>` for invisible characters and stock words.
2. `python3 -m tools.writing.posts.standalone_post export <POST> --render`: writes the posting-clean bodies to `<project>/publish/social/<POST>/` (where `tools.posting.post_content` accepts them, with no frontmatter or comments) and renders carousels and cards with the default post style (`studio-plugin/references/post-styles/`, sketchnote for now). Render overflow means too many words: cut words, don't shrink the slide.
3. `python3 -m tools.writing.posts.validate_post <POST>`. Fix every FAIL. Keep the WARNs you decided to keep and tell the creator why in the batch.
4. Look at the rendered slides yourself (`contact-sheet.png`) before the creator does.

### 7. The weekly batch

The creator reviews posts once a week, not one by one.

```
python3 -m tools.writing.posts.post_batch page --week 2026-10-26 --out .state/review-pages/posts-2026-10-26.html
```

It shows every draft for the week in its platform's look (X, LinkedIn, Instagram with the carousel slides), the three hooks with the chosen one marked, the claims, the validator's warnings and how each piece goes out. Publish the built page as an artifact (review page kit) with `capabilities: {"db": {}, "user": {}}` and send the creator the link; republish later weeks to the same URL or a new one, but always with that declaration, or his picks stay in his browser only.

**Where his decisions land.** Each piece's verdict and note is written to the page's database, collection `decisions`, doc `<POST id>--<platform>` (fields `post`, `platform`, `format`, `draft_rev`, `verdict` approve|changes|drop|null, `note`, `updated_at`, and `earlier` for the note he left on a previous draft). A piece says "Saved" only after the write resolves, "Not saved — retrying" or "Not saved — copy below" otherwise; the browser keeps a backup and "Copy my decisions" stays as the fallback. After publishing, ask the creator to mark one piece first and read it back before he does the batch (review page kit rule 4).

**Reading them.** `ArtifactData` action `list`, collection `decisions`, `url` = the page. Save the result to a file and run `python3 -m tools.writing.posts.post_batch decisions --from <file>`: it sorts each doc into `record` (its `draft_rev` matches the draft on disk) and `earlier_draft_notes_only`. Only `record` verdicts count; a note on an earlier draft is context, never a verdict. Then record each verdict in his words:

- approved: `python3 -m tools.writing.posts.standalone_post status <POST> --platform x --status ready --sid-said "<his words>"` (it re-runs the validator and needs a fresh export);
- edits: make them in the draft, re-export, re-validate, show the change;
- dropped: `python3 -m tools.writing.posts.standalone_post set <POST> --platform x --drop`, and say so in the post's notes.

Never mark anything ready from a page click, an agent note or your own judgement.

### 8. Posting (publish-video, only on "send it")

`python3 -m tools.writing.posts.standalone_post plan <POST> --platform <p>` prints the exact `python3 -m tools.posting.post_content plan` command, or says why the piece goes out by hand. Posting itself is `publish-video`, only on the creator's explicit send it, then `python3 -m tools.writing.posts.standalone_post status ... --status posted --url <live url> --sid-said ...` after the live post is verified. Direct/API posting limits (stated plainly):

- **X threads, X images (cards, carousel slides) and X Articles:** `tools.posting.post_content` has no reply chaining, text-only transport tiers cannot attach images, and Articles have no API path. Use the direct X client (`tools.posting.platforms.x.client`) where supported, or generate a paste-ready file (`*.paste.txt`, `*.paste.md`) for manual posting and record the live link with `python3 -m tools.posting.releases record`.
- **X Articles:** preview with `python3 -m tools.writing.articles.article_preview <post dir> --out ...` (images in place) and hand the creator the posting kit (`--kit --cover <file>`: Copy buttons per block, upload spots). When approved to post in a signed-in browser, draft text with `tools.writing.articles.article_build` and let the creator upload the cover (`tools.writing.articles.article_cover`) and images. Full notes: `x-article-guide.md` "The post that carries it".
- **The link under a post** (X self-reply, LinkedIn first comment): `standalone_post export` writes the plan's `reply` or `first_comment` to `publish/social/<POST>/<platform>-reply.txt`, and Studio and `tools.posting.post_content --reply-file` send that file after the post. **A picture goes out only when the plan names it** (`image: {path: images/final/<file>, alt: ...}` on the platform, with the creator's pick recorded); a finished picture in `images/final/` that the plan doesn't name is shown in Studio as not attached. A single LinkedIn image goes through `python3 -m tools.posting.post_content --images <one png> --alt-text ...`.
- **Instagram carousels cap at 10 slides** in code (Instagram itself allows 20). Single Instagram images aren't in the script yet.
- X long posts and LinkedIn text posts go through `tools.posting.post_content` with the exported `.txt` body.
- **A post with a video** (a demo clip, a screen recording): promote the clip into the container project's `exports/master/` with `tools.posting.promote_master`, then `python3 -m tools.writing.posts.standalone_post set <POST> --platform <p> --video exports/master/<...>.mp4`. LinkedIn posts it through `python3 -m tools.posting.post_content --master`; on X, use the direct OAuth video client or a paste file posted by hand with the video attached, never text alone (README rule 11).

## What this piece can feed

After the piece passes its checks, propose (never make) what it can feed, one line each, in the weekly batch for the creator to pick. Name each by its plan type (`tools.planning.calendar.month_plan` OWNERS), so a pick becomes a slot as it is:
- `quote-card`: a strong line on a card (`post-formats/quote-card.md`; never the caption repeated);
- `ig-story` or `yt-community-post`: a poll or pointer planned for the day the piece goes out (`social-story` builds the frames from what actually went out);
- `carousel` only when the idea is a saveable step-by-step resource (`post-formats/carousel.md`), not because it has sections;
- `x-post`, `x-long-post` or `linkedin-post`: the same point on another platform, with that platform's own first line.

Record the proposals in `post.yaml` (`spin_offs: [{type, line_or_angle, why}]`, see `assets/post.example.yaml`); the batch page lists them under the post. The creator's picks become plan slots through `plan-content-month`. Drop the ones he passes on; never post a proposal.

## Draft history and the writing judge

Drafts are edited in place, so `export` and the batch page keep each revision's text at `posts/<POST>/_revs/<rev>.md` (git-ignored, never overwritten). When the creator approves a piece on rev Y after "changes" (or "drop") on rev X, `python3 -m tools.writing.posts.post_batch decisions` appends a `creator_pick` (or legacy `sid_pick`) (Y over X, his note as `creator_said` (or legacy `sid_said`)) to `posts/<POST>/critic.jsonl`. Those pairs calibrate the `writing-critic` subagent. After an edit to this skill or its format guides, and only on demand, `python3 -m tools.testing.writing_system.run_benchmark` compares drafts from the base and the edited skill, judged blind (README there; about 56 subagent runs). Its tally is a `python3 -m tools.analytics.learnings propose --source ab-result` line for the creator to decide. It never asks him to rank anything: his weekly batch stays the test.

## Output

For each post: `post.yaml` (format, pillar, stage, three hooks with the chosen one, ask, claims, route), one draft per platform, the copy spec and renders for carousels and cards, the exported bodies under `publish/social/<POST>/`, and a validator run with no FAIL. In chat: the format chosen and why, the recommended hook, the WARNs kept, anything marked for the creator to confirm, and the link to the batch page.

## Hard rules

- Nothing is posted, scheduled or sent from this skill. `ready` and `posted` are the creator's calls in his words.
- No hashtags, no em dashes, no callouts, no series templates ("Part 3 of 8", "follow for more"), no invented anecdotes, no knocking a product or a person.
- Every number and every "who shipped what" has a source in the claims list.
- Words and pictures stay separate: copy specs never carry colours, fonts or positions; a new look is a new file in `references/post-styles/`.
- Posts cut from a locked video belong to `social-derivatives` (the video's `publish/social/`), which reads the same format guides and can check its copy with `python3 -m tools.writing.posts.validate_post text`.

## Resources

- `tools.writing.posts.standalone_post`: the post home (`new`, `set`, `export`, `plan`, `status`, `list`).
- `tools.writing.posts.validate_post`: per-format checks from the guides; `text`, `slides` and `card` modes for any draft; `--self-test`.
- `tools.writing.posts.render_slides`: copy spec to slides or a card in a registry style; `--check-styles`, `--self-test`.
- `tools.writing.posts.render_code_card`: a code snippet as an image for carousels and X posts; lines over 72 characters are refused so it stays readable on a phone (`uv run tools/writing/posts/render_code_card.py <snippet.py> --out-dir <dir>` from the checkout root). X Articles have real code blocks (Insert > Code, `x-article-guide.md`), so code goes there as text.
- `tools.writing.posts.post_batch`: the weekly batch page and the week's list.
- `tools.writing.articles.article_preview`: an Article draft as a review-kit page with its images in place; `--kit` makes the posting kit.
- `tools.writing.articles.article_evidence`: the true story behind an Article, read-only: the creator's own typed words from session transcripts (Pacific dates), dated numbers from a project's memory.md, phase dates and live releases. Evidence for the creator to confirm, never copy.
- `tools.writing.articles.article_cover`: a free 1500x600 Article cover (headline plus one true image) in the profile identity read from DESIGN.md, rendered with Chrome headless.
- `tools.writing.articles.article_build` + `tools/writing/assets/x-article-builder.js`: the draft as paste segments plus page helpers, for building the Article in X's editor from the in-app browser (the loop is at the top of the .js file).
- `tools.writing.articles.article_scrub`: home paths, drives, emails, keys and private names (`.state/private-terms.txt`, git-ignored) in a draft or a folder; `--fix` for paths. `tools.writing.posts.validate_post` runs it on every draft (`PRIVATE` fails).
- `tools.writing.posts.app_shot`: capture one app window (crop, scale; `--people` keeps it out of git) for a post's screenshots. Only apps the creator allowed, test projects unless he says otherwise; it stops when the screen is locked.
- `tools.writing.articles.publish_resource`: a free resource as a public GitHub repo: stage, MIT licence, privacy scan, test, dry run by default; `--send-it` (the creator's explicit OK) creates, pushes and re-tests from a fresh clone.
- `tools.writing.articles.article_scorecard`: a live Article's checkpoints against the study (bookmarks per like, views per follower); the daily check runs it with `--write`.
- `assets/slides.example.json`, `assets/card.example.json`, `assets/post.example.yaml`.
- `studio-plugin/references/post-styles/`: the style registry (sketchnote is the default; the creator's new look is added there).
