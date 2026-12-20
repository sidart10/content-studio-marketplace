---
type: reference
description: The one structure every creator video description follows, in order, with the fixed footer that matches the channel description. Based on a 2026-10-12 read of recent descriptions from Jeff Su, Cole Medin, Matt Wolfe, Tina Huang, 3Blue1Brown, Ali Abdaal, Nate Herk and AI Explained.
---

# Video description standard

Every description uses the same blocks in the same order, so a viewer who reads one knows where everything is in the next. Write it from the locked script and the final cut, in the creator's voice (VOICE.md): first person, plain words, no em dashes, no hashtags.

## What the reference channels do

- The first one or two lines are all most people see ("...more" cuts the rest, and search shows about the first 150 characters). They restate the viewer's problem or the promise in first person. Jeff Su leads with the stakes, Cole Medin with "Pretty much every AI agent I've built...", 3Blue1Brown with one line saying what the video is.
- A short paragraph or a few bullets say what the viewer will learn.
- Chapters sit in their own labelled block.
- Links mentioned in the video are listed with a label for each one.
- Credits (music, animation, sources) are named.
- Every video ends with the same footer of the creator's own links. Matt Wolfe and Tina Huang reuse theirs word for word.

## The structure

```
<Line 1: the viewer's problem or the surprising claim. Max 100 characters. Must make sense alone in search.>
<Line 2: what this video gives them.>

In this video:
- <3 to 5 things they'll learn, each one line>

Chapters
0:00 <first chapter>
...

Mentioned in this video
<Label>: <url>

Credits
Music: "<track>" by <artist> (<library>)
<Other sources, each with its URL>

<Call to action: one or two lines about the next video or the reason to subscribe.>

More from me
Website: https://www.<creator-site>
X: https://x.com/<creator-x-handle>
Instagram: https://www.instagram.com/<creator-ig-handle>/
```

## Rules

- Lines 1 and 2 never repeat the title word for word, and they never promise more than the first 30 seconds can back up.
- Chapters follow YouTube's rules: first at 0:00, at least three, each at least 10 seconds, ascending. Take them from the final cut's word timings.
- Every link opens and says what the label claims. Check them in a browser on upload day (pre-publish checklist item `links_live`).
- Credits follow the licence: copy the exact line a library requires; when none is required, still name the track.
- The "More from me" footer is identical on every video and matches the channel's About links. Change it here first when a link changes.
- Under 5,000 characters (YouTube's limit). Most land under 1,500.
- Save the paste-ready text to `publish/description.txt` alongside the package, so Studio gets exactly what was approved.
