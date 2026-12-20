---
type: reference
description: How to read the creator's accounts as a whole, beyond one post's checkpoint - each platform's outcome number (Instagram follows per profile visit, YouTube subscribers per 1,000 views, TikTok followers per 1,000 views, LinkedIn reactions per 1,000 followers, X reach per follower), the Instagram funnel in detail, which per-post numbers rank a post, the 'views without follows is a profile problem' rule, and the free endpoints.
updated: 2026-10-18
---

# Account review

Per-post checkpoints (`tools.analytics.checkpoints.build_checkpoint`, `tools.analytics.weekly_review`) judge each post against the creator's usual for its platform and format. This page adds the account view: is each platform reaching new people, and does the profile turn them into followers? Outcome numbers per platform come from the 2026-10-18 social-presence study (`<banks>/research/creator-studies/2026-10-social-presence/`); `social-profile` scores the profile against the same numbers. Method adapted from `ig-audit` in Jakeschincariol/instagram-agent-skill (MIT); see `studio-plugin/THIRD_PARTY_NOTICES.md`.

## Outcome number per platform

| Platform | Number | How (free unless noted) | Baseline 2026-10-18 |
|---|---|---|---|
| Instagram | Follows per profile visit, 7 and 28 days | configured Instagram Graph insights below | 7.1% (7 days), 6.8% (28 days) |
| YouTube | Subscribers gained (and net) per 1,000 views, 28 and 90 days, and per video | `youtube-analytics/v2/reports`, `ids=channel==MINE`, `metrics=views,subscribersGained,subscribersLost`, `dimensions=video` for per video | 15.3 gained (12.0 net) per 1,000 over 28 days; memory video 40.4; Shorts 0 in 90 days |
| TikTok | Followers per 1,000 views | owner `tiktok` tool (profile + `tiktok.tiktok.user.videos`); profile views only in TikTok Studio | 3.5 lifetime; October explainers' median 137 views |
| LinkedIn | Reactions per 1,000 followers per post; follower growth and profile views from his analytics | post numbers already pulled (`tools.analytics.pull_post_metrics`); analytics in the browser, read only | 1.06 (peer-size creators 3.22) |
| X | Profile visits and follows from his X analytics; until shared, reach per follower (median views / followers) | `anyapi.x.user.profile` ($0.00022) plus the view medians | 0.197 reach per follower |

Compare each platform with its own past, never with another platform.

## Instagram: rank posts by these, not raw views

| Number | How | What it tells |
|---|---|---|
| Multiple | views ÷ the creator's median views for that form (Reels separately from carousels) | a real hit, or a normal day |
| Shares per reach | shares ÷ reach | the strongest single signal: someone put their name on it |
| Follows | carousel and photo posts only (`follows`); Reels don't report it | whether the post converted |
| Average watch time | `ig_reels_avg_watch_time` (ms) against the Reel's length | whether the middle held |
| Non-follower share | the account's reach split (below) | whether posts travel beyond followers |

Raw views mostly track how many people already follow. A Reel with 400 views and 7 shares beat one with 1,400 views and 2.

## The rule that saves months

**Views without follows is a profile problem, not a hook problem.** If reach is mostly non-followers but profile visits turn into few follows, stop rewriting hooks and score the profile (`social-profile`). If reach is low, it's the hook and the content: stay here. `profile_links_taps` counts contact-button taps only (email, call, text, address), never bio-link clicks; measure the bio link with a tracked link.

## Instagram endpoints (Graph API / configured transport)

- Account id: `instagram/me` (`fields=user_id,username,followers_count,media_count`).
- Account funnel, one call per window: `instagram/{ig_user_id}/insights` with
  - `metric=reach,follows_and_unfollows`, `period=day`, `metric_type=total_value`, `breakdown=follow_type`, `since` and `until` as Unix seconds (at most 30 days; check the year, an off-by-a-year window returns near zero quietly)
  - `metric=views,profile_views,profile_links_taps,accounts_engaged`, same window, no breakdown
- Posts: `instagram/{ig_user_id}/media` (`fields=id,caption,media_product_type,permalink,timestamp,like_count,comments_count`), then per post `instagram/{media_id}/insights`. Reels take `views,reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time`; carousels and photos take `views,reach,saved,shares,likes,comments,total_interactions,follows,profile_visits`. `tools.analytics.pull_post_metrics` already does the per-post pull for recorded releases.
- Comments: `instagram/{media_id}/comments` (for `social-reply`).
- Insights come back labelled in the account's language (Swedish titles); read the `name` field, not `title`.

## Mac account read (the weekly review's browser half, #38)

The weekly review runs in the cloud (`studio-plugin/routines/weekly-performance-review.md`) with the Mac asleep. Instagram and YouTube come from free API reads there (YouTube: `python3 -m tools.posting.platforms.youtube.analytics_client channel-funnel --days 28`). What only each platform's own analytics page shows goes to the Mac as one job a week: runbook `weekly-account-read` in the Mac job queue (`python3 -m tools.analytics.weekly_account_read`, plan, validate, queue, apply). The desktop `mac-jobs` routine runs it like this:

M1. The plan (`params.payload`) lists the pages and the numbers to read per platform: LinkedIn (creator analytics audience and content, profile views), X (account analytics) and TikTok (TikTok Studio analytics). Open each page in the in-app browser, read only.
M2. Write one output: `{"schema": 1, "runbook": "weekly-account-read", "date": <the plan's date>, "read_at": <now, UTC>, "platforms": {<platform>: {"status": "read" | "wall" | "not_read", "url": <the page read>, "numbers": {<name from the plan>: <whole number>}, "note": <optional, short>}}}`. Take a number only as the page shows it, for the window it names (7 or 28 days, as in the field's name); a number the page doesn't show is left out, never 0. Signed changes (`net_`, `new_followers`) may be negative.
M3. At a sign-in page, checkpoint or CAPTCHA: status `wall`, no numbers, go on to the next platform. Never sign in, type, follow, or click any compose, settings or consent control.
M4. `python3 -m tools.analytics.weekly_account_read validate <file>` must pass before `mac_jobs complete`.

The Mac writes nothing in the records. The next Sunday's cloud run applies the output (`weekly_account_read apply`: hash and schema checked, own domains only), saves it to `<banks>/performance-reviews/account-reads/<date>.json` and puts its lines in the review's "Account funnel", with the read date, so each review shows the latest browser numbers and says how old they are.

## Instagram first reading (week to 2026-10-18)

2,584 accounts reached (95.5% non-followers), 141 profile visits (5.5% of reach), 10 follows and 4 unfollows (7.1% follows per visit); 28 days: 264 visits, 18 follows, 5 unfollows (6.8%). Reel median about 420-540 views; the voice-clone Short (3.4x), "isn't learning" (2.7x) and OpenAI-HF (1.9x) led. The two memory carousels reached 20 and 25 accounts. Reading: content travels; about 7 in 100 profile visitors follow, the baseline any profile change is measured against. Bio-link clicks are unknown (no tracked link yet). Corrected 2026-10-18: an earlier version read `profile_links_taps` = 0 as "the link isn't used"; that metric counts contact buttons only.

## Say how sure

With 30 posts a pattern can be seen; with 6 it can't. Check day and time last, and only if nothing else explains the gap. Hold at 3 seconds (the hook's grade) is only in the Instagram app's per-Reel insights, not the API: ask the creator for the retention screenshot of the best and worst Reel when the hook is the question.
