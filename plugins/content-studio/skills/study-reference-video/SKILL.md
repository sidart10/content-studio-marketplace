---
name: study-reference-video
description: "Measure how one reference video was edited and write a recipe from it. Fetches a temporary local copy (yt-dlp) of a Reel, TikTok or YouTube video, or reads a local file, runs the local edit forensics (cuts, camera motion, on-screen text), measures cut cadence and a pace histogram, makes a contact sheet, and writes recipe.json and recipe.md that name the devices by edit-devices lexicon id, split into have, need and needs-probe against the studio's status. The media copy is deleted after unless kept. A billed Gemini breakdown runs only with --gemini and the creator's OK on cost, and never on family footage. Use when the creator shares a reference reel, TikTok or YouTube link and asks how it was edited, what its pacing is, or for a recipe to edit like it. Not for topic or creator research (research-creator-content, research-short-topics), whole-creator edit studies over many videos (research-creator-content edit_forensics.py), or making the graphics (make-motion-graphics)."
---

# Study a reference video

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

One video in, one recipe out. The creator shares a reel, a TikTok or a YouTube link ("how was this edited?", "I want my
recap to feel like this") and gets the numbers, the devices by their lexicon names, and which of them the studio
can already build.

## When to use it, and when not

- Use it for one reference (or a handful, one call each) when the question is how it was cut: pacing, joins,
  layouts, captions, camera moves, look.
- A whole creator's style over many videos is a creator study: `research-creator-content` "Edit-style studies"
  (`tools.research.references.edit_forensics` extract, embed, motion, ocr, cluster, report). This skill reuses the same stages for one video.
- What a creator talks about, or what to make next, is `research-creator-content` or `research-short-topics`.
- Building a graphic the reference has (a map, a title, a callout) is `make-motion-graphics`; log the technique as a
  graphics bank swipe first (`../make-motion-graphics/references/reference-intake.md` step 5).

## Rules

- **Analysis only.** Learn the technique, never copy the footage, sequence, layout, type or music. The media and its
  frames are study material, never assets, never re-uploaded, and stay out of the footage bank.
- **Temporary copy.** A URL is downloaded into a temp folder and deleted at the end, with its frames. `--keep` moves
  them into `<out>/raw/`, which the script git-ignores (it writes `<out>/.gitignore` with `raw/` and checks it). A
  local file passed in is never moved or deleted. The contact sheet goes to `<out>/raw/contact-sheet.jpg`.
- **No logins.** yt-dlp runs without cookies. If a video needs a login, watch it in the in-app browser instead (free
  visual pass); never export cookies or tokens.
- **Gemini is billed.** `--gemini` runs `tools/editing/longform/analyze_reference_gemini.py` (a few cents per
  reel, about $1 to $2 for 30). Ask the creator about the cost first, and run it through your workspace secret wrapper (or `cs keys`). A public
  YouTube URL goes to Gemini as a link, with nothing uploaded.
- **No Gemini on family footage.** `--gemini` is refused with `--family` and for any local file under
  `<projects>`, `~/Pictures`, `~/Movies` or `/Volumes`: a third-party model needs the shoot's consent, which
  this skill does not check. Running the local forensics on it in a cloud session is fine (AGENTS.md, Media: private,
  never public, never plain git).

## Steps

1. Pick the study folder. For a creator, `<banks>/research/creator-studies/<yyyy-mm>-<slug>/<video-id>/`;
   for a one-off, `<banks>/research/creator-studies/<yyyy-mm>-references/<video-id>/`.
2. Run it (free, local):
   `python3 -m tools.research.references.study_reference <url|file> --out <folder>`
   Options: `--keep` (keep the copy and frames), `--fps 2` (frame sampling), `--no-motion`, `--no-ocr`.
   With the creator's OK on cost: `python3 -m tools.research.references.study_reference <url> --out <folder> --gemini
   [--gemini-prompt vlog]` (`vlog` for 16:9 vlogs and travel films, `reel` for vertical).
3. Look at the contact sheet yourself before trusting a number (one frame per shot). Same-background cuts, flashes
   and low saturation are hints, not proof; that is why they sit in needs-probe.
4. Tell the creator the recipe in plain words: the pace (cuts per minute, median shot, the histogram, where the bursts are),
   the devices the studio has (with their owner skill and recipe page), the ones it would need, and what to check by
   eye. Device names are lexicon names; `lex:<id>` is the lexicon row id (`studio.i`).
5. If the creator wants a device the studio does not have, it is a request, not a build: name its owner and effort from the
   lexicon and wait for his go. Techniques worth keeping go into the graphics bank as swipes (rights:analysis-only).

## Output

`<out>/recipe.json` and `<out>/recipe.md`, plus `<out>/forensics/` (the cut list, motion and OCR measurements) and
`<out>/raw/contact-sheet.jpg`. What each number means, and how evidence maps to lexicon devices, is in
`references/recipe-format.md`.

## Check

`python3 -m tools.research.references.study_reference --self-test` builds a synthetic clip
with known cuts and checks the cut times (within 0.1 s), the pace histogram, the montage burst, the device names, that
no media is left behind, and that Gemini is refused for family footage. No network, no cloud.
