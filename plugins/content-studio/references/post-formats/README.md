---
type: reference
description: Index of the written-post format guides (X post, X long post, X thread, X Article, LinkedIn post, carousel, quote card, Reel or photo caption), the evidence tags they cite, and the rules every format shares. Read before writing any stand-alone or video-derived written post.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, I do approve" (after reviewing the Post Format Guides page)
---

# Post formats

One guide per written format. Each one says what the format is for, when to pick it, how its first line and preview work, its skeleton, length, close and platform rules, with the creator's own posts as the do and don't examples. Every rule carries its evidence; a rule with no tag is a gap to raise with the creator, not a rule.

| Format | Guide | Pick it when |
|---|---|---|
| X post (280 characters or fewer) | [x-post.md](x-post.md) | One flat claim, one reframe, or one real artifact with a take |
| X long post | [x-long-post.md](x-long-post.md) | A result or story that needs its specifics: numbers, steps, the twist |
| X thread | [x-thread.md](x-thread.md) | Rarely: post 1 stands alone and 2-4 extras genuinely add (link, prompt, proof) |
| X Article | [x-article.md](x-article.md) | A build report or a claim that needs 1,000+ words and will be saved (MOFU) |
| X Article: setup guide | [x-article-guide.md](x-article-guide.md) | A setup the creator really runs that a reader can rebuild: numbered steps, a copy block each, mistakes, limits, "copy this" (MOFU) |
| X Article: field guide | [x-article-guide.md](x-article-guide.md) "Field guide" | Trending words tied into one idea, 3-6 numbered parts with the creator's own practice as proof, a setup to copy, sources; title leads with the wave's hot word (2026-10-22) |
| LinkedIn post | [linkedin-post.md](linkedin-post.md) | A personal result or lesson told in full, first person, about 1,100 characters |
| Carousel | [carousel.md](carousel.md) | A complete saveable resource or one checkable trick, slide by slide (copy spec only) |
| Quote card | [quote-card.md](quote-card.md) | Proof (a real screenshot) or one line the creator wants people to keep; never the caption repeated |
| Reel or photo caption | [reel-caption.md](reel-caption.md) | The text under a Reel, Short, TikTok or single photo |

Hooks for all of them: `studio-plugin/references/hook-principles.md` §10 "Written hooks". AI-tells pass after every draft: `studio-plugin/skills/social-derivatives/references/ai-tells.md`. Voice: `<brand>/VOICE.md`. Audience, pillars and stages: `<brand>/audience-profile.md`.

## Evidence tags

| Tag | Source |
|---|---|
| **A§n** | `<banks>/research/creator-studies/2026-10-post-writing/analysis.md`, section n (1 X post, 2 X long post, 3 X thread, 4 X Article, 5 LinkedIn, 6 carousel, 7 quote card). **A§all** is "Across all formats", **A§map** "Mapped onto the hook principles", **A§wins** "Where the creator already wins". Scores are against each account's own median (1.0x is that account's typical post). |
| **CREATOR** | The creator's own decisions, from memory notes and `skills/social-derivatives/references/platforms.md`, dated |
| **SP** | The creator's own posts and their numbers (`analysis.md` raw `creator-posts.md`; X median 103 views over 55 posts, LinkedIn median 280 impressions over 19 posts) |
| **HP§n** | `studio-plugin/references/hook-principles.md`, section n |
| **AP** | `audience-profile.md` (approved 2026-10-18) |
| **CR** | Phase B slide read, 2026-10-18: the slides of three top Instagram carousels from the Phase A list (chatgptricks DeNGNq1HV3Y 11.6x, chase.h.ai DdpdeD-HPsJ 16.8x, thedankoe DQwpGJmEdMM 5.5x), read in the in-app browser |
| **CODE** | limits in `tools.posting.post_content` (X 25,000 characters, LinkedIn 3,000, Instagram 2,200, Instagram carousels 2-10 images) |

## Rules every format shares

1. **The post carries something with stakes: a result the creator got, a risk to the reader, a surprising number, a personal moment, or a flat claim.** Surface formatting (length, line breaks, a number in line 1, emoji, links, media) barely separates top posts from typical ones on X. *A§all 1, A§1.*
2. **Personal and opinion posts make the spikes; news relays and link shares make the floor.** A launch is worth a post only with a number or stakes for the reader. *A§all 5, A§map (trend row), HP§6.*
3. **Don't open on a question.** Question first lines are 3% of top X short posts against 7% of typical, 2% against 4% on LinkedIn. *A§all 4.* The exception is the reader's own practical question (HP§2), and even then a claim usually beats it.
4. **Never call the audience out** ("If you're a PM..."). No top post in either sample opens that way; identification comes from naming the reader's situation. *A§map, HP§3, AP.*
5. **Explain something concrete and checkable.** The creator rejected a hypothetical example retold as a story ("terrible", nothing happened) and asked for abstract advice to show what it looks like. Mark any example that isn't in the source so he can confirm it. *CREATOR 2026-10-10.*
6. **One topic and one clear point per piece; never knock a product or a person.** *CREATOR 2026-10-11 ("why are we shitting on OpenClaw?").*
7. **Check every "who shipped what" and "first" claim.** "Claude Code shipped the bash tool" was wrong. *CREATOR 2026-10-11.* Every claim gets a source in the post's claim list.
8. **Don't repost a hook with small rewording.** "Isn't learning anything about you" went out at least 5 times; the repeats scored 0.5-0.7x on X. *A§wins, SP.*
9. **No series templates.** "Part N of 8", a video link, "follow for more" and a question appear in 4 of the creator's 5 weakest LinkedIn posts (0.6-0.8x). *A§5, A§wins.*
10. **No hashtags on any platform.** *CREATOR 2026-10-11.* **No em dashes.** *VOICE.md "Never".* Drop spoken run-ups ("Here's the thing."). *VOICE.md, ai-tells.md.*
11. **A video post goes out with its video or not at all**; never offer a text-only stand-in on a platform that can't take the video. *CREATOR 2026-10-18.*
12. **Nothing posts without the creator's "send it".** Drafts only; posting is `publish-video`. *AGENTS.md rule 8.*
13. **Full content, short punchy lines, by default.** Keep everything the post needs (the examples, numbers and the real artifact), and write it in short sentences: around 12 words or fewer, none over 20, one or two per paragraph, each adding a fact, a number or a turn instead of explaining the last one. The cut is in sentence length, not in content; the format's own length band still holds (a LinkedIn post or X long post of about 600-1,200 characters is normal). The creator's lines are the model: "OpenAI's own AI agents hacked Hugging Face this summer. They built a secret group chat to do it. And they got zero points for it." (2.1x); "I've talked to Claude every day for 3 years. ... One page. Not even full." (1.9x X, 6.8x LinkedIn). Long explaining sentences read like a script, not a post. A thread only when the creator asks or an approved plan slot says x-thread (that slot is his ask); otherwise the piece is an X long post. Not every post: the creator (2026-10-18) "that is not a necessity for every single thing. It's for some things. Some posts maybe require us to not be punchy and short." A personal story, a nuanced explanation or an X Article can use longer, flowing sentences; say in the batch why that post does. *CREATOR 2026-10-18: "Full content, short punchy lines, like that S7. Redo the batch that way and fix the rule." (after "one sentence length is too long" and a cut-down version that lost the content).* *SP, A§wins.*
14. **Analysis, not a retelling.** A post about companies, money or technology starts from a question its sources don't answer on their own, and shows work we did to answer it: added up, split, ranked, compared or put on one timeline. If its main line could be lifted from a headline, it isn't ready. Personal posts, opinions and how-tos are exempt. The model is Spear's Anthropic vs OpenAI compute chart: every deal in one unit, split by year and supplier, estimates marked. *CREATOR 2026-12-16: "all of our work and stories are very surface level and shallow and that doesnt help anyone".* The question is one real people already ask (the idea bank's `asks` table holds their words and links), the answer is one plain sentence backed by data, and a stranger should react to it: "that's me", "I had that wrong" or "I disagree". If nobody would react, drop the topic, however good the analysis. Never buy the reaction with fear or a claim the data doesn't support. Before drafting, write the one-sentence answer a stranger would repeat; two facts side by side or "it depends" is not an answer, and a published table redrawn as a chart is still a retelling (*CREATOR 2026-12-17 on the computer science degree draft: "what does this supposed to tell me tho?"*). *CREATOR 2026-12-16: "most importantly" people "should care about it or it should invoke some sort of reaction once people see it" (spelling tidied).*

## Stages at a glance

| Stage | Formats that fit (evidence) | Close |
|---|---|---|
| **TOFU** (reach) | X post with a flat belief or a result; X long post with a result; LinkedIn personal post (A§map "Funnel stages", A§5) | End on the point. A comment question only when readers can answer from their own week (see each guide) |
| **MOFU** (trust) | X Article (5x lift, about 2 bookmarks per like), X long setup post, LinkedIn how-I-work post (A§4, A§all 3) | End on "what to do" or the takeaway; the long video when there is one |
| **BOFU** (convert) | Resource carousel, resource post, comment-keyword offer (A§6, A§5 endings) | The real resource only. No resource yet means it is MOFU (AP) |

## Platform posting routes (as of 2026-10-18)

- `tools.posting.post_content` posts through the configured transport: X text only (no image or video), LinkedIn text, images (2-20) and PDF documents, Instagram carousels (2-10 images). *CODE.*
- X images, X Articles and multi-post X threads (the script has no reply chaining) get a paste-ready file for the creator instead, and the live link is recorded with `python3 -m tools.posting.releases record`. *CODE, plan Phase D.*
