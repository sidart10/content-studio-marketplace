---
type: reference
description: The YouTube profile rubric for social-profile - items, full marks, evidence tags and weights from the 2026-10-18 social-presence study, and the outcome number it is judged by. Scores are per platform; never compare a YouTube score with another platform's.
updated: 2026-10-18
status: in use. The creator, 2026-10-18, after the study: "I trust your analysis... Please continue now."
---

# YouTube (<creator-yt-handle>) profile rubric

Evidence and full reasoning: `<banks>/research/creator-studies/2026-10-social-presence/sections/youtube.md` (summary: `../analysis.md`). Tags: **PM** platform rules from official pages (URL and date in the section), **CP** what AI and tech creators do (counts, not proof), **CREATOR** the creator's own numbers. Items marked "question for the creator" weigh 0 until he decides.

## The number this profile is judged by

Subscribers gained per 1,000 views, last 28 and 90 days, and per video (`youtube-analytics/v2/reports`, `metrics=views,subscribersGained,subscribersLost`, `ids=channel==MINE`; free). Baseline 15.3 gained (12.0 net) per 1,000 views over 28 days; the memory video 40.4; Shorts 0 in 90 days.

## Items

Evidence tags: PM = official YouTube source (in the section); CP = creator counts (in the section); CREATOR = the creator's own analytics. Weights favour PM and CREATOR evidence; items with only CP evidence carry less, and items with no evidence are questions for the creator at weight 0.

| Item | Full marks | Evidence tag(s) | Suggested weight | Why |
|---|---|---|---|---|
| Channel trailer | A trailer is set: a short, current video that says what the channel is and who it is for, ideally the best-converting video or one cut from it. | PM, CREATOR, CP | 16 | YouTube says the trailer is shown to non-subscribers so they can learn about the channel and subscribe. 95% of the creator's views come from non-subscribers. 13/24 creators have one, and 6 of the top 8 big channels by subscriber ratio do. |
| Description, first line | The first line says what the viewer learns and who it is for. The whole description stays within 1,000 characters and reads as sentences. | PM, CP | 10 | YouTube shows the description in the channel header. The creator median is about 500 characters. Big channels lead with what they teach and for whom. |
| First header link | The first of up to 14 links is the one destination the creator wants a stranger to take. Any others are secondary. | PM, CP | 8 | YouTube shows only the first link next to Subscribe. 20/24 creators point it at their own offer. The median is 3 links in total. |
| Start-here path on Home and playlists | Home has a start-here or best-of shelf and on-topic playlist shelves. Public playlists are all on the channel's topic, and off-topic legacy items are not on display. | PM, CP | 10 | YouTube allows up to 12 Home sections, including playlist sections. 10/24 creators label a starting shelf. The creator's Home shows only Videos and Posts, and 4 of his 5 public playlists are off-topic. |
| Paths from videos to the channel | Every long video has an end screen with Subscribe and a next video. Every Short has a related-video link to the matching long video. A watermark is set. | PM, CREATOR | 10 | YouTube offers end screens, the watermark and Shorts related videos as subscribe and long-form paths. The creator's Shorts drew 206 views and 0 subscribers in 90 days, and end screens drove 1 view. Unmeasured on creator channels, because the API does not expose them. |
| Pinned comment on each new long video | The creator's own comment pinned on every long video, with one clear next step (a question, or the one link). | PM, CP | 6 | YouTube says the pin is what viewers see first. 11/24 creators pin, and 25 of 27 creator pins carry a link. Pinning needs advanced features. |
| Replies and hearts | Every substantive comment on the last 3 videos has a reply or a heart within a few days. | PM, CP, CREATOR | 8 | YouTube says hearts and replies notify the commenter and build loyalty, but makes no growth claim. The creator median reply share is 20% (44% on small channels). The creator answered 1 of 3 comments on the memory video and hearted 1. |
| Upload cadence | Long videos and Shorts arrive at a rhythm the creator can keep and states on the banner. No 30-day gap. | CP (weak PM) | 6 | No YouTube threshold exists. Big channels post a median of 9 long videos in 30 days, but the range runs from 2 to 23. YouTube's subscription-source report shows Subscriptions-feed unsubscribes, which can reflect upload frequency, and its banner tips suggest stating the schedule. |
| Posts in use | At least one Post a week (poll, image or quiz) tied to the current video or Short. | PM, CP | 6 | No subscriber threshold. Posts reach the home and Subscriptions feeds, and image posts can reach the Shorts feed. 12/24 creators posted in the last 30 days, and the creator did 2 in 30 days. |
| Banner | 2560 x 1440 with all text inside the 1235 x 338 safe area at 2048 x 1152. Says what the channel is, and the schedule if there is one. | PM, CP | 6 | These are YouTube's own specs and tip. 21/24 creators have a banner. The creator's banner was not checked against the safe area (no images in this study). |
| Profile picture | Square, readable at 98 x 98, and the same image as the other platforms. | PM | 4 | It renders at 98 x 98 beside every comment. YouTube advises keeping branding consistent on and off YouTube. |
| Handle | 3 to 30 characters, readable, and the same as or close to the other platforms' handles. | PM | 4 | The handle is the URL and shows in comments, Shorts and mentions. Readability and consistency are judgement calls with no YouTube data. |
| Advanced features on | Studio > Settings > Channel > Feature eligibility shows advanced features. | PM | 4 | Pinned comments, Shorts related videos and clickable description links all depend on it. |
| Business contact email | A checked email in Contact info. | PM | 2 | YouTube provides it for business enquiries. Not measured on creator channels. |
| Keyword descriptor in the channel name | Question for the creator | none (CP leans against) | 0 | No YouTube source says channel names feed search. Only 1/17 big channels add a descriptor, against 5/7 small ones. |
| Channel keywords | Question for the creator | PM (no stated effect) | 0 | YouTube documents the field but states no effect. 20/24 creators fill it in. It costs nothing to keep. |
| Thumbnail legibility on the Videos and Shorts tabs | Question for the creator | none in this study | 0 | No images were analysed, and YouTube's search page does not cover channel-tab thumbnails. |
| **Total** | | | **100** | |

## Scoring

- Score each item 0 to its weight from what is visible now, and write one line of evidence per item. An item that can't be checked is "not checked" and is left out of the total (report the total out of the checked weights).
- The score is a checklist of fixes in order of points lost; the outcome number above is the result that tells whether the fixes worked. Re-score monthly and after any profile change, and compare the outcome at +7 and +28 days.

## Limits

End screens, cards, the watermark, Shorts related-video links and the returning-subscriber featured video aren't in the API: check them in Studio. Comments need the in-app browser (Studio, Unresponded filter) because `youtube-own` is read-only without the comment scope.
