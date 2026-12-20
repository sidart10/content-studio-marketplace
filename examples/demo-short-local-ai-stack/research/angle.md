---
project_id: VID-2026-12-local-ai-stack
phase: research
skill: research-video-angle
status: angle_approved
approved_by: Maya Lin
approved_at: 2026-12-02
---

# Angle Brief: The local AI creator stack

## Core Take (creator's words, verbatim)

> "I stopped paying for four editing subscriptions and nothing got worse. My whole Short is a folder: Markdown for words, HTML for motion, FFmpeg for the cut. I want people to see the actual files."

## Three-Line Spine

1. **Subject:** A 45-second vertical Short made end to end with four free, local tools.
2. **Stakes:** Every part of the video stays an editable file the creator owns, with no monthly plan in the render path.
3. **Turn:** It costs an afternoon of setup, and hosted tools still win at live team review.

## Angle Comparison

| Field | Option 1 (Creator intent) | Option 2 (Sharper mechanism) | Option 3 (Higher-stakes reframe) |
|---|---|---|---|
| **One-sentence promise** | See the four free tools that made this exact Short, file by file. | Learn why graphics written in HTML re-render faster than graphics dragged on a timeline. | Find out what happens to your video archive when a hosted editor changes its plans. |
| **Audience tension** | Creators stacking monthly tools they barely use. | Motion edits that take an hour for a one-number change. | Fear of losing old projects. |
| **Concrete mechanism** | Markdown script, HTML/Canvas motion, FFmpeg assembly and loudness, one CLI tying it together. | A graphic is a function of its data: edit `value: 42`, rerender, done. | Export formats and account terms of named vendors. |
| **Proof available** | `seen_running` (illustrative fixture in this demo), `stated_by_docs` (FFmpeg, MDN, CommonMark) | `seen_running` (rerender demo), `stated_by_docs` (MDN Canvas) | `said_by_others` only; vendor terms change and vary by plan |
| **Stakes & payoff** | Viewer can copy the folder layout today. | Viewer saves time on every revision. | Viewer feels worried, then has nothing to do. |
| **Visual proof anchor** | The real folder tree, terminal output, the rendered frame. | Side-by-side: text edit on the left, frame updating on the right. | Screenshots of terms pages (static, hard to read on a phone). |
| **Likely title territory** | "This Short cost $0 in subscriptions" | "I edit motion graphics in a text file" | "Your editor owns your videos" |
| **Score (out of 40)** | **35/40** (Proof: 5/5) | 30/40 (Proof: 4/5) | 26/40 (Proof: 2/5) |
| **Truthfulness gate** | Pass | Pass | **Fail**: cannot be said accurately without naming vendors and generalizing their terms |
| **Biggest risk** | "Zero dollars" reads as "zero cost". Fix: the turn beat names setup time and hardware. | Narrow; loses viewers who don't make graphics. | Fear-led framing with weak proof. |

### Scorecard (1-5 each)

| # | Dimension | Option 1 | Option 2 | Option 3 |
|---|---|:-:|:-:|:-:|
| 1 | Audience Pain / Tension | 4 | 3 | 5 |
| 2 | Novelty / Freshness | 3 | 4 | 3 |
| 3 | Specific Promise | 5 | 4 | 3 |
| 4 | **Proof & Primary Sources** (hard gate, reject < 3) | **5** | **4** | **2** |
| 5 | Stakes / Why Now | 4 | 3 | 5 |
| 6 | Visual / Demo Potential | 5 | 5 | 2 |
| 7 | Creator Advantage | 5 | 4 | 2 |
| 8 | Packaging Range | 4 | 3 | 4 |
| | **Total** | **35** | **30** | **26** |
| | **Gate result** | Pass | Pass | **Rejected** (Proof 2 < 3, Truthfulness fail) |

## Winning Angle

**Option 1.** "This Short cost zero dollars in subscriptions. Here are the four free tools that made it, file by file."

Why it wins: highest total, top proof score, and every claim can be shown on screen from the project itself. Option 2's rerender demo is kept as beat B03 inside Option 1 instead of a separate video. Option 3 is rejected at the gate; its honest core ("you own the files") survives as the close.

## Claim Ledger

Every material claim in the script maps to one row.

> **Illustrative demo fixture:** Maya Lin and Nova Studio are fictional, and this sample folder ships text artifacts only (no real MP4, audio, or `visuals/scenes/stack-bars` scene files). The `seen_running` rows below are illustrative demo fixtures showing the exact evidence format a real project records once those files exist locally.

| ID | Claim (as used in the script) | Tag | Primary source | Script usage |
|---|---|---|---|---|
| C1 | No paid subscription sits in this Short's render path: FFmpeg, a browser, a Markdown editor and the GNU AGPLv3-licensed `cs` CLI. | `seen_running` | This project's `content-manifest.yaml` tool list; FFmpeg is free and open source per https://ffmpeg.org/about.html | First person, folder tree shown on screen (B01) |
| C2 | Markdown is a plain-text format, readable in any text editor. | `stated_by_docs` | CommonMark spec: https://spec.commonmark.org/ | Spoken plainly, source chip on screen (B02) |
| C3 | Git shows line-by-line changes to text files such as `script.md`. | `seen_running` | `git diff scripts/script.md` on this project; reference: https://git-scm.com/docs/git-diff | Terminal capture (B02) |
| C4 | A browser can draw animation frame by frame on an HTML Canvas and record it as a video stream. | `stated_by_docs` | MDN `requestAnimationFrame`: https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame and MDN `captureStream`: https://developer.mozilla.org/en-US/docs/Web/API/HTMLCanvasElement/captureStream | Spoken plainly, source chip (B03) |
| C5 | Changing one value in the scene file and rerendering updates the graphic with no keyframe edits. | `seen_running` | `cs motion render visuals/scenes/stack-bars -o assets/motion/stack-bars.mp4 --fps 30` run before and after editing one value | Split screen: text edit and new frame (B03) |
| C6 | FFmpeg's `loudnorm` filter normalizes audio to an EBU R128 loudness target, including integrated loudness and true peak. | `stated_by_docs` | https://ffmpeg.org/ffmpeg-filters.html#loudnorm | Spoken plainly (B04) |
| C7 | FFmpeg's `subtitles` filter burns an SRT caption file into the picture. | `stated_by_docs` | https://ffmpeg.org/ffmpeg-filters.html#subtitles | Shown, not spoken (B04 visual) |
| C8 | Around -14 LUFS integrated is the playback reference many engineers measure on YouTube. | `said_by_others` | Loudness Penalty measurements: https://www.loudnesspenalty.com/ (not stated in YouTube's own docs) | Used as a mix target only; on screen as "target", never as "YouTube requires" |
| C9 | YouTube's recommended upload settings list H.264 video and AAC-LC audio in an MP4 container. | `stated_by_docs` | https://support.google.com/youtube/answer/1722171 | Pre-publish checklist only |
| C10 | Setup took one afternoon. | `seen_running` | Maya's own setup log for this machine | Caveat beat, first person (B05) |

### Unresolved risks

- `unverified_gap`: "Hosted editors only export the rendered video, not an editable project." Some do, some don't, and it changes by plan. Not used in the script.
- C8 is a widely reported measurement, not a platform rule. The script says "minus fourteen LUFS" as Maya's target and the on-screen chip reads "target".
- C10 depends on the machine and the person. The line says "took me", not "takes".
