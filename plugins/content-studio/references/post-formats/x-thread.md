---
type: reference
description: How the creator writes an X thread (3+ posts): why it is a rare choice, why post 1 must stand alone, the 3-5 post skeleton, close by stage, platform rules and do/don't examples from his own threads, each rule with its evidence.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, I do approve" (after reviewing the Post Format Guides page)
---

# X thread (3+ posts)

> **The creator, 2026-11-30:** X copy is lowercase, but acronyms stay in capitals (US, UAE, AI, API): "now it reads us and can be confusing". `validate_post` fails a lowercase acronym on X.

Evidence tags are defined in [README.md](README.md). Shared rules there apply too.

## Job and when to pick it

**The creator's rule first (README rule 13):** a thread only when he asks for one or an approved plan slot says x-thread (that slot is his ask; he confirmed 0.5 threads a week in the targets). Anything else that looks like a thread becomes an X long post with the full content in short lines. *CREATOR 2026-10-18: "Full content, short punchy lines, like that S7. Redo the batch that way and fix the rule." (after "one sentence length is too long" and a cut-down version that lost the content).*

A thread is **a complete post 1 with a few genuine extras underneath** (the link, the prompt, the proof, a correction). It is not a way to spread one explanation over many posts. *A§3.*

- Threads are about 6% of top-level posts in the corpus (79 of 1,375); long posts are far more common (487). *A§3.*
- Thread heads still score a median 1.27x their account's typical post, with 0.42 bookmarks per like. *A§3.*
- **Readers stop after post 1.** Across 95 measured threads, post 2 gets a median 15% of the head's views and the last post 9%. The creator's August threads did the same: 666 then 75, 51, 32. *A§3, SP.*

| Pick it when | Stage | Evidence |
|---|---|---|
| Post 1 is a full claim or result, and 2-4 extras genuinely add (the prompt, the link, the before/after) | TOFU/MOFU | karpathy GPT in 243 lines 3.7x, simonw evals 6.5x, swyx lab pay 15.6x, all 3-5 posts (A§3) |
| One topic split into separate checkable points, each with its own carousel | MOFU | The creator asked for one topic per thread, each with its own carousel (CREATOR 2026-10-11) |
| A resource list or launch index (13-14 posts) | rarely | the only long threads in the sample; numbered "everything you need to know" recaps sit at 0.9-1.0x (A§3) |

**Default to a [long post](x-long-post.md)** when the extras are just more explanation: the long post keeps everyone, the thread loses 85% at post 2. *A§3.*

## Hook: post 1 stands alone

- Post 1 is a complete post: the result or claim **and** the key number, so a reader who sees only post 1 got the value. *A§3.*
- Never a pointer. The creator's October 2-post threads whose head only pointed onward ("why that happens, and what to do about it") scored 0.3x; his August heads with a full flat contrast scored 3.7x and 6.5x. *A§3, A§wins.*
- Open on a flat, specific contrast or result: what the flag guarantees, what the classifier blocks, the per-turn cost of plugins. *A§wins.*
- Same first-line rules as a long post (one-line first paragraph, first person helps). *A§2, HP§10.*

## Skeleton

1. **Post 1:** the full post. Claim or result, the number, one or two lines of support. Long-post length is fine (the creator has no 280 limit). *A§3, CREATOR 2026-10-12.*
2. **Posts 2-4:** one beat each, each useful on its own (the method, the proof, the prompt). *A§3 ("later posts are extras"); post-craft one beat per post.*
3. **Last post:** the link and where the full piece lives. *A§1 (link in reply), CREATOR platforms.md.*

3-5 posts total; most of the best threads have 3-5. *A§3.*

## Length and formatting

- Each post can run to long-post length; post 1 is the one that has to be complete. *A§3, CREATOR 2026-10-12.*
- No "🧵", no "1/", no numbered "here's everything" framing: the recaps that use it are typical or below. *A§3.* (the creator's best August head ended with 🧵 and still scored 6.5x, so this is about the recap framing, not the emoji alone.)
- One topic per thread. *CREATOR 2026-10-11.*

## Close and ask

| Stage | Close | Evidence |
|---|---|---|
| TOFU/MOFU | The last post carries the link or resource, said plainly | A§3 (extras), CREATOR platforms.md |
| Never | "Follow and repost" asks | the numbered recaps that end on them are typical or below (minchoi 0.9x, DataChaz 1.0x) (A§3) |

## Platform rules

- `tools.posting.post_content` has no reply chaining, so threads go out by hand from a paste-ready file, and the live link is recorded with `python3 -m tools.posting.releases record`. *CODE, plan Phase D.*
- The video link goes in a reply, not in the thread body. *CREATOR platforms.md.*
- No hashtags, no em dashes. *Creator taste, VOICE.md.*

## Do and don't (from the creator's threads)

**Do**, his best thread head (666 views, 6.5x, 14 bookmarks):
> Claude Code can run with a second model watching it. In auto mode, a background safety classifier reviews every single action before it executes. If the classifier blocks 3 actions in a row, or 20 total in a session, control comes back to you.

Why: a flat surprising fact, then the exact numbers, all in post 1. *SP, A§wins.* (What came after it in that head, the chapter number and "the whole first half is in this thread", is the series template the shared rules drop.)

**Don't**, a head that only points onward:
> Before your message even reaches the model, the context is already filling up.

with the explanation held for post 2 and an image: 31 views, 0.3x. *SP, A§3.*
