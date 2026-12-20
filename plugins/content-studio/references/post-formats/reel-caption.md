---
type: reference
description: The copy spec for the caption under a Reel, Short or TikTok, or under a single photo - which job the caption has (the video already hooked them, or the caption is the hook), the preview before "more", the one ask, plain search words, alt text and platform rules, each rule with its evidence. Words only.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, and I approve the caption draft."
---

# Reel and photo caption (copy spec)

Evidence tags are defined in [README.md](README.md); shared rules there apply too. **PK** marks a rule taken from the Instagram agent pack (Jakeschincariol/instagram-agent-skill, MIT, see `studio-plugin/THIRD_PARTY_NOTICES.md`). The pack's rules are its author's advice, not measured on the creator's posts; treat a PK-only rule as a default to test. **IG7** is the creator's own Instagram account, week to 2026-10-18 (the posting transport owner insights): 2,584 accounts reached, 95% non-followers, 141 profile visits, 10 follows (bio-link clicks aren't reported; see the social-presence study).

Check with `python3 -m tools.packaging.social.lint_caption <file> --platform instagram|tiktok|youtube|x|linkedin`, then `social-humanize`.

## First, which job

| Job | When | What the caption does | Evidence |
|---|---|---|---|
| **A: the video already hooked them** | every Reel, Short and TikTok with a spoken hook and on-screen text | Doesn't compete with the video. Line 1 restates the result plainly or carries the ask; the body gives the context and the words people search | PK |
| **B: the caption is the content** | a single photo, a quote card, a carousel (see [carousel.md](carousel.md) "The caption") | Line 1 is the hook and follows hook-principles §10: concrete, short, cut on a cliff, never mid-clause | HP§10, A§6 |

Say which job in the draft's notes. The creator's Short captions so far are job A written like job B: the hook is repeated as line 1, then the full explanation. Keep that until tested; it fits his "full explanation" rule on X and Instagram (CREATOR platforms.md).

## The shape

```
Line 1   inside the preview: Instagram about 125 characters, LinkedIn about 140. Never a greeting, hashtag or emoji first.
Body     2 to 6 short paragraphs, one blank line between. The search words live here.
Close    one ask, or none for a TOFU post that ends on the point.
```

- **The preview:** top carousels' first lines median 52 characters, and 94% fit the hook in 125. *A§6.* For Reels the same window applies. *PK.*
- **One ask.** Two asks read as none. The creator's AI-memory captions each carried "Link in bio", "Follow for more" and a question. *PK, IG7, README rule 9.* The Shorts caption builder (`tools.packaging.social.build_post_captions`) now ends Instagram and TikTok captions with "the full video is on my YouTube channel" plus the question only.
- **Search words in plain sentences.** Instagram search reads caption text, so the phrase someone would type ("AI memory", "context window", the product name) goes in a normal sentence in the body, not as a tag. *PK.* Pass them to the lint with `--keywords`.
- **No links in the text** on Instagram and TikTok (not clickable). Say where the full video is instead. LinkedIn: the link goes in the first comment. X: the link goes in a self-reply, not the body ([x-post.md](x-post.md), [x-long-post.md](x-long-post.md)); a video caption on X still carries the video itself. *CREATOR platforms.md, A§1.*
- **Length:** up to 2,200 characters on Instagram (CODE). A caption that earns the tap and then delivers about 600 characters beats one that delivers 1,800. *PK.*
- **No hashtags** (CREATOR 2026-10-11), **no em dashes** (VOICE.md). The lint fails both.
- **Emoji as punctuation, not decoration;** the lint warns above 4 per 100 characters. *PK.*
- **Alt text** for every photo and carousel image (Instagram Advanced settings): one plain sentence saying what is in the image. *CREATOR platforms.md, PK.*

## Close by stage

| Stage | Close | Evidence |
|---|---|---|
| TOFU | the point, or one comment question readers can answer from their own week | README stage table |
| MOFU | where the full video is ("the full video is on my YouTube channel") | README stage table |
| BOFU | a keyword for a real resource only. Not in use yet: the creator has no keyword offers or DM automation | README stage table, AP |

## Open for the creator

- Job A done as job A (a one-line caption under the Reel) has not been tried. Test it on one Short against his usual full caption before changing the default.
- With the link-in-bio line gone, should the bio link point at the latest long video instead of <creator-site>? (Profile Kit question.)
