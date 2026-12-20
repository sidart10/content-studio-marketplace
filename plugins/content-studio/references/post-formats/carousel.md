---
type: reference
description: The copy spec for a carousel (Instagram carousel or LinkedIn PDF document): when a carousel is worth making, the cover claim, up to 3 lines per slide, slide count, the caption, close by stage and platform rules, each rule with its evidence. Words only; the visual style is chosen at render time.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, I do approve" (after reviewing the Post Format Guides page)
---

# Carousel (copy spec)

Evidence tags are defined in [README.md](README.md). Shared rules there apply too.

**This guide is the words only.** A carousel is a copy spec: the cover claim, each slide's title and up to 3 lines, and the caption. The look (fonts, colours, objects, layout) is chosen at render time from the style registry; sketchnote is only the current default, and the creator will bring a new visual type for posts and carousels later. Nothing here depends on a style. *CREATOR (plan, "words and pictures are separate").*

## Job and when to pick it

A carousel is worth making when it is **a complete, saveable resource, one checkable trick, or a personal photo set**. Anything else is a post. *A§6.*

- On Instagram, carousels score the same as Reels against each account's median (1.0x and 1.0x) and draw more comments per like (0.125 against 0.08). *A§6.*
- Reel-first creators' occasional carousels beat their own typical post (median 1.56x, 52 carousels), when they are personal photo sets or comment-keyword resources. *A§6.*
- **The creator's carousels so far underperform:** 6 Instagram carousels at a median 0.28x (3-8 likes against about 20 for his Reels; the two recent ones reached 20-25 accounts against 139-1,049 for Reels), and 67 LinkedIn documents at a median 4 reactions against 10 for his text posts. *A§6.* So a carousel needs a reason beyond "the video had sections".

| Pick it when | Stage | Evidence |
|---|---|---|
| One concrete, checkable trick taught slide by slide | TOFU/MOFU | chatgptricks symbols that change how ChatGPT reads a prompt 11.6x; vague words that make prompts worse 5.6x (A§6, CR) |
| A complete resource (a setup, a checklist, a guide) | BOFU | chase.h.ai "comment Jarvis" setup 16.8x, 7,378 comments; Armand Ruiz's 33-page guide on LinkedIn 4.9x (A§6) |
| A personal photo set (an event, a trip, news) | TOFU | petergyang at Dev Day 11x, cole_medin's baby news 8.9x (A§6) |
| A news roundup | avoid | roundup carousels sit at the 1.0x floor (A§6) |
| A LinkedIn document of a video chapter | avoid | outside documents 0.84x and now rare (24 of 1,865); the creator's chapter documents median 4 reactions (A§6) |

## The cover

- **One claim, with a number or a stake when there is one.** The top tip carousel's cover is a single claim with a number ("missing out on 90% of what it can do"); the top resource cover names the outcome ("build your Jarvis OS", "one prompt installs it"). *CR.*
- The cover is the hook: the same rules as a written first line (result or problem beats question; no callout). *HP§10, A§all 4.* The 5.5x Dan Koe cover was a question ("If you're so smart, why are you broke?"), but it is the exception on a 1M-follower account, and it is also a callout. *CR, HP§3.*
- One phrase on the cover may be marked as the key words (the style decides how it looks). *CR (both tip covers highlight the key words).*
- A one-line swipe prompt under the claim is optional (chatgptricks: "swipe to unlock their power"); its effect isn't measured. *CR.*

## Each slide

- **A short title that is the point** (the chatgptricks slides: "Give it a heading.", "Break it into steps.", "Make every rule clear."; 3-5 words, an instruction or a claim). *CR.*
- **Up to 3 lines of support** under the title. *CREATOR (plan: "cover claim plus up to 3 lines per slide").* The top tip slides use one line of support, one worked example (a code block), then one takeaway line: three pieces. *CR.*
- **A worked example beats an explanation**: each tip slide shows the trick applied ("# Role / You are a marketing expert."). *CR, CREATOR 2026-10-10 ("build a check" landed only once it showed what a check looks like).*
- **One idea per slide.** *CR (one symbol per slide), post-craft (CREATOR).*
- **Conflict to settle with creator note:** the top resource carousel (chase.h.ai, 16.8x) packs 4-5 numbered points and a diagram on each slide, past the 3-line cap. The cap holds for tip carousels; a dense resource slide may need a "reference slide" exception. *CR.*

## Slide count and order

- Cover, then one slide per point, then a closing slide. The chatgptricks carousel ran 9 slides (cover, 7 symbols, close); simonscrapes' "Swipe for all 7" and "plus two more" in captions say the count out loud. *CR, A§6 (top list).*
- Instagram: 2-10 slides through our posting code (Instagram itself allows 20). Keep to 10. *CODE, CREATOR platforms.md.*
- LinkedIn documents: PDF pages 1080×1350. *CREATOR platforms.md.*

## The closing slide

| Stage | Closing slide | Evidence |
|---|---|---|
| TOFU/MOFU | The takeaway line, and where the full video lives if there is one | CREATOR post-craft (last slide: closing line and where the full video lives) |
| BOFU | The comment keyword and what it gets ("comment CHECKLIST and I'll send it"), only when the resource exists | 73 keyword carousels: comments 0.64 per like, about 5x the carousel norm (A§6); AP |

## The caption

- **The caption still works as a post without the slides.** *A§6 ("what the strong ones share").*
- **Short first line inside Instagram's 125-character preview:** top carousels' first lines median 52 characters against 76; 94% fit the hook in 125 against 83%. *A§6.*
- No question opener (3% of both groups). *A§6.*
- "Save this" and hashtags don't separate; the creator uses no hashtags. *A§6, CREATOR 2026-10-11.*
- Instagram: "link in bio", alt text for every image. *CREATOR platforms.md.* Up to 2,200 characters. *CODE.*
- LinkedIn document posts follow [linkedin-post.md](linkedin-post.md) for the text; his one strong document caption led with a flat contrast ("the flag guarantees what the prompt only requests", 568 impressions, 2.0x). *A§6, SP.*

## Do and don't (from the creator's carousels)

**Do**, the CLI chapter document's caption opener (568 impressions, his best document):
> claude -p --output-format json is a guarantee. Asking for JSON in your prompt is just a request.

Why: a flat contrast the reader can check, in 95 characters. *SP, A§6.*

**Don't**, a chapter deck as a document: his 67 LinkedIn documents score a median 4 reactions against 10 for his text posts; the chapter documents mostly sat at 0.7-1.1x his impression median. *A§6, SP.*

**Don't**, a carousel that repeats a hook already posted: the memory document ("Your AI agent isn't learning anything about you. The app around it is taking notes.") did 193 impressions, 0.7x. *SP, A§wins.*

## Open for the creator

- The new visual type for posts and carousels plugs in at render time; this spec stays the same.
- Whether dense resource slides (more than 3 lines) are allowed (see "Each slide").
- Three ideas from the Instagram agent pack, untested here (no evidence in Phase A): a recap slide near the end that
  lists the whole thing so it can be screenshotted and sent; slide numbers ("3/8") so readers see the end; the creator's handle
  small on every slide so screenshots travel with his name. Try one on the next carousel before making any a rule.
  (Source: `ig-carousel`, Jakeschincariol/instagram-agent-skill, MIT.)
