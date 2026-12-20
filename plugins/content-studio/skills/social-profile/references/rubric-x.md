---
type: reference
description: The X profile rubric for social-profile - items, full marks, evidence tags and weights from the 2026-10-18 social-presence study, and the outcome number it is judged by. Scores are per platform; never compare a X score with another platform's.
updated: 2026-10-18
status: in use. The creator, 2026-10-18, after the study: "I trust your analysis... Please continue now."
---

# X (<creator-x-handle>) profile rubric

Evidence and full reasoning: `<banks>/research/creator-studies/2026-10-social-presence/sections/x.md` (summary: `../analysis.md`). Tags: **PM** platform rules from official pages (URL and date in the section), **CP** what AI and tech creators do (counts, not proof), **CREATOR** the creator's own numbers. Items marked "question for the creator" weigh 0 until he decides.

## The number this profile is judged by

Profile visits and follows from the creator's own X analytics (28 days); until he shares them, reach per follower (median views ÷ followers; 0.197 on 2026-10-18, above both creator groups) and follower count over time from `anyapi.x.user.profile` ($0.00022).

## Items

The total is 100. PM- and CREATOR-backed items weigh more than CP-only ones. Items with no evidence carry weight 0 and are listed as questions for the creator.

| Item | Full marks | Evidence tag(s) | Suggested weight | Why |
|---|---|---|---|---|
| `bio` | Within 160 characters, says in plain words what the account covers and for whom, with the searchable topic words ("AI agents") and one promise or proof. One line is normal. No hashtags, no emoji strings, no em dashes. | PM (160 limit; bio searchable per X's user-search API), CP (strong accounts use the bio, not the name, for "what I do") | 15 | It is the only text field that says what the account is for, and the only official evidence of search covers it. |
| `pinned_post` | One pin doing one deliberate job: the best proof or intro for a stranger (or the current flagship piece, refreshed while it is current). On-topic for the bio. Replaced when stale or off-topic. A new Article pinned for its first 24-72 hours. | PM (one pin; X's Articles page says to pin new Articles for 24-72 h), CP (28 of 34 pin; four jobs; pins draw ~11x median), CREATOR (pin is 263 days old and off-topic) | 15 | The largest single fix on the creator's profile, and the one X itself recommends using. |
| `replies_on_own_posts` | Every substantive reply on his posts gets an answer, the first wave within about 2 hours of posting. | PM (X Articles page: "Engaging in the first wave of replies boosts visibility"; reply weight 5, 20 for mutual follows; cold-start window is the first 2 h), CP (24 of 24 large accounts do it, median 1.2 per post; peer-size 0.17), CREATOR (2 of about 12) | 15 | The norm with the strongest official and creator backing, and the creator's biggest behavioural gap. |
| `premium_check` | Active Premium with the blue check, kept by not changing photo, name or handle casually. Tier known (decides Articles and the size of reply prioritization). | PM (reply prioritization by tier; long posts; Articles; credibility seeding on Premium; Rewards count Premium impressions), CP (33 of 34 have it), CREATOR (has it, tier unknown) | 10 | The most platform-backed lever on X. The creator already has it, so this mostly guards against losing it. |
| `recent_activity` | Posted in the last 7 days, steady about one a day, and not bunched (several posts in a row are discounted). | PM (author-diversity decay 0.5 per extra post, floor 0.25; Premium requires activity in the last 30 days), CP (large 2.7/day, peer-size 0.35/day), CREATOR (0.89/day), A§1 (what wins is what the post carries, not volume) | 10 | Keeps the profile alive without the volume that the author-diversity decay discounts. |
| `display_name` | His real name, readable, no keyword stuffing, kept stable. | PM (50 characters; searchable by name; a change drops the check during review), CP (0 of 34 add a descriptor) | 8 | The rubric source's top item, rebuilt for X: on X the name field should stay a name. |
| `link` | One website-field destination that matches the bio's promise (YouTube for the creator now). No link menu. No duplicate of the same link in the bio unless the bio has room to spare. | PM (website field), CP (30 of 34 set one; menus are 3 of 34), CREATOR (YouTube in both the bio and the website field) | 8 | X gives one clickable field. The match with the bio matters more than the count. |
| `replies_to_others` | Replies in his niche (agents, harnesses, Claude tooling) that add a point, posted early on posts where his expertise shows. Treated as a source of profile visits, not reach. | PM (replies from non-followed accounts are filtered out of For You; in-network replies discounted to 0.75; reply impressions excluded from Rewards; Premium replies prioritized in threads), CP (large accounts 29% of activity, reply views ~3% of post views, no link to reach per follower), CREATOR (45% of activity, 45 median views) | 6 | Every account in the sample does some of it, but the evidence says it buys little reach. Its value, profile visits and follows, is unmeasured. |
| `photo` | 400x400 face photo, the same image as his other platforms, not changed often (a change drops the check). | PM (400x400; change drops the check), CP (no default photos; content not judged) | 5 | The spec and the check rule are official. Whether a face beats a logo was not measured. |
| `header` | A 1500x500 header that reflects the current channel. | PM (1500x500 only), CP (31 of 34 set one; content not judged), CREATOR (two years old) | 4 | Presence is near-universal. No official safe area, and no measured effect. |
| `handle` | Sayable, and either the same as his other platforms or a deliberate exception. | PM (5-15 characters; searchable; a change drops the check) | 4 | Consistency helps people find him, but changing it on X costs the check while it is re-reviewed. |
| `dm_settings` | Question for the creator: requests from everyone (with the quality filter on), from verified users only, or followers only. | PM (settings exist); no CP or CREATOR data | 0 | No evidence on what helps; it depends on whether he wants inbound leads (consulting). |
| `highlights_tab` | Question for the creator: does his profile show a Highlights tab, and does he want one? | Unverified (no official page) | 0 | Can't confirm the feature exists today. |
| `header_safe_area` | Question for the creator: check the header on a phone and on desktop. | none official | 0 | X publishes no safe area. |
| `stories` | Not applicable on X. | PM (Fleets ended 2021-08-03) | 0 | X has no Stories. |
| **Total** | | | **100** | |

## Scoring

- Score each item 0 to its weight from what is visible now, and write one line of evidence per item. An item that can't be checked is "not checked" and is left out of the total (report the total out of the checked weights).
- The score is a checklist of fixes in order of points lost; the outcome number above is the result that tells whether the fixes worked. Re-score monthly and after any profile change, and compare the outcome at +7 and +28 days.

## Limits

X publishes no header safe area; the Highlights tab has no official page. A change of photo, display name or handle removes the blue check until X reviews the account again.
