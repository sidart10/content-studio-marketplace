---
type: reference
description: The Instagram profile rubric for social-profile - items, full marks, evidence tags and weights from the 2026-10-18 social-presence study, and the outcome number it is judged by. Scores are per platform; never compare a Instagram score with another platform's.
updated: 2026-10-18
status: in use. The creator, 2026-10-18, after the study: "I trust your analysis... Please continue now."
---

# Instagram (<creator-ig-handle>) profile rubric

Evidence and full reasoning: `<banks>/research/creator-studies/2026-10-social-presence/sections/instagram.md` (summary: `../analysis.md`). Tags: **PM** platform rules from official pages (URL and date in the section), **CP** what AI and tech creators do (counts, not proof), **CREATOR** the creator's own numbers. Items marked "question for the creator" weigh 0 until he decides.

## The number this profile is judged by

Follows per profile visit over 28 days (`follows_and_unfollows` with `breakdown=follow_type` over `profile_views`; Graph API / configured transport). Baseline 6.8% on 2026-10-18 (264 visits, 18 follows, 5 unfollows). `profile_links_taps` counts contact buttons only, never bio-link clicks: measure the bio link with a tracked (UTM) link or <creator-site> analytics.

## Items

Every row has its own evidence. Weights total 100, and items with PM or CREATOR evidence outweigh items backed by CP alone.

| Item | Full marks | Evidence tag(s) | Suggested weight | Why |
|---|---|---|---|---|
| `visit_to_follow` (outcome) | Follows ÷ profile visits over 28 days at or above the creator's own trailing baseline (6.8% on 2026-10-18) and not falling. Unfollows reported next to it. | PM, CREATOR | 24 | It is the only thing a profile does that Instagram measures (profile_views and follows_and_unfollows). It replaces scoring cosmetics as if they were results. Measure it before and after any profile change. |
| `bio_says_topic` | Line one says what the account explains in plain words a stranger would use ("AI agents, explained..."). The whole bio fits the field's limit (150 reported). | PM (keep bio current; length unverified), CP (8/18 lead with topic, 7/18 with a credential), CREATOR | 11 | It is the line a visitor from a Reel reads. CP shows two working shapes, topic-first and proof-first. Only 1 of 18 names an audience, so "names who it's for" isn't required. |
| `link_destination` | The first link goes to the one place the creator wants visitors to go next (YouTube channel or <creator-site>) and is labelled. Clicks are measured with a UTM or site analytics, because the API doesn't count bio-link taps. | PM (first link shown; profile_links_taps scope), CP (17/17 have a link; 11/17 first link = own funnel; 8/17 include YouTube), CREATOR (2 links) | 11 | Every sampled account has one. The old "zero link taps" reading was measuring contact buttons, so this item needs its own measurement. |
| `pinned_posts` | 1-3 deliberate grid pins, each with a job: a best-performing explainer, an intro or about post, a series opener or lead magnet. Reels-tab pins set as well. | PM (3 grid pins, separate Reels-tab pins; press coverage), CP (8/14 pin; 6 pin 3; 9/18 pin in Reels tab), CREATOR (none) | 9 | The pin is the top-left of what a visitor sees first. CP pins are mostly ordinary strong posts (10/20), then offers (6/20) and intros (3/20). "Three different jobs" isn't the norm. |
| `recent_activity` | At least one Reel in the last 7 days, and a steady cadence the creator can keep. | CREATOR (99% of 28-day reach came in the week he posted 10 reels), CP (cadence from 1 to 48+ a month; 7/8 high-ratio accounts post 15+) | 9 | Reach followed posting directly in his own data. No CP number says how much is enough, so the bar is "posted this week", not a volume target. |
| `comment_replies` | Real comments (questions, substance) get a human reply within a few days. Emoji-only comments can be liked. | PM ("Stay active in comments"; no ranking boost in the first 30 minutes), CP (4/18 show human replies; high reply rates are automation), CREATOR (1/12 replied) | 9 | Officially encouraged. There is no evidence that speed in the first hour matters. |
| `account_type_category` | Professional Creator account (or a deliberate choice of Business with a reason), category shown that matches the topic, contact options either set up or off. | PM (insights need a professional account; Business music limits third-party only), CP (18/18 creator-type; 6/18 show a category), CREATOR (Business, "Science & Tech" shown, contacts on with no method) | 7 | The creator is the only account in the sample on Business. The likely cost is music access. That needs confirming in the app. |
| `grid_covers` | Covers read at the tall grid crop: the subject and any cover text sit inside the centre 3:4. | PM (tall grid, Jan 2025, secondhand; API exposes tall_profile_grid_crop; "post vertical at 4:5" official) | 7 | The crop changed in 2025. Nothing in CP measures cover quality, because no images were viewed. |
| `highlights` | Present and current if they exist. If used, named for what a visitor wants (start here, series, about). | PM (keep highlights current), CP (11/18 have them; 7 large accounts have none; they don't separate the two groups) | 3 | Officially mentioned. CP shows plenty of big accounts without highlights, so this stays low. |
| `photo` | Current photo, the same one used on the other platforms. | PM (keep profile picture current) | 3 | Only the official "keep it current" is supported. Face close-up vs logo wasn't measured. |
| `stories_presence` | Stories used for series or post announcements, with a sticker that has a job (poll or question). | PM (sticker list and jobs; "Share regularly"; no frequency), CREATOR (108 Story views in 28 days) | 3 | Instagram gives no frequency, and Stories weren't visible in CP. |
| `name_field_topic` | The name field carries a topic word after the name ("the creator · AI agents"). | CP (2/14 person-led accounts do); PM unverified (third-party only) | 2 | The claim that it's searchable is unverified, and the sample mostly doesn't do it. Kept low until Instagram confirms it. |
| `bio_proof` | One proof point (a number or credential) in the bio. | CP (8/18) | 2 | Common in the sample but unmeasured. CP only. |
| `handle_consistency` | Same handle across platforms. | none | 0 (question for the creator) | Nothing collected. The creator's handles already differ by platform (<creator-ig-handle>, <creator-yt-handle>, <creator-x-handle>, <creator-tiktok-handle>). |
| `keyword_dm_magnet` | A "Comment WORD" CTA delivering a resource by private reply. | PM (private replies allowed, one DM within 7 days), CP (8-10/18) | 0 (question for the creator) | Widely used and allowed. Whether the creator wants automation and a lead magnet is his call, and it is an engagement tactic, not a profile item. |

Total: 24+11+11+9+9+9+7+7+3+3+3+2+2+0+0 = 100.

## Scoring

- Score each item 0 to its weight from what is visible now, and write one line of evidence per item. An item that can't be checked is "not checked" and is left out of the total (report the total out of the checked weights).
- The score is a checklist of fixes in order of points lost; the outcome number above is the result that tells whether the fixes worked. Re-score monthly and after any profile change, and compare the outcome at +7 and +28 days.

## Limits

Pins, highlights and the Reels-tab pins aren't in the API: read them in the in-app browser (read only) or from the creator's screenshot. Most platform limits here (30-character name, 150-character bio, 3 pins, Story safe zone) come only from third-party sources; see the section.
