# Platform rules (recorded 2026-10-10, posting limits 2026-10-18; re-check before relying on a number)

| Platform | What we make | Size | Limits and link rules |
|---|---|---|---|
| X | Threads, single posts, up to 4 images, vertical clips | Images 1080×1350 work; clips 1080×1920 | No 280-character limit on the creator's account (the creator, 2026-10-12). Write posts and video captions as full multi-paragraph explanations, like the Instagram and TikTok captions. A video caption carries the video itself; the full-video link (and any other link) goes in a self-reply, not the body (post-formats `x-post.md`, `x-long-post.md`). No follow line (the creator, 2026-10-18: post-formats README rule 9 applies on X too). Never trim to 280 characters or cut to a teaser unless he asks. A repo episode (Open Source You Should Know) is the exception: one short lowercase line, the keyword reply line and the link as a queued first reply (post-formats `x-post.md` "Repo episodes"). In a thread, the link goes in the last post, a reply under the others. Through configured transport (`tools.posting.post_content`) X takes text only: threads (no reply chaining), images and X Articles go out by hand from a paste-ready file, and the live link is recorded with `python3 -m tools.posting.releases record`. |
| LinkedIn | Text posts, PDF document carousels, vertical clips | PDF pages 1080×1350 | About 140 characters show before "see more". Link in the first comment, added by hand: `tools.posting.post_content` has no first-comment step. Up to about 3,000 characters. Images through `tools.posting.post_content` take 2-20, so a single image goes by hand. |
| Instagram | Carousels, single images, Reels | Feed 1080×1350 (4:5) is the tallest feed size; Reels 1080×1920 | Carousels: 2-10 images (Instagram allows 20, but `tools.posting.post_content` posts 2-10; keep to 10). Single images aren't in `tools.posting.post_content` yet; the creator posts them by hand. Captions have no clickable links ("link in bio"). About 125 characters show before "more". Alt text under Advanced settings. |
| TikTok | Photo posts, vertical clips | 1080×1920 preferred; 4:5 shows with bars | Use the same clip as Reels and Shorts. Make 9:16 slide versions if bars look wrong. |
| YouTube | Shorts, community posts | Shorts 1080×1920 | Shorts can link to the full video in the YouTube app. Community posts take an image and text. |

No hashtags on any platform (the creator, 2026-10-11).

Nothing here grants posting authority. Uploading and scheduling stay with `publish-video` after the creator's explicit `send it`.
