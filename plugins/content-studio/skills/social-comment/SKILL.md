---
name: social-comment
description: Draft comments for the creator to leave on other creators' posts (X replies, LinkedIn, Instagram, YouTube, TikTok) and keep the weekly 10-account engagement list (5 reach, 3 peers, 2 potential clients) from the creator watchlist. Picks one of nine comment types by what the post actually is, gives two options and a pick, follows each platform's norms, and logs what the creator posted so the same accounts aren't hit every day. Commenting is a relationship habit with no measured growth effect (2026-10-18 study), so it stays modest and never automated. Drafts only; the creator posts them. Use when the creator pastes a post and asks what to comment or reply, says engage with this, or wants his engagement round. Do not use for replies under the creator's own posts (social-reply), DMs (social-dm), creator research or what to make next (research-creator-content), or posting, liking or following anything.
---

# Social Comment

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Comments on other creators' posts build relationships with specific people and show the creator's name (and on LinkedIn his headline) to the people reading that thread. The 2026-10-18 study found **no evidence on any platform that commenting grows followers**. X's ranking code even filters replies from accounts a viewer doesn't follow out of For You, and LinkedIn is cracking down on engagement pods. So this is a modest, deliberate habit, never a growth engine, and never automated. A generic comment is worse than none: the platform reads it as a pod.

Read first: `<brand>/VOICE.md`, `audience-profile.md` (who the creator wants to reach: builders, PMs, small businesses automating their work).

## The engagement list (weekly, from the Sunday review)

Ten accounts, refreshed weekly, from `studio-plugin/skills/research-creator-content/assets/creator-watchlist.json` and the latest pulse:
- **5 reach:** accounts with the audience the creator wants, mid-size rather than the biggest (on X, readers of mid-size AI accounts match his better than replies under giant accounts, where his median reply got 45 views).
- **3 peers:** about the creator's size, same field. They reciprocate.
- **2 potential clients:** small businesses or operators who could hire him (the consulting route, audience-profile "Open for the creator" #1). Comment for weeks before any DM, and never pitch in a comment.

Read their latest posts in the in-app browser (read only) or ask the creator to paste them. Never like, follow or comment from a browser tool.

## The nine comment types

Pick by what the post is. Never default to type 1.

| # | Type | When | Shape |
|---|---|---|---|
| 1 | Add a datum | a claim the creator can support with a number from his own work | "Same for us: ..." |
| 2 | The missing case | right but incomplete | "This holds until ..." |
| 3 | Respectful disagree | he genuinely thinks it's wrong | the agreement first, then the fork |
| 4 | Extend one line | one line is the good one | quote it, build on it |
| 5 | The real question | the post skipped the hard part | one specific question |
| 6 | The receipt | The creator has done the thing | what happened, two sentences |
| 7 | The correction | a factual error | right, brief, kind, sure (check the source first) |
| 8 | The reframe | right facts, wrong frame | "Another way to read this: ..." |
| 9 | The one-liner | the post needs nothing | under 10 words, funny or true |

## By platform

Evidence: `<banks>/research/creator-studies/2026-10-social-presence/` (sections per platform; tags PM official rules, CP creator counts, CREATOR the creator's numbers).

| Platform | How to treat it |
|---|---|
| X | The creator already replies a lot. Keep it focused on posts in the niche where an agents or harness answer adds something, early in the thread, under smaller and mid-size AI accounts. Judge it by profile visits and follows in X analytics, not reply views. |
| LinkedIn | A few substantive comments a week on AI agents and PM posts. The headline travels with every comment, so keep it aligned first. Peer-size creators range from none to about 40 a week; the best reach came from light commenters. |
| Instagram | Commenting shapes what two accounts see of each other, not reach to strangers (PM). Keep it to peers the creator actually follows. |
| YouTube | No evidence. YouTube's named lever is collaboration (Collabs, cards, mentions), not comments. |
| TikTok | No evidence. TikTok's official collaboration tools are Duet, Stitch and LIVE. |

If the creator wants to know whether it works for him, run it as a two-week logged test: comments in `engagement-log.md` against profile visits and follows from that platform's analytics.

## Rules

- One to three sentences, one idea. Never restate the post.
- Never open with "Great post", "Love this", "So true", "This", or the creator's name with an exclamation mark. No emoji-only comments.
- Say the specific thing: if it could sit under any post on the topic, it's noise.
- No pitching, no links, no "check out my page", ever.
- Only numbers and stories the creator has actually given. Leave `{{the creator's number}}` and flag it rather than invent one.
- Never knock a product or a person (the creator, 2026-10-11).
- Run `social-humanize` on every comment: in a short text, one dash or stock phrase is loud.

## Output

Two options of different types per post, labelled, with one line on which to post and why:

```
COMMENTS  (on @acct's reel about agent memory)

[6 · Receipt]  <comment>
[5 · Real question]  <comment>

Post the first: it has his own result in it.
```

A batch round returns one comment per post in a single block. After the creator says which he posted, append `date, platform, account, post URL, type` to `<ledgers>/engagement-log.md` (create it with a one-line header if missing) so the next round spreads across accounts.

Adapted from `ig-comment` and the engagement round in `ig-plan`, Jakeschincariol/instagram-agent-skill (MIT); see `studio-plugin/THIRD_PARTY_NOTICES.md`.
