---
status: locked
project_id: VID-2026-12-local-ai-stack
skill: write-short-script
creator: Maya Lin (Nova Studio)
format: youtube-short
lane: demo
funnel_stage: tofu
visual_style: editorial
target_seconds: 45
spoken_words: 116
words_per_second: 2.58
claim_ledger: research/angle.md#claim-ledger
locked_by: Maya Lin
locked_at: 2026-12-04
---

# Zero Dollars in Subscriptions

**Promise:** See the four free tools that made this exact Short, file by file.

## Beat Sheet

| Beat | Intent | Visual intent | Target | Spoken line | On-screen text (<= 6 words) | Claims |
|---|---|---|---|---|---|---|
| B01 | hook | `screen` | 0.0-8.5 s (8.5 s) | Zero dollars in subscriptions. That's what this Short cost. Four free tools made every frame, and they all live in one folder. | `$0 in subscriptions` | C1 |
| B02 | mechanism | `screen` | 8.5-15.5 s (7.0 s) | The script is Markdown. Plain text, so any editor opens it and git shows every word I changed. | `Script = plain text` | C2, C3 |
| B03 | proof | `screen` | 15.5-23.5 s (8.0 s) | The motion graphics are HTML and Canvas. I change one number in the file, rerender, and the chart updates. No keyframes. | `Edit a number, rerender` | C4, C5 |
| B04 | mechanism | `screen` | 23.5-30.5 s (7.0 s) | FFmpeg does the heavy lifting: the cut, the captions, and the loudness, pinned at minus fourteen LUFS. | `Cut, captions, -14 LUFS target` | C6, C7, C8 |
| B05 | turn | `face` | 30.5-38.0 s (7.5 s) | The catch? Setup took me an afternoon. And if your team reviews cuts together live, a hosted editor still wins. | `Cost: one afternoon` | C10 |
| B06 | close | `split` | 38.0-45.0 s (7.0 s) | But once it runs, the whole video is a folder you own. Which subscription would you cancel first? | `Your video is a folder` | C1 |

Total: 45.0 s, 116 spoken words.

## B01 · hook · screen · 8.5s

Zero dollars in subscriptions. That's what this Short cost. Four free tools made every frame, and they all live in one folder.

[Frame one is the result: the project folder tree fills the frame, Maya in a small corner window, mid-sentence. "$0" lands on "Zero".]

## B02 · mechanism · screen · 7s

The script is Markdown. Plain text, so any editor opens it and git shows every word I changed.

[`scripts/script.md` open in a plain editor, then a `git diff` with one changed word highlighted green.]

## B03 · proof · screen · 8s

The motion graphics are HTML and Canvas. I change one number in the file, rerender, and the chart updates. No keyframes.

[Top: scene file, cursor changes `42` to `68`. Bottom: the bar grows on the rendered frame.]

## B04 · mechanism · screen · 7s

FFmpeg does the heavy lifting: the cut, the captions, and the loudness, pinned at minus fourteen LUFS.

[Terminal runs `cs media mix-audio`; the real master's measured integrated loudness and true peak type out. Chip reads "target".]

## B05 · turn · face · 7.5s

The catch? Setup took me an afternoon. And if your team reviews cuts together live, a hosted editor still wins.

[Full face, punch-in 1.0 to 1.12 on "still wins". No graphics: the honesty beat stays human.]

## B06 · close · split · 7s

But once it runs, the whole video is a folder you own. Which subscription would you cancel first?

[Folder tree returns, now with `exports/master/` filled. Question sits as on-screen text through the last frame.]

## Alternate Opening Hooks (B01 only; body and close unchanged)

| ID | Theme | Line | Words | Est. |
|---|---|---|---|---|
| H2 | Ownership | If your video app shut down tonight, could you still open last month's edit? Mine's just a folder of text files. | 21 | 8.0 s |
| H3 | Speed | I changed one number in a text file and this whole graphic redrew itself. Here's the free stack behind it. | 20 | 8.0 s |
| H4 | Honest cost | Here's every tool behind this Short. All four are free. The setup cost me one afternoon, and I'd do it again. | 21 | 8.0 s |

Why H1 is the default: it states the result in the first 1.5 seconds with a number, and the number is shown on the first frame. H2 is the best split-test partner (different theme, same length).

## CTA

- **Type:** comment question
- **Placement:** last line
- **Text:** "Which subscription would you cancel first?"

## Lock checks

- [x] Result lands inside 2 s ("Zero dollars in subscriptions" ends at about 1.5 s)
- [x] Every factual line maps to a claim ID in `research/angle.md`
- [x] Caveat sits in its own beat, said once (B05)
- [x] No production words spoken aloud (no "overlay", "B-roll", "cut to")
- [x] On-screen text is 6 words or fewer per beat
- [x] Spoken words 116 in 45 s (2.58 w/s), inside the 110-125 band
