# YouTube Test & Compare

YouTube's built-in A/B test. As of 2026-10, per third-party guides, so confirm in Studio:
- It tests up to 3 thumbnails, and reportedly titles or title+thumbnail pairs too.
- YouTube serves each variant to a share of viewers and applies the winner after about 1–14 days.
- Most sources say it scores on watch-time share, not click-through rate.

## Requirements
- YouTube Studio on desktop.
- Advanced features enabled (identity verification).
- Long-form videos only, not Shorts.
- There is no official API, so this is always a manual step in Studio done by the creator. Never attempt it through an upload adapter.

## What packaging delivers
- Three thumbnails that test **different ideas**, not three outfits of one idea.
  - Each 1280×720 PNG under 2 MB, likeness-approved, checked at phone size.
  - Bottom-right corner kept clear for the duration badge.
- If titles are tested, three titles that each make a claim the video substantiates.
- A Desktop folder with the finals named `A-…`, `B-…`, `C-…`, plus the comparison sheet.

## The creator's steps in Studio
1. Upload the video, keep it private or unlisted, and set thumbnail A.
2. On the video's Details page, click **Test & Compare** beside the thumbnail, then add B and C. Add title variants if offered.
3. Publish, or schedule, which is the creator's own action.
4. After the test ends, note the winner and its watch-time share. `measure-video-performance` records it with the 7-day checkpoint.
