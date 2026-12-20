---
type: reference
description: Approved 2026-10-21, field guide added 2026-10-22. How the creator writes a setup-guide or field-guide X Article (an installer or how-to people follow or hand to their agent; or trending words tied into one idea with his own practice as proof) - when to pick it, the wave check, title, preview, skeleton, paste blocks, figures, sources, the close, and what not to copy. Each rule carries its evidence.
tags: [x-article, setup-guide, post-format, mofu]
updated: 2026-10-22
status: approved
approved: 2026-10-21. The creator, after the first guide went live ("Yes, please", approving the guide and its wiring). Field guide, wave check, summary cards, sources and save rate per view: the creator 2026-10-22 ("yes", after the @N01ennn study). validate_post.py applies these rules to any Article with `article_type: guide` on its piece, or a how-to/setup title with 2+ code blocks
---

# X Article: setup guide

A sub-type of the X Article ([x-article.md](x-article.md)). Everything there still applies unless this guide says otherwise, and so do the shared rules in [README.md](README.md).

Evidence tags are the README's, plus **G§n**, `<banks>/research/creator-studies/2026-10-x-guide-articles/analysis.md`, section n (1 the Article the creator sent, 2 numbers, 3 why they travel, 4 anatomy, 5 what not to copy, 6 for the creator, 7 the @N01ennn field guide).

## Job and when to pick it

The reader finishes with something working: a setup, a file, a prompt, a folder, a loop. They save it to do later or paste it into their agent.

- **The best saved and best travelled Article type:** 3.1 bookmarks per like against 1.8 for essays, and 19.9 views per follower against 3.5 (46 guides and 86 essays, all with 100+ likes). *G§2.*
- **A small account can break out with one:** Hawks0x had 13.9M views at 9.5k followers, monokern 3.2M at 6.2k, 0xjmori 472k at 2.2k. *G§2, G§1.* At the creator's size, judge it by bookmarks and follows.

| Pick it when | Stage |
|---|---|
| The creator runs a setup that works and the reader could rebuild it in an evening (his studio, a skill, a AGENTS.md, a review loop) | MOFU |
| A new tool or model just shipped and the creator has used it for real; the first good guide in a wave travels furthest *G§3* | MOFU (TOFU reach if it travels) |
| The setup is downloadable (a skill, a template repo) | BOFU: say where it is *(x-article.md close table)* |
| The creator hasn't built or run it himself | **don't**: write a long post or an essay instead *G§5, G§6* |

## The wave check (before writing, every guide)

Search the top AI Articles of the last 14 days (one X search, `url:x.com/i/article <term> min_faves:100`, under
a cent; or the in-app browser) and write down the words the wave is using in `wave_terms` on the piece. Lead the title
with the hot word when the piece really covers it, and say what only the creator can add (he runs the thing; most of the wave
describes it). The first good guide in a wave travels furthest, copies keep riding it for about two weeks; after that
write it anyway but expect less reach. *G§3, G§7.* The validator warns when `wave_terms` is empty or the title has none.

## Title

- **The hot word first** (2026-10-22): the model or tool people are searching this week opens the title ("Opus 5.5:
  ..."), then the outcome. Stack two or three trending terms only when the piece covers each (the @N01ennn title named
  Opus 5.5, motion design, harnesses and loops). *G§7.*
- **The outcome, the tool, and a completeness promise.** The pattern: "How to [outcome] with [tool] (full guide)", or "[Tool] + [tool]: [outcome] [Full Setup]". Completeness words, brackets, first person, "how to" and a named tool all sit higher in the winners (the strongest: completeness, 17.6 against 6.7 views per follower). *G§2.*
- **A cost-paid title works** when it's true: "I wasted 80 hours and $800 setting up OpenClaw - so you don't have to" (jordymaui 3.4M). *G§4.*
- **Every number in the title is the creator's own, measured, and in the body.** No "should be illegal", no income claims, no "X destroys Y". *G§5, README rules 6-7.*

## Opening (the ~170-character preview)

**The creator's rule first (2026-10-22):** when it's true, open on the underdog: what the creator had never done before and what the new model made possible, in his words, before what the tool does. "I think our article is not good, just because the first couple of lines should be underdog. I've never created motion graphics in my life, but now that Opus is out, I can recreate any motion graphics." The REM guide opened on the tool's function ("Give Claude a link and a timestamp") and got 49 views and no likes in its first hours. *CREATOR 2026-10-22.*

Otherwise pick one, then a one-line thesis: *G§4, G§1.*
1. **The cliché the reader saw this week:** "Most look like the same demo. Large text in the center. A gradient behind it." (0xwhrrari)
2. **The finished result first:** "Let me tell you what my setup does before I explain how to build it." (defileo)
3. **The cost the creator paid**, if he did.

Then **proof** (a number or screenshot from the creator's own run), **who it's for and the time box** ("one evening", "no coding needed", "skip to Step 3 if you already have Claude Code"), and one credibility line from his own setup. *G§4, x-article.md.*

## Skeleton

1. **Opening, thesis, proof, who and how long.** *G§4.*
2. **What you need first:** accounts, keys, machine and what each costs, before any step. *G§4 (jordymaui).*
3. **Numbered steps, 5-12, each one a heading** that is an instruction, ideally with the contrast in it ("Write a director's brief, not a vibe prompt"). Under each step: why it matters in 2-4 lines, one paste block, and what breaks without it. *G§1, G§4.* The validator's 5-16 band still fits (median 10). *G§2.*
4. **The mistakes section:** where the creator went wrong and what it cost. *G§4.*
5. **Honest limits:** one short section on what the setup doesn't do. *G§1, G§4 (rubenhassid "I promised honesty").*
6. **The payload:** everything in one copy block (the full prompt, the full file, a 3-5 line worksheet). Title it plainly: "The whole setup (copy this)". *G§4.*
7. **Close:** a one-line reframe, then one ask (bookmark it, or where the skill lives). *G§1.*

## Paste blocks

- **A guide has real code blocks; a how-to without them reaches less than half as far** (8.0 against 19.9 views per follower). The median guide has 9-10. *G§2.*
- What goes in them: install commands, prompts, whole files (AGENTS.md, a skill, a brief), the folder tree, checklists, before/after tables. *G§4.*
- **Every block is something the creator actually ran or uses, copied from his files,** with private paths, keys and names taken out. A template with [brackets] is fine when it's marked as one. *G§5, G§6, README rule 5.*
- **A screenshot for each click a beginner could miss.** Images of the creator follow the likeness ledger rule (AGENTS.md rule 10). *G§4.*

## Length and lines

- 1,500-3,500 words; the median guide is about 2,700. Write what the setup needs. *G§2.*
- **Short lines:** one sentence per paragraph, 6-15 words, with the detail in lists and blocks. This is README rule 13, and the winners write this way. *G§1, G§4.*

## What not to copy

- Unverifiable or contradictory numbers (one viral guide's title says 41% to 11% and its body says 41% to 3%); unnamed experts ("a Google engineer"). *G§5.*
- Describing a system the creator hasn't built ("how I would engineer that studio"). *G§5.*
- Newsletter, Telegram or community boxes in the middle; series hooks ("Read Part 2"). One ask at the end. *G§5, README rule 9.*
- Knocking another tool, hype words, em dashes, hashtags. *README rules 6, 10.*
- From the @N01ennn field guide (*G§7*): long summaries of other people's work, padding to 5,700 words, a section pasted
  twice, the subject company's colours on every figure, a bare link as the carrying post.

## Field guide (added 2026-10-22)

A second guide shape for when a few trending words confuse people and the creator can show they are one thing, because he runs
it. The model is @N01ennn's "Turn Opus 5.5 Into a Studio" (823k views, 1,476 bookmarks at 8.4k followers, *G§7*): it
tied motion design, harness engineering and loop engineering into one stack with six named sources and some of the
author's own practice. Honest reading of its numbers: its save rate was low (1.8 bookmarks per 1,000 views against
about 6 for breakout AI Articles), so the reach came from the hot word and the launch wave, not from the format. Use the
shape for the idea it carries and judge it by saves per view, like every guide.

| Part | What it does |
|---|---|
| Opening | Name the moment ("everyone posted Opus 5.5 launch films this week"), then the one idea in a line ("they look like three trends; they're one stack"). Set it as `one_idea` on the piece; it must appear before the first section. Underdog first when true (the creator's rule above). |
| Parts | 3-6 numbered sections ("Part 1: The model"). In each, explain the trending word in one plain sentence on first use (posts-plain-for-outsiders), then show what the creator runs: a real file, a check, a number. At least half the parts carry his own practice; a part that only summarises other people's work is not proof. |
| A setup you can copy | 3-7 steps or one paste block the reader can use this week. |
| Limits | What the stack doesn't do. |
| Sources | Name, title and link for every source the piece leans on (2 or more links). His own numbers stay in the body. |

The validator (`article_type: field-guide`) fails a missing one idea, fewer than 3 parts, own practice in under half
the parts, no Sources section with 2+ links, or no copy section; it warns on a title off the wave, too few figures
and any paragraph pasted twice (the model Article repeated a whole section and nobody noticed).

## Article types

Set `article_type` on the piece in post.yaml; the validator applies this guide to `guide` (and to a how-to/setup title
with 2+ code blocks when it isn't set). The posting kit, preview, cover, builder and scorecard work for every type.

| Type | Guide | Shape |
|---|---|---|
| `guide` | this file | result-first opening, what you need, 5-12 numbered steps with a paste block each, mistakes, limits, "copy this" |
| `build-report` | x-article.md | what the creator built and why, the real stack (file tree, commands, numbers), what broke, what's next |
| `field-guide` | this file, Field guide | the moment and the one idea, 3-6 numbered parts with the creator's own proof, a setup to copy, limits, sources |
| `essay` | x-article.md | one flat claim argued in 5-16 claim or question headings, a TLDR or "what you should actually do" close |

## What it can feed

Propose, never make (`spin_offs` in post.yaml, write-social-posts "What this piece can feed"); the creator picks in the batch:
- `x-post`: one result line from the opening plus the Article link in a self-reply, a few days after it goes out.
- `linkedin-post`: the story told in full in first person (LinkedIn has no Articles in the routes), link in the first comment.
- `carousel`: the payload block slide by slide, when it's a saveable step-by-step list (the guide's own resource).
- `quote-card`: one line readers keep, from the opening or the limits.
- A Short or a long video when the setup is better shown than read (ask the creator; the video skills own it).

## Measure it

The daily check records the 24h, 7d and 28d checkpoints and runs `python3 -m tools.writing.articles.article_scorecard
<POST> --write`. Read **bookmarks per 1,000 views first** (did the people who saw it want to keep it; breakout AI
Articles sit at about 6 for every type, the @N01ennn field guide at 1.8), then bookmarks per like and views per
follower against the study (setup guides 3.1 and 19.9, essays 1.8 and 3.5). Views alone mislead: X spread that
field guide to 823k people with one like per 1,500 views. At the creator's follower count, reach is capped by how many people
see a post in its first hour; Shorts and Reels grow the account, Articles turn readers into savers. After two or three of the creator's own guides, his numbers replace the study's in this file.

## Images and proof

- **Numbered summary cards** (2026-10-22, from the @N01ennn study, *G§7*): about one per 300-400 words, each "FIG. n ·
  PART n", a big headline and 3-5 short lines, the creator's handle in the footer, one template for the whole piece, in his
  sketchnote social look (black-led, blue accent; never the subject company's colours). Each card must read on its
  own as a screenshot. These are summary cards, not the data charts the creator rejected (below). Slots: `[IMAGE n: FIG. n ...]`.
- **The cover maps the whole piece** when it is a field guide: the system in one picture with the part numbers along
  the bottom (`tools.writing.articles.article_cover`).
- **A figure can loop:** a mechanism that is clearer moving goes in as a looping GIF or mp4 from
  `make-motion-graphics` (`python3 -m tools.motion.mmg export-loop --feed article`), checked by the seam check.

- **Show the process on the footage, not in charts.** Prefer real frames, slowed side-by-side comparisons, and zoomed freeze frames of the difference (optional Wave 2 motion-reverse tooling may render these if installed). Charts (pass/fail grids, curve plots, BIC panels) belong in the repo, not the Article. *CREATOR 2026-10-22.*
- **Show the output, not only the command.** Under each paste block that produces something, paste what came back on the creator's machine (a script's result, a read-back, a check). Readers match against it. *First guide, 2026-10-21.*
- **Real screenshots over diagrams:** the app's own dialog, the real timeline, the real settings. Take them in a test project; a real project only for a read-only capture, saving nothing. *First guide.*
- **A before/after from published work** when the guide changes how something looks. Family or other people on screen only with the creator's OK; their frames stay out of git. *First guide.*
- **Image slots in the draft** are lines of the form `[IMAGE n: what it shows. Ready: media/<file>]`; `tools.writing.articles.article_preview` renders them in place and `--kit` turns them into upload spots.
- **Cover:** 1500×600 (5:2), one true object plus a few words, black-led with the blue accent. A free one comes from `tools.writing.articles.article_cover`; a generated one is paid and needs the creator's OK.
- **The story behind it:** `python3 -m tools.writing.articles.article_evidence --terms ... --project ...` pulls the creator's own typed words, dated milestones and numbers from his sessions and project notes, so the opening and the mistakes section are what really happened.

## The post that carries it

- **Carry it with the hero video, not a bare card** (creator note, 2026-10-22: "the side-by-side should be up there"). The REM guide went out as a bare card and got 49 views, no likes, in its first hours. When the Article has a strongest visual (a side-by-side, a before/after, a demo), post it as a native video or image post with the underdog hook in about three short lines, and link the Article from that post. *CREATOR 2026-10-22.* The bare card is the norm in the sample (357 of 401, *G§1*) but that sample is accounts with reach; a short lead post works too (0xwhrrari, 1.2M, *G§1*).
- Automated posting transports cannot post Articles. Two routes:
  - **The creator pastes it** from the posting kit (`python3 -m tools.writing.articles.article_preview --kit`): Copy buttons for each text block, each image at its spot, the cover first.
  - **Claude builds it in the in-app browser** (creator signed in to X), with `tools.writing.articles.article_build` (segments plus `tools/writing/assets/x-article-builder.js`): type the title; paste text blocks as a synthetic paste event carrying `text/html` into the Draft.js editor (`[data-testid=composer]`), which keeps headings, bold and lists; `<pre>` pastes as plain text, so each code block goes in through **Insert > Code** (real clicks on the menu, then fill the dialog's textarea and press its Insert; press Cmd+Down first so the block lands at the end). The browser pane can't upload files and X blocks localhost fetches, so **the creator uploads the cover and images** from a numbered folder (`media/x-upload/`), replacing `>>> IMAGE n GOES HERE <<<` lines. Publishing is the creator's "post it".
- After it's live: check the live page (no leftover markers, code blocks, images, links), then `python3 -m tools.posting.releases record` and `standalone_post.py status --status posted`. X may show an image's file name as its caption; name upload files so that reads well, or clear the caption before publishing.
