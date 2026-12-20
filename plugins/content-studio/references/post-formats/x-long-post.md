---
type: reference
description: How the creator writes an X long post (over 280 characters, X Premium): when to pick it, the one-line opener before "Show more", the four-part skeleton, length, close by stage, platform rules and do/don't examples from his own posts, each rule with its evidence.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, I do approve" (after reviewing the Post Format Guides page)
---

# X long post (over 280 characters)

Evidence tags are defined in [README.md](README.md). Shared rules there apply too.

> **The creator, 2026-11-30:** lowercase, but acronyms stay in capitals: US, UAE, UK, AI, API, CEO ("i know it's lower case but US should be capitalized or any acronyms in most cases because now it reads us and can be confusing"). `validate_post` fails a lowercase acronym on X (ACRONYMS IN CAPITALS).

> **The creator, 2026-11-18 (newest, wins over anything below):** X posts are written in lowercase, short and casual, in his own voice ("write our posts on X only in lowercase because that doeesnt signla ai"). No playful sketch cards on X ("the palyful ones these dont worrk on twitter"); use real screenshots, screen recordings or clips. Never one image that says "swipe": a multi-part idea is a real multi-image post (up to 4) or a thread where every post has its own visual ("this seems like lazy work"). Every post must make sense to a stranger: no string of internal results ("a cheap classifier picked the right tool 97.9%") without saying what each thing is and why it matters (the 2026-11-10 blind-test post: "it makes no sense to anyone and has no contest"). X is getting its own skill; until then these rules apply to every X post. Memory: x-posts-own-skill.

## Job and when to pick it

A long post delivers a result or a story **with its specifics**: the numbers, the steps, the twist. It is the creator's strongest X format so far: his three best recent posts are long posts. *A§2, SP.*

| Pick it when | Stage | Evidence |
|---|---|---|
| A result with a number or price | TOFU | The creator's Haiku at 2% of the price 1.8x; levie "huge quarterly beat" 9.1x (A§2) |
| A story with stakes and a twist | TOFU | The creator's Hugging Face hack 2.1x (A§2, SP) |
| A personal number plus a small reveal | TOFU/MOFU | The creator's three years of Claude 1.9x (A§2, A§wins) |
| A setup or method with its steps (pillar 2) | MOFU | 34-35% of top long posts carry a list against 19% of typical; long posts get 0.56-0.58 bookmarks per like, twice a short post (A§2, A§all 3) |
| A video's caption on X | as the video | The creator's X captions are full multi-paragraph explanations, never a teaser (CREATOR 2026-10-12) |

Pick an [Article](x-article.md) instead when it needs headings and 1,000+ words, and a [short post](x-post.md) when it is one beat. Pick a long post over a [thread](x-thread.md) almost always: readers stop after post 1 of a thread. *A§3.*

## Hook: the first line and the fold

- X folds a long post after about 4 lines, behind "Show more". *A§2.*
- **Line 1 is its own paragraph.** 96-98% of long posts in both groups do this; it is the norm, not an edge. *A§2.*
- Keep it short: top first lines median 77 characters against 85. *A§2.*
- First person helps: 21-23% of top openers against 9-10%. *A§2.*
- A first line ending on a colon that sets up a list shows up more at the top (13% against 7%). *A§2.*
- Open on the result or the event, not a definition: the creator's definition opener ("Every time you send a message, your AI reads the entire chat again.") scored 0.6x. *A§2, SP.*
- Before the fold (lines 1-4), the reader should have the result and the reason to keep reading. *A§2 (fold), HP§10.*

## Skeleton

The common top shape has four parts. *A§2.*

1. **A one-line claim or result.** ("I tested it early", "build a computer from scratch")
2. **One line of why it matters or why the creator is credible.** Usually his own use: "I've talked to Claude every day for 3 years."
3. **The specifics:** a numbered list, or short paragraphs that each add one fact or twist. Arrow (→) lists are LinkedIn's style, so `validate_post` warns on them here; and the X post is written for X, never the LinkedIn post reflowed (`NOT THE LINKEDIN POST` fails at 0.80 word overlap; the creator 2026-11-14 and 2026-11-18: "posts should be differnet for linkedin and X"). The creator's Hugging Face post uses short twist sentences rather than a list, and it is his best. *A§wins.*
4. **A one-line close that restates the takeaway.**

## Length and formatting

- **The creator's rule first (README rule 13):** full content in short punchy lines; every sentence short and adding a turn. A would-be thread becomes a long post unless the creator asked for the thread or an approved plan slot says x-thread. *CREATOR 2026-10-18: "Full content, short punchy lines, like that S7. Redo the batch that way and fix the rule." (after "one sentence length is too long" and a cut-down version that lost the content).*
- Top long posts run a median 848-1,003 characters in 5-6 paragraphs, against 660-674 in 4. *A§2 (both passes).*
- Below 1,200 characters, length barely moves the score (0.93-1.04x); the rare posts over 2,500 characters score 1.98x. Write as long as the specifics need, not longer. *A§2.*
- Paragraphs of about 135 characters: one or two sentences. *A§2.*
- Fewer images at the top (37% against 48% of typical): the words do the work. *A§2.* A video post still carries its video (README rule 11).
- Lists when there are steps or several facts; the creator's sentences still connect ("so", "because"). *A§2, VOICE fingerprint 5.*

## Close and ask

| Stage | Close | Evidence |
|---|---|---|
| TOFU | The takeaway in one line. No request. | Asks are rare in both groups (7% top, 6% typical); strong long posts end on the point (A§2) |
| MOFU | The takeaway, then where the full video or setup lives (in a reply if it is a link) | Link in reply (A§1); X captions keep the full-video link but no follow line (CREATOR 2026-10-18: README rule 9 applies on X too) |
| Optional | A question only if readers can answer it from their own week. The creator's Haiku post ended on one and got 2 replies | SP; no lift measured on X |

## Platform rules

- The creator has X Premium; no 280 limit. Never trim to 280 or cut to a teaser unless he asks. *CREATOR 2026-10-12.* The posting script allows 25,000 characters. *CODE.*
- the configured posting transport posts X text only; a video caption is refused (a video post without its video is pointless). *CODE, CREATOR 2026-10-18.*
- Sources: when a long post reports others' facts, list the sources in a closing line, as the Haiku post did. *SP.*
- No hashtags, no em dashes. *Creator taste, VOICE.md.*

## Do and don't (from the creator's posts)

**Do**, the Hugging Face hack (216 views, 2.1x), opening three sentences:
> OpenAI's own AI agents hacked Hugging Face this summer. They built a secret group chat to do it. And they got zero points for it.

Why: each sentence adds a twist (result, method, payoff), and the "how" is held for the body. *A§2, A§map (curiosity).*

**Do**, three years of Claude (199 views, 1.9x): personal number, then the reveal.
> I've talked to Claude every day for 3 years.
>
> Last week I opened the page where it stores everything it has learned about me.
>
> One page. Not even full.

**Do**, the Haiku post (189 views, 1.8x): result plus price in line 1, the catch beside the claim ("43 vs 42 is a tie, not a win"), sources at the end. *SP, VOICE fingerprint 6.*

**Don't**, a definition opener: "Every time you send a message, your AI reads the entire chat again." (61 views, 0.6x). *SP.*

**Don't**, a long relay: "great post on X", a launch summary or a podcast plug reads as a press release (levie, dharmesh, both 1.0x). *A§2.*
