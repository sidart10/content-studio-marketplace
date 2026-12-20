---
type: reference
description: What every pre-publish checklist item means, how to decide it, and YouTube's rules behind it. Used with assets/prepublish-checklist.yaml and tools.posting.prepublish_check.
---

# Pre-publish checklist

Every video gets `publish/prepublish-checklist.yaml` before upload (`python3 -m tools.posting.prepublish_check init <VID>`). The publish stage of `tools.pipeline.validate_episode` fails until each item is `done` or `na`. Items the creator owns need his exact words (`--sid-said`). The agent drafts values for the creator's items (`drafted`), so he only confirms or changes them.

The checklist records decisions. It never uploads, posts or schedules; that still needs the creator's "send it" (see SKILL.md).

## Master
- **full_watch**: the creator watches the exact upload file, not a proxy. A phone copy of the same render is acceptable for the watch if the master hash matches.
- **loudness**: YouTube normalizes to about -14 LUFS. Masters at -14 LUFS integrated with true peak at or below -1 dBTP play back unchanged.
- **flash_and_black_scan**: run the luma scan over the master. Dense pages can produce false hits; open each hit before calling it clean.
- **chapters_valid**: YouTube's rules: the first timestamp is 0:00, at least three chapters, each at least 10 seconds, in ascending order. Chapters live in the description.

## Facts and rights
- **claims_checked**: every number, model name and product claim on screen is checked against a first-party page in a browser, with the URL and date in `evidence`. Model lineups change often. Check close to upload day.
- **music_licence**: open the track in YouTube Studio's Audio Library and read its licence icon. "YouTube Audio Library licence" needs no attribution. Creative Commons tracks need the credit line the library shows, pasted into the description.
- **third_party_media**: screenshots and quoted system prompts are used for commentary and credited in the description.
- **privacy_scan**: work accounts, employer names, emails, saved memories and private chats must not be readable on screen.

## Studio details (the upload form, in order)
- **title / thumbnail**: the Test & Compare lead (`../package-video/references/test-and-compare.md`).
- **thumbnail_test_loaded**: every upload's Test & Compare carries all 3 thumbnails; when titles are tested too, load 3 title+thumbnail pairs. Never queue the thumbnail test for later.
- **description**: opening lines carry the promise (the first two lines show in search), then what you'll learn, links and credits, chapters, and a short call to action. Hashtags only if the creator wants them.
- **playlist**: a series playlist helps session watch time; create one when there are two or more related videos.
- **audience**: "No, it's not made for kids" for adult tech explainers. Made-for-kids disables comments, end screens and cards.
- **altered_content**: YouTube asks whether the video has realistic altered or synthetic content (a real person saying or doing something they didn't, realistic altered events or places). Real footage of the creator with cleaned audio and illustrated diagrams is "No". AI-generated likeness of a real person in the video itself is "Yes". The thumbnail is not covered by this question.
- **automatic_chapters**: manual chapters in the description take precedence; turn automatic ones off so YouTube doesn't add its own.
- **tags**: a minor signal, mainly for misspellings. Keep to about 10.
- **language / caption_certification**: set video language to English. Caption certification is for US TV-aired content; "This content has never aired on television in the US".
- **licence_and_distribution**: Standard YouTube Licence, allow embedding, publish to subscriptions feed.
- **category**: Science & Technology for AI explainers (Education also fits).
- **end_screen**: place the video element and the subscribe element on the drawn frames; end screens need the last 5 to 20 seconds.
- **visibility_and_time**: upload as Private, finish every field and the Test & Compare setup, then publish or schedule. Scheduling uses the channel's timezone in Studio. Untick "Set as instant Premiere" on the Visibility step unless the creator wants a premiere: it was ticked on the first upload (2026-10-12) and turned the launch into a live watch party with no seeking until the runtime ended.

## Launch
- **pinned_comment**: post and pin a comment right after publishing: a question that invites replies, or the key link.
- **community_post**: a "new video" post should go up only after the video is live, with the video attached.
- **shorts_plan**: Shorts cut from the final master, linked to the long video with the "related video" field.

## Channel (tracked in 2-Areas/content-creation/channel-prepublish.yaml, one entry per channel)
Feature eligibility (custom thumbnails and videos over 15 minutes need intermediate features), handle, channel description, banner (2048x1152, safe area 1235x338 in the middle), profile picture, links and contact email, channel keywords and country, upload defaults (description footer, category, licence, language), the Home tab (trailer for non-subscribers, featured video for returning viewers), and whether older public videos and posts still fit what the channel makes now.
