---
name: social-profile
description: Score the creator's profile on one platform (Instagram, YouTube, X, LinkedIn or TikTok) against that platform's own evidence-based rubric, and track the one outcome number that says whether the profile turns visitors into followers there (Instagram follows per profile visit, YouTube subscribers per 1,000 views, TikTok followers per 1,000 views, LinkedIn reactions per 1,000 followers, X reach per follower or his X analytics). Rubrics come from the 2026-10-18 social-presence study; scores are never compared across platforms. Hands every fix to the Profile Kit work and build-channel-brand; it writes no bios and makes no assets. Use when the creator asks to score or audit a profile or channel page, why people visit but don't follow, or for the monthly profile check. Do not use to design banners, avatars, lockups or highlight covers (build-channel-brand), to write new bios or headlines (the Profile Kit, VOICE.md), for per-post numbers (measure-video-performance), or to change anything on a live profile.
---

# Social Profile

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

A profile is the screen a stranger reaches from one post, and each platform builds that screen differently. Instagram has pins and highlights. YouTube has a trailer for people who aren't subscribed. X has one pinned post. LinkedIn shows the headline on every comment. On TikTok, the name field is what search reads. So each platform has its own rubric, from its own evidence, and its own outcome number. This skill scores the screen and tracks the number; it doesn't redesign anything.

**Evidence:** `<banks>/research/creator-studies/2026-10-social-presence/` (`analysis.md` plus one section per platform). Tags in every rubric: **PM** official platform rules, **CP** what AI and tech creators do (counts, not proof), **CREATOR** the creator's own numbers.

**Ownership:** the "Profile audit across platforms" work (the Profile Kit Catalog, 2026-10-18) owns profile identity: photo, banners, the name lockup, highlight covers, bios, headlines and the "Head of AI Product" credibility line. Its rules land in `DESIGN.md`, `VOICE.md` and `rejected.md`; read them before scoring and send every fix there. The creator's standing permission covers fixing a wrong or dead link or handle (for example a stale handle in a bio), not new wording.

## Steps

1. **Pick the platform's rubric:** `references/rubric-instagram.md`, `rubric-youtube.md`, `rubric-x.md`, `rubric-linkedin.md` or `rubric-tiktok.md`. Its "Limits" section says what the API can't see.
2. **Collect the profile, read only.**

   | Platform | Source |
   |---|---|
   | Instagram | direct Graph API (`instagram/me` and `instagram/{ig_user_id}/media`) or configured transport adapter |
   | YouTube | direct YouTube Data API v3 (`channels`, `part=snippet,brandingSettings,statistics`, `forHandle=<creator-yt-handle>`), playlists and videos |
   | X | configured X API / analytics source (note any cost before calling paid endpoints) |
   | LinkedIn | configured LinkedIn API / profile export (note any cost before calling paid endpoints) |
   | TikTok | owner TikTok API tool (free) |

   Anything the API can't see (pins, highlights, Featured, end screens, Studio settings) comes from the in-app browser, read only, or from the creator's screenshot. Otherwise it's "not checked".
3. **Measure the outcome number** the rubric names, for 28 days (and 7 for Instagram), with call ids. Instagram's `profile_links_taps` is contact buttons only, never bio-link clicks.
4. **Read the number before the score.** If posts reach strangers but few visitors follow, it's a profile problem: score and fix here. If posts don't reach strangers, it's a content problem: send it to `measure-video-performance`.
5. **Score every item, 0 to its weight,** with one line of evidence each. Leave out items that weren't checked, and report the total out of the weights that were. Be honest; a generous score is useless. Never put two platforms' scores side by side as if they were comparable.
6. **List fixes in order of points lost.** Each fix is one line naming the owner, for example:
   - "LinkedIn headline → Profile Kit"
   - "YouTube trailer → the creator picks the video"
   - "TikTok link: Business account or wait for 1,000 followers"

   Use the Profile Kit's current choices where they exist. Questions-for-the creator items stay questions.
7. **Save** to `<ledgers>/profile-scores/<YYYY-MM-DD>-<platform>.md`, with the score out of the checked points and the same score out of 100 (`score_out_of_100`, the like-for-like figure the creator reads). Re-score monthly and after any profile change. Compare the outcome number at +7 and +28 days against the previous scorecard, and say plainly whether it moved.

## Fix rounds

Turning scorecards into actual changes on the creator's profiles:
1. **Draft the round.** Pick fixes by points recovered for the effort, and list them in `profile-scores/<date>-round-<n>-fixes.md`. Name exact targets (post, video and playlist ids, the exact text) and the expected path in each app. Wording and visuals come from the Profile Kit's approved choices, never new copy written here. The model is `2026-10-19-round-1-fixes.md`.
2. **Get the creator's yes.** Ask with one question per decision (pins, trailer, hiding videos, account type, first-link destination), and record his answers in the file's frontmatter. Profile changes beyond fixing a wrong link or handle need this yes.
3. **Make the changes.** A session with the in-app browser does the clicks, ticks each box, and notes real menu paths where they differ. Nothing is deleted. Stop before anything that deletes, pays, verifies identity or accepts terms. App-only steps (pins, archive, Stories, TikTok account type) go through iPhone Mirroring with one-app control only, never full-screen control unless the creator says so for that step. That mode takes taps and horizontal swipes but not typing, paste or vertical scroll, so text goes through the web, and a step that needs scrolling or typing goes on the creator's phone list with exact ids. Screenshot after every menu tap, because layouts shift under taps.
4. **Re-score each platform** right after, and compare its outcome number at +7 and +28 days.

## Rules

- Never edit a profile, post, pin or highlight from here; read only, never sign in on the creator's behalf.
- Numbers come from his own account or the live page, dated. A missing insight is "unavailable", never 0.
- Images of the creator stay local (AGENTS.md rule 12); store no images of other people.
- A rubric changes only with new evidence: add it to the study (or a dated follow-up), then edit the rubric and log it with `tools.analytics.learnings`.

## Files

- `references/rubric-instagram.md`, `rubric-youtube.md`, `rubric-x.md`, `rubric-linkedin.md`, `rubric-tiktok.md`.

The Instagram rubric began from `ig-profile` in Jakeschincariol/instagram-agent-skill (MIT; see `studio-plugin/THIRD_PARTY_NOTICES.md`). The study replaced its weights and items.
