---
project_id: VID-2026-12-local-ai-stack
platform: youtube
skill: package-video
format: youtube-short
status: packaging_approved
approved_by: Maya Lin
approved_at: 2026-12-08
---

# YouTube metadata

## Title and cover pairs

The title and the cover text say different things: the cover carries the result, and the title adds what the video gives you.

| ID | Title (60 characters or fewer) | Chars | Cover text (4 words or fewer) |
|---|---|---|---|
| T1 (default) | This Short Cost $0 in Subscriptions | 35 | `$0 STACK` |
| T2 | The 4 Free Tools Behind This Short | 34 | `ONE FOLDER` |
| T3 | I Edit Motion Graphics in a Text File | 37 | `NO KEYFRAMES` |

Default pair: **T1 + `$0 STACK`**. The number on the cover matches the number in the first second of the video, so the click and the hook agree.

## Cover concept

- **Frame:** the real folder tree from B01 filling the frame, dark editor theme, four tool icons in a column on the right third (clear of the right-rail buttons).
- **Text:** `$0 STACK` in heavy sans, 180 px, top third, inside `[150, 260, 930, 560]`.
- **Face:** none. The idea carries it; Maya's face is already in the first frame of the video.
- **Check:** readable at 120 px wide on the Shorts shelf.

## Description

Every frame of this Short came from four free tools: Markdown for the script, HTML and Canvas for the motion graphics, FFmpeg for the cut, captions and loudness, and a small open-source CLI to run the steps.

The honest cost: one afternoon of setup. If your team reviews cuts together live, a hosted editor is still the better pick.

Sources:
FFmpeg loudnorm filter: https://ffmpeg.org/ffmpeg-filters.html#loudnorm
Canvas captureStream (MDN): https://developer.mozilla.org/en-US/docs/Web/API/HTMLCanvasElement/captureStream
CommonMark spec: https://spec.commonmark.org/

Folder layout: novastudio.dev/local-stack

#shorts #ffmpeg #creatortools

## Chapters

Shorts players don't show chapters. These timestamps go in the pinned comment so viewers can jump on desktop, and they carry over to a long-form version if one gets made.

```
0:00 The $0 stack
0:08 Script in plain text
0:15 Motion from a text file
0:23 FFmpeg: cut, captions, loudness
0:30 The honest cost
0:38 A folder you own
```

## Hashtags

`#shorts #ffmpeg #creatortools` (three, all in the description; none in the title).

## Upload settings

- Visibility at upload: `unlisted` (the `cs publish youtube` default) until the creator says go.
- Made for kids: no.
- Altered or synthetic content: no. Real voice, real screen captures, code-rendered graphics.
