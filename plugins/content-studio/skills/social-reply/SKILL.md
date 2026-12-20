---
name: social-reply
description: Draft replies to the comments under the creator's own posts and videos on Instagram, YouTube, LinkedIn, X and TikTok. Pulls the comments read-only, sorts them (keyword, lead, substance, question, support, noise), drafts replies in the creator's voice in that order, and flags questions many people share as ideas for a reply video. Drafts only; the creator pastes them. Use when the creator says reply to these, handle my comments, what do I say to this comment, someone said X on my reel, or when the daily post check shows unanswered comments. Do not use for comments on other people's posts (social-comment), DMs (social-dm), the YouTube pinned comment at publish (publish-video), or posting anything.
---

# Social Reply

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Answering the people who comment is cheap at the creator's size and, on LinkedIn and X, the platforms' own pages say early replies help. How much it matters differs by platform ("By platform" below). Not every comment deserves the same effort, so sort first, then write.

Read first: `<brand>/VOICE.md`, `audience-profile.md`, and the memory notes on the creator's humour (deadpan sibling roast; his own joke lines beat any drafted one).

## 1. Get the comments (read only)

- **Instagram:** owner Graph API endpoint (configured via `cs connect instagram` or optional transport adapter): `instagram/{media_id}/comments` with `fields=text,username,timestamp,like_count,replies{text,username,timestamp}`. Media ids come from `instagram/{ig_user_id}/media` or from the release's live URL in `releases.yaml`.
- **YouTube:** YouTube Studio's comments page in the in-app browser, `https://studio.youtube.com/video/<video_id>/comments` (or `/channel/<channel-id>/comments` for the whole channel). Keep the browser pane visible so Studio renders. Read `ytcp-comment-thread` elements (author, age, text, creator replies); never type in the reply box. Keep read-only YouTube tokens (`youtube.readonly`, `yt-analytics.readonly`) separate from write scopes (`youtube.force-ssl`) unless explicitly authorized by the creator.
- **LinkedIn, X, TikTok:** the creator pastes them, or read them in the in-app browser. Never type in a comment box.
- Skip comments the creator has already answered (matching username in `replies`).

## 2. Sort, and say the counts

| Bucket | What it is | What it gets |
|---|---|---|
| KEYWORD | the word a post asked people to comment | the promised thing, one line each, not copy-paste. Only when a real resource exists (post-formats BOFU rule) |
| LEAD | someone describing a problem the creator's work solves (small businesses automating work: the consulting route in audience-profile) | a real answer in public, then one sentence offering help. Never a pitch |
| SUBSTANCE | adds data, disagrees, extends | the longest reply on the thread |
| QUESTION | a question others likely share | the answer, and a flag: "this could be a reply video" |
| SUPPORT | emoji, "great post", a tag | a like, or 3 to 8 words at most |
| NOISE | spam, bait, bad faith | nothing |

Write in that order and stop when the value stops.

## 3. Write the replies

- Answer the actual question in the reply. Don't send people to DMs for an answer they could have had.
- Match their length. A four-word comment doesn't get four lines.
- **A critic:** concede the true part first, in their words, then hold the line once. Never reply twice on the same thread.
- **A hater:** nothing; hide it if it's abusive.
- Check facts before a joke or a correction (the creator's rule). Never knock a product or a person.
- No em dashes, no hashtags, no links unless the platform can click them.
- **QUESTION worth a video:** record it with `python3 -m tools.research.ideas.idea_bank add "<title>" --angle "<one line>" --source comment --source-ref <post URL> --words "<their exact words>"` (or `ask <idea>` if it already exists). On Instagram a reply Reel attaches the comment as a sticker and notifies the asker.
- Run `social-humanize` on the batch (`tools.writing.clean_text`, the AI-tells pass).

## By platform

Evidence: `<banks>/research/creator-studies/2026-10-social-presence/` (sections per platform; tags PM official rules, CP creator counts, CREATOR the creator's numbers).

| Platform | What to do | Why |
|---|---|---|
| LinkedIn | Answer most real comments the same day: check soon after posting and again later (only about 17% arrive in the first hour). The video or source link stays in the creator's own first comment. Never automated. | peer-size creators answer 82% of comments (CP); LinkedIn says the first pieces of feedback matter and its 2026 changes target comment automation and pods (PM). The creator answered 2 of 24 (CREATOR). |
| X | Answer every substantive reply, the first ones within about 2 hours of posting. Don't end posts on a question to farm replies. | X tells writers to "reply to early readers"; replies weigh 5 (20 between mutuals) against 0.66 for a like in the 2026 ranking code (PM). All 24 large accounts reply under their own posts (CP). The creator answered 2 of about 12 (CREATOR). |
| YouTube | Reply to or heart every comment while there are only a few per video; pin the creator's own comment on each long video with one next step, once advanced features are confirmed. | YouTube's pages recommend replying, hearting and pinning (PM); small channels reply to 44% and heart 39% (CP). Comments come from Studio's Unresponded filter (step 1). |
| Instagram | Reply to comments with substance within a few days; like emoji-only ones. Don't race the clock. A question many people share can get a reply Reel. | Instagram says to stay active in comments and that reactions in the first 30 minutes don't raise ranking (PM). Near-100% reply rates in the sample are "check your DMs" bots, not a norm to match (CP). 10 of the creator's 12 comments were emoji (CREATOR). |
| TikTok | Reply to every comment while there are 0 to 4 per video; answer a good question with a video reply. | Video replies are an official feature (PM); most large AI accounts don't reply and no follower lift was measured (CP), so it's a cheap habit, not a proven lever. |

## 4. Show the creator

One block, grouped by bucket, each reply copy-ready, with the comment it answers above it:

```
REPLIES  Instagram, "Your AI isn't learning" Reel  ·  6 comments: 0 KEYWORD, 0 LEAD, 1 SUBSTANCE, 1 QUESTION, 4 SUPPORT, 0 NOISE

QUESTION  @handle  "which app is this?"
> <reply>
  -> idea bank: "Which memory each AI app keeps" (I-...)

SUPPORT (4)  like them; no reply needed.
```

When the post belongs to a video project, also save the block to `<VID project>/publish/social/replies/<YYYY-MM-DD>.md`. The creator pastes the replies himself, or, on LinkedIn, says "send it" for a reply and it goes out through `tools.posting.platforms.linkedin.comment send --reply-to <the comment's link>` (his own posts only, his exact words in `--send-it`; the creator, 2026-11-17). This skill itself never posts, likes, hides or deletes anything.

Adapted from `ig-reply` in Jakeschincariol/instagram-agent-skill (MIT); see `studio-plugin/THIRD_PARTY_NOTICES.md`.
