---
type: reference
description: How the creator writes a short X post (280 characters or fewer): when to pick it, the first line, skeleton, length, close by stage, platform rules and do/don't examples from his own posts, each rule with its evidence.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, I do approve" (after reviewing the Post Format Guides page)
---

# X post (280 characters or fewer)

Evidence tags are defined in [README.md](README.md). Shared rules there apply too.

> **The creator, 2026-11-30:** lowercase, but acronyms stay in capitals: US, UAE, UK, AI, API, CEO ("i know it's lower case but US should be capitalized or any acronyms in most cases because now it reads us and can be confusing"). `validate_post` fails a lowercase acronym on X (ACRONYMS IN CAPITALS).

> **The creator, 2026-11-18 (newest, wins over anything below):** X posts are written in lowercase, short and casual, in his own voice ("write our posts on X only in lowercase because that doeesnt signla ai"). No playful sketch cards on X ("the palyful ones these dont worrk on twitter"); use real screenshots, screen recordings or clips. Never one image that says "swipe": a multi-part idea is a real multi-image post (up to 4) or a thread where every post has its own visual ("this seems like lazy work"). Every post must make sense to a stranger: no string of internal results ("a cheap classifier picked the right tool 97.9%") without saying what each thing is and why it matters (the 2026-11-10 blind-test post: "it makes no sense to anyone and has no contest"). X is getting its own skill; until then these rules apply to every X post. Memory: x-posts-own-skill.

## Repo episodes (Open Source You Should Know)

The series' X post is its own shape (creator note, 2026-11-23, series hub `<ledgers>/series/trending-repos.md` "The day"), not the long-post video caption in `social-derivatives/references/platforms.md`:

1. **The video**, the episode's promoted master.
2. **One short lowercase line** that tells a stranger what the repo is and what it does for them: name the thing, say it plainly, no hype word, no "this repo" without saying what it is. One sentence, about 140 characters.
3. **The keyword reply line**, lowercase, on its own paragraph: `reply <keyword> and i'll dm you the repo.` The keyword is the episode's approved DM offer keyword (X delivers on a direct reply to the post).
4. **No link in the post.** The plain `https://github.com/<owner>/<repo>` link, the same one as the DM offer's `link`, is the first reply, queued an hour after the post (`post_queue add --reply-to`, publish-video `references/direct-posting.md`). The reply is the link alone.

Files: `publish/x/post.txt` and `publish/x/link-reply.txt` in the episode's project; both pass the caption lint. The lint's "no ask" and "hook is concrete" warnings on a lowercase line are expected (the keyword line is the ask). Before it goes to the creator, a blind stranger read: someone who has never seen the video or the creator's work reads only the post and says what the repo does, who it's for and what happens if they reply the keyword; a wrong answer means the line changes. A pilot whose caption the creator already approved keeps it until he picks the shape.

## Job and when to pick it

A short post carries **one** thing a stranger can test against their own experience: a flat claim, a plain reframe of a jargon word, or a real artifact (a screenshot) with a one-line take. *A§1.*

| Pick it when | Stage | Evidence |
|---|---|---|
| The creator holds a blunt opinion he has tested | TOFU | simonw "agents make engineering harder" 8.7x; the creator's mastra take 1.7x (A§1) |
| A jargon word needs one plain sentence | TOFU | The creator's harness definition 1.5x, text only (A§1, SP) |
| He has a real screenshot that proves something | TOFU | swyx duplicated-folders disk 13.9x, shreyas feature screen 37x (A§1, A§7) |
| The news has stakes for ordinary people | TOFU | Noahpinion bank accounts 4.8x; a plain relay is the 1.0x floor (A§1, A§all 5) |

Pick a long post instead when the point needs its numbers, steps or twist (the Haiku price and the Hugging Face hack only work with their specifics: [x-long-post.md](x-long-post.md)). The creator's account has no 280 limit, so this format is a choice for a one-beat idea, never a trimmed teaser. *CREATOR 2026-10-12.*

Short posts are not a MOFU or BOFU tool in the evidence: no saved resource or setup post in the sample is under 280 characters, and short posts get the fewest bookmarks per like (0.24-0.26). *A§all 3.*

## Hook: the first line is the post

- The whole post is visible, so line 1 carries the claim. *A§1.*
- State it flat, with no hedge or run-up. *A§1 ("stated flat, with no hedge"), ai-tells 4.*
- Themes that win here: **belief** and **result**; **trend** only with stakes or a number; **question** almost never (3% of top first lines against 7% of typical). *A§map, A§all 4.*
- Curiosity: one thing stays open (why, how, what it costs). Identification: name the reader's situation, not the reader. *HP§3, HP§10.*

## Skeleton

1. The claim, the reframe, or the take on the artifact (one sentence).
2. Optional: one or two sentences of support, the example or the reason.

The median top post is about 145 characters in 2 short paragraphs; typical posts are about the same (139), so length is not the lever. *A§1.*

## Length and formatting

- **Short punchy sentences** (README rule 13), a twist in each, like his Hugging Face hack and harness posts. Pick an X post only when the whole point fits; otherwise an X long post. *CREATOR 2026-10-18: "Full content, short punchy lines, like that S7. Redo the batch that way and fix the rule." (after "one sentence length is too long" and a cut-down version that lost the content).*
- Up to 280 characters in 1-2 paragraphs; aim near the top median of about 145. *A§1.*
- No emoji or arrow decoration, no bold. Formatting doesn't separate top from typical, and decoration is an AI tell. *A§all 1, ai-tells.*
- Media is optional: text-only 1.02x, link 1.01x, media 0.95x. Add an image only when it is the proof. *A§all 2.*

## Close and ask

| Stage | Close | Evidence |
|---|---|---|
| TOFU | End on the claim or the example. No ask. | Asks are rare in strong X posts (A§2 endings: 7% top, 6% typical) |
| Link | The link goes in a self-reply under the post, not in the body | 27% of top posts have a self-reply against 17% of typical (A§1) |

## Platform rules

- X counts up to 280 characters for this format; the posting script allows 25,000. *CODE.*
- API transport may be text-only on some X tiers. A post that needs an image goes out by hand from a paste-ready file. *CODE.*
- No hashtags, no em dashes. *Creator taste, VOICE.md.*
- **Credit the source in the main post.** When the post, its video or its idea is built on someone's work (an article, a thread, a talk), the main post names them with their @handle. The self-reply carries only the link. *CREATOR 2026-12-20, after the one-percent video went out with Elad Gil only in the reply: "delete it, mention [Elad Gil] in the main post that's the whole point".*

## Do and don't (from the creator's posts)

**Do**, his harness post (151 views, 1.5x his median, text only):
> "Harness" sounds fancy, but it's basically just the app around the AI model.
>
> ChatGPT, the Claude app, Grok: all harnesses. You can even talk to agents like OpenClaw and Hermes through Telegram, which is just a chat window to reach the agent.

Why it works: the jargon word is named and brought down to earth in one line (VOICE fingerprint 2), then three things the reader already uses. *SP, A§1.*

**Do**, the blunt take: his mastra post (173 views, 1.7x) states an opinion in the first line with no hedge. *SP.* (Keep the opinion about the claim, not the person: VOICE "Stance".)

**Don't**, a reposted hook: "Your AI isn't learning anything about you. Here's what's actually going on." went out after the same line had already run; 54 views, 0.5x. *SP, A§wins.*

**Don't**, an in-joke or a poll of the audience: the creator's casual jokes sit at 0.3-1.2x; swyx's "which coding agent do you use" poll is his 1.0x baseline. *A§1, SP.*

## Open for the creator

- Casual and joke posts stay his to write (VOICE "Humor"); this guide doesn't draft them.
