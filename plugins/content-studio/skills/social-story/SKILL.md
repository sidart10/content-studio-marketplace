---
name: social-story
description: "Plan the creator's Story-type posts - the day's Instagram Stories as a 3 to 7 frame sequence (what is on screen, the words, which sticker goes where: poll, question box, quiz, link, countdown, and what to do with the answers), a TikTok Stories version when he chooses to test it, and the weekly YouTube Posts tab post (image, poll or quiz tied to the current video). Built from what the creator posted or shot that day; LinkedIn and X have no Stories. The creator shoots and posts in the apps (stickers only exist there). Use when the creator asks what to post on his story, for a story sequence, a poll or question-box idea, a YouTube community post, how to point followers at a new video without reposting it, or says he has nothing to story about. Do not use for Reels or Shorts scripts (write-short-script), feed posts or carousels (social-derivatives, write-social-posts), Short covers (make_short_covers.py), or posting anything."
---

# Social Story

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Only two platforms have Stories, Instagram and TikTok. YouTube's nearest surface is the Posts tab. LinkedIn (removed 2021) and X (Fleets ended 2021) have none, so don't plan story content for them. On Instagram, Stories were 1.8% of the creator's views in the 28 days to 2026-10-18, so treat them as a small habit for followers, not a reach tool. The feed is how strangers find the creator; Stories are how people who already follow him decide he's worth listening to. Only followers see them, so the job is depth, not reach. Stories are also the only place a tap becomes a conversation in one move.

**Restarted on one pattern (the creator, 2026-10-21).** After rejecting every invented Story ("you are creating terrible stories"), he approved one built from a live Reel's own cover and caption ("This works. I'll post it."). Only that pattern for now: a real piece that is live, its own words, the cover looks. Frames are made with the poster tool, the same looks as his Short covers (the creator, 2026-10-21: "the skill that we use for creating these can be used to create our posters as well, for stories"): `python3 -m tools.packaging.covers.poster <story.json> --out <dir>` (layouts `face` = a video frame with a bold caption and one blue word, `drawn` = blue/black/orange field with sketch lettering and the CREATOR chip, `screen` = the field with a real screenshot or still as a card; sticker slots draw guides only in previews). First sample: `<projects>/standalone-posts/publish/social/stories/test-claude-edits/`. Then: start from something real that happened (a result, a screen, a moment he shot) and his own words, agree the content with him, and only then choose a look. Never write slogans to fill a planned Story slot; an empty slot stays empty.

Read first: `<brand>/VOICE.md`, `audience-profile.md`, and today's posts (`releases.yaml`, the content calendar).

## Inputs

- What went out today: the Short, the post, the long video, with their live URLs (`releases.yaml`).
- What happened: a build, a result, a mistake, a number. Ask the creator one batched question if nothing is recorded.
- Optional footage: if the optional Wave 2 `search-footage` skill is installed, search for a real moment (candidates only; the creator confirms; consent rules apply).

## The daily shape: 3 to 7 frames

```
1      OPEN    something happening today, with the creator's face or hands in it
2-3    MIDDLE  the real content: the process, the result, the mistake
4      ASK     one sticker
5      CLOSE   the answer, the outcome, or tomorrow's setup
```

Put the ask at frame 4, not 7: people drop with every tap. Past about seven frames, the last ones play to nobody.

## Which sticker does which job

| Sticker | Job | Use when |
|---|---|---|
| Poll | the cheapest tap | you want volume of response |
| Question box | the audience's exact words | you need ideas or objections, verbatim |
| Quiz | teaching by letting them be wrong | there's a common misconception (AI memory, context windows) |
| Link | the only clickable spot besides the bio | there's somewhere real to go (the new video) |
| Countdown | a deadline people can follow | a premiere or a launch |
| Slider | a vibe check | rarely; low value |

Question-box answers are hooks and comment questions in the audience's own words. Save the good ones with `python3 -m tools.research.ideas.idea_bank ask` (or `add --source comment`).

## Rules

- **A face or hands in frame 1.** Text on a coloured background gets tapped through.
- **One idea per frame.** Short lines, never a paragraph.
- **Text inside the middle:** on 1080×1920 keep text out of the top ~250 px and the bottom ~250-340 px (third-party guides; Instagram publishes no safe zone). Check one frame on the creator's phone and correct this line if it's off.
- **Talk to one person:** "you", singular.
- **Never repost a feed post with no comment.** If pointing at the new Short or video, say what happened or why it's worth going back for, then add the link sticker.
- No hashtags, no em dashes (the creator's rules apply on Stories too).
- **DMs start when they act first:** reply to people who voted or answered, using `social-dm`. Never message people who didn't interact.

## Other surfaces

Evidence: `<banks>/research/creator-studies/2026-10-social-presence/` (sections per platform; tags PM official rules, CP creator counts, CREATOR the creator's numbers).

- **TikTok Stories:** 24-hour photo, video or text, shown on the profile and in For You and Following; replies arrive as DMs (PM). No creator data and no measured effect, so plan one only as a test the creator chooses, reusing the Instagram frames.
- **YouTube Posts** (the Story-like surface since YouTube Stories ended in 2023): text, image, poll, quiz or a video share; no subscriber minimum; can be scheduled (PM). 12 of 24 AI channels posted in the last 30 days, mostly images and text (CP); the creator posted 2. A weekly Post tied to the current video or Short is the YouTube version of this plan: one image or poll, one line, the link to the video.
- **LinkedIn and X:** nothing to plan.

## Output

The frames in order, each with what's on screen, the words, and the sticker, plus what to do with the answers. All text goes through `social-humanize`.

```
STORIES  Sat 18 Oct  ·  5 frames

1  [selfie at the desk, Claude app open]   "Claude just put chat and Cowork in one app."
2  [screen recording, 6 s]                   the merged sidebar
3  [talking]                                 "Your chats and your files now live in the same place."
4  [poll]  "Would you move your work into it?"  Yes / Not yet
5  [link sticker -> today's Short]           "The 60-second version"

After: reply to every "Not yet" voter with one question (social-dm).
```

When the day belongs to a video project, also save it to `<VID project>/publish/social/stories/<YYYY-MM-DD>.md`. The creator shoots and posts the frames in the app; this skill never posts.

## After the creator posts: record it

Once the creator has posted, record each Story and each YouTube Posts-tab post in the published-content bank so the weekly review sees it (`tools.posting.releases`):

```
R=tools.posting.releases
# Story tied to a video (the plan saved under publish/social/stories/)
python3 -m "$R" record <VID> --draft publish/social/stories/<YYYY-MM-DD>.md --kind story --format ig-story \
  --platform instagram --account <creator-ig-handle> --url https://www.instagram.com/stories/<creator-ig-handle>/<id>/ \
  --posted-at <ISO with zone> --posted-by muse [--pillar <pillar>] [--stage tofu|mofu|bofu]
# YouTube Posts tab
python3 -m "$R" record <VID> --draft publish/social/stories/<YYYY-MM-DD>.md --kind community-post --format yt-community-post \
  --platform youtube --account <creator-yt-handle> --url https://www.youtube.com/post/<id> --posted-at <ISO> --posted-by muse
# no video behind it: record --unmatched --form story --format ig-story --note "...", then match --vid personal
```

Numbers are optional and by hand: open the Story's insights (or the Post's) in the in-app browser and add what it shows with `python3 -m tools.posting.releases metrics --url <url> --views N [--likes N] [--extra '{"replies": N, "sticker_taps": N}'] --source browser`. Stories are measured lightly: only followers see them and they expire in 24 hours, so the weekly review reads them as a follower habit (replies and sticker taps), never against Reels or Shorts reach. Skip the numbers when the creator didn't open the insights in time.

Adapted from `ig-story` in Jakeschincariol/instagram-agent-skill (MIT); see `studio-plugin/THIRD_PARTY_NOTICES.md`.
