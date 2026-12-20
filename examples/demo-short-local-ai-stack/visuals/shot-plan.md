---
project_id: VID-2026-12-local-ai-stack
skill: plan-short-visuals
visual_style: editorial
lane: demo
canvas: 1080x1920
fps: 30
captions: band
script: scripts/script.md (locked 2026-12-04)
approved_by: Maya Lin
approved_at: 2026-12-05
---

# Shot Plan: Zero Dollars in Subscriptions

## Frame rules

- **Safe box:** `[96, 220, 984, 1580]`. No text or UI past `x > 930` between `y 900..1580` (right-rail buttons).
- **Caption band:** `y 1380..1580` on full-screen and graphic frames. On split frames the caption rides the seam at `y 880`. On the PIP frame (B01) captions sit at `[150, 1000, 930, 1160]`.
- **Shot hold budget:** no static hold longer than **4.0 s**. Each beat below lists its shots; every shot is 4.0 s or shorter, and each change is a real state change (caption updates don't count).
- **Lane check:** `demo` needs 70% or more screen and graphic time. B01-B04 are screen or graphic (30.5 s; the B01 PIP counts as screen), B06 is a 50/50 split (3.5 s): (30.5 + 3.5) / 45 = **76%**. Face-only time is the turn beat alone.
- **Type:** on-screen text at 96 px cap height or larger for `text-punch` shots, 64 px minimum elsewhere. Checked at phone size on the contact sheet.

## Beat Plan

| Beat | Time | Layout | Picture sentence (sound off) | Shots (each <= 4.0 s) | Scene job | Asset route |
|---|---|---|---|---|---|---|
| B01 | 0.0-8.5 | `face-pip-screen` (PIP bottom-left `[96, 1180, 456, 1540]`) | A project folder unfolds file by file while a big "$0" stamps over it. | S1 0.0-3.0 "$0" stamps on tree · S2 3.0-6.0 tree expands, four tool icons slide in · S3 6.0-8.5 tree collapses to one folder, PIP scales 1.0 to 1.1 | `source` | HyperFrames (tree + stamp), FFmpeg (PIP composite) |
| B02 | 8.5-15.5 | `full-screen` zoom | A plain script file gets one word changed, and git paints that word green. | S4 8.5-11.5 `script.md` in plain editor · S5 11.5-15.5 `git diff`, zoom 1.0 to 1.25 onto the green word | `show` | screen-capture (editor + terminal, native 1080x1920 window) |
| B03 | 15.5-23.5 | `full-graphic-page` (headline `y 240..380`, code panel `y 400..860`, chart `y 900..1360`) | Typing 68 over 42 makes a bar on the chart grow. | S6 15.5-19.0 scene file, cursor on `42` · S7 19.0-21.5 `68` typed, rerender spinner · S8 21.5-23.5 bar grows to 68 | `change` | screen-capture (code), HyperFrames (bar scene, rendered twice) |
| B04 | 23.5-30.5 | `full-screen` pan | One command turns a raw clip into a captioned, level-matched master. | S9 23.5-27.0 terminal runs `cs media mix-audio`, meter needle settles · S10 27.0-30.5 loudness readout types out, "target" chip lands | `show` | screen-capture (terminal), HyperFrames (meter), FFmpeg (real measurement) |
| B05 | 30.5-38.0 | `full-face` | Maya admits the cost straight to camera. | S11 30.5-34.0 full face 1.0x · S12 34.0-38.0 punch-in to 1.12x on "still wins" | `presenter` | camera A-roll, FFmpeg (crop + punch-in) |
| B06 | 38.0-45.0 | `split-graphic-face` 50/50 | The folder from the opening returns, now holding a finished video. | S13 38.0-41.0 folder tree, `exports/master/` fills · S14 41.0-45.0 question text holds, last frame clean for loop | `source` | HyperFrames (tree, reused with new state), FFmpeg (split composite) |

Longest shots: S5, S12 and S14 at exactly 4.0 s. Shortest: S8 at 2.0 s.

## Text placement

| Beat | On-screen text | Box | Size |
|---|---|---|---|
| B01 | `$0 in subscriptions` | `[150, 260, 930, 520]` | 120 px |
| B02 | `Script = plain text` | `[150, 240, 930, 380]` | 72 px |
| B03 | `Edit a number, rerender` | `[150, 240, 930, 380]` | 72 px |
| B04 | `Cut, captions, -14 LUFS target` | `[150, 240, 930, 420]` | 64 px, two lines |
| B05 | `Cost: one afternoon` | `[150, 1180, 930, 1340]` above caption band | 72 px |
| B06 | `Your video is a folder` | `[150, 260, 930, 520]` top panel | 96 px |

## Sound design

Voice sits at the front. Integrated mix target **-14 LUFS**, true peak **-1 dBTP** ceiling (measured on the final MP4, not the WAV).

| Cue | Time | Sound | Peak | Note |
|---|---|---|---|---|
| X1 | 0.05 | low stamp hit | -10 dBFS | on "$0", before the first word ends |
| X2 | 3.0 | soft paper slide x4 | -22 dBFS | one per tool icon, 120 ms apart |
| X3 | 13.2 | keyboard tick | -24 dBFS | the changed word |
| X4 | 21.5 | rising whoosh, 0.6 s | -16 dBFS | bar growth, ducks under voice |
| X5 | 27.0 | meter click | -20 dBFS | readout lands |
| X6 | 30.5 | none | n/a | silence under the turn line; the pause does the work |
| X7 | 41.0 | single soft chime | -18 dBFS | master folder fills |

Music: none. The voice and the cues carry it, which also keeps this Short free of licensing questions.

## Asset routing

| Route | What it makes | Command |
|---|---|---|
| **HyperFrames** (HTML/CSS/Canvas) | Folder tree scenes (B01, B06), bar chart (B03), loudness meter (B04) | `cs motion render visuals/scenes/<scene> -o assets/motion/<scene>.mp4 --fps 30 --contact-sheet visuals/sheets/<scene>.png` |
| **screen-capture** | Editor, git diff and terminal captures in a native 1080x1920 window | Any screen recorder; file to `assets/screen/` |
| **FFmpeg** | Split composites, punch-ins, captions, loudness, final encode | `cs media caption`, `cs media burn-captions`, `cs media mix-audio --target-lufs -14`, `cs media render-short` |

## Coverage check

- [x] Beats cover 0.0-45.0 s with no gaps or overlaps
- [x] Six unique picture sentences, none repeated
- [x] Every asset has an owner route; none left as placeholder at cut time
- [x] No shot over 4.0 s
- [x] All text inside the safe box and clear of the right rail
