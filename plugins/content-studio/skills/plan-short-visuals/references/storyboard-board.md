---
type: reference
description: The editable beat-by-beat storyboard board (one claude.ai Design canvas for every video, a page per video, three key frames per beat) and how to add a video to it.
tags: [storyboard, visual-plan, shorts, artifact, design-canvas]
---

# Storyboard board

One editable board for every video: **Video storyboards**, <storyboards-url>
(a claude.ai Design canvas; the creator asked for it on 2026-11-11 after a reel by Ian Tang, studied in
`<banks>/research/creator-studies/2026-11-references/DfmoSUpsDUx/`). The creator moves, resizes, recolours and
retypes elements in the frames, and comments on an element to ask for a change, before anything is rendered.

Never make a second storyboard artifact. A new video is a new page on this one.

## What the board is

- A sketch of each beat's picture. It does not lock a script, approve a visual plan or a generation budget, or change a
  manifest phase. `short-visual-plan.json` stays the plan; when the creator settles a frame on the board, carry it into the plan.
- Broken down by the script's beats, with the script's own beat ids (`B1`, `B2`, `B3.1`), in script order, top to bottom.
- A board may be made from a draft script. Say so in the page's status note, and mark any draft line.

## Layout of a page

- Page id = the project slug without `VID-yyyy-mm-` (`anthropic-ipo`); page name = the working title, short.
- One row per beat, 760 px apart (`y = 760 * row`):
  - a sticky note at `x 0`, `w 320`: `B<n> · <intent> · about <est_seconds> s`, then `SCRIPT:` the beat's exact words,
    `PICTURE:` one sentence on what happens, `ASSETS:` what exists and what is still to get;
  - three frames, 360x640, at `x 400`, `840`, `1280`, titled `B<n> Start`, `B<n> Change`, `B<n> End`. A long beat gets
    more (`Change 2` at `x 1720`, and so on).
- A title note (`kind: title1`) at `y -340` and an orange status note at `x -460`: script state, what is draft, and
  what the numbers come from.
- Files: `project/<page-id>/B<nn>-<Start|Change|End>.dc.html`, each listed in `project/canvas.json` with
  `"page": "<page-id>"`. `project/Main.dc.html` is the blank frame on the "How it works" page; leave it.
- 16:9 long-form uses the same rows with 640x360 frames (pitch 720 across, 480 down), a section title note per chapter.

## A frame

Start from `../assets/storyboard-frame.dc.html` (the blank 9:16 frame with the keep-clear bands).

- Every element is its own absolutely placed `<div>` with inline styles, so the creator can drag and restyle it. No scripts
  that build markup, no single big SVG.
- Use the video's own style kit for colour and type (editorial: `#FAFAF8` paper, `#191714` ink, `#6F685E` graphite,
  one accent `#5B8CFF`, Inter; red `#ff4b3a` only for strike-outs). The board is a sketch of the video, so it uses the
  video's look, not the review page kit.
- Picture in `y 72-452`, source line at `y 452`, caption pill at `y 478` (at most 4 words, the script's words),
  nothing in the top 56 px or below `y 520`.
- Show the thing, not a card of text (`shorts-profile.md`). Start, Change and End differ by what moved.
- Numbers only from the script's claims. A fact not yet read from the source is a bracketed placeholder.
- The creator on camera is the grey figure with an `A-ROLL` label, or a likeness-ledger "yes" photo uploaded as an asset.
  A real page or clip not yet captured is a dashed box that names it.

## Adding a video

Made when the creator asks ("storyboard <video>"); it is not a pipeline step and gates nothing.

1. Read `project/canvas.json` from the artifact (Artifact `read`, `path: project/canvas.json`); it saves a local copy.
2. Lay out the page: `python3 -m tools.planning.visuals.storyboard_page <packet.json> --canvas <that copy> --root <scratch folder>`
   (`--aspect 16x9` for long-form, `--frames Start,Change,Change 2,End` for long beats, `--page-id`, `--name`,
   `--status`). The packet is `short-script.json`, or any JSON with a `beats` list (id, text, intent, est_seconds,
   visual_intent); for a long-form `script.md`, write that list from its beats first. It adds the page, the title and
   status notes, one note per beat with the exact script line, and blank frames, and refuses a page that already exists.
3. Publish `project/canvas.json` with the new frames (`url` above, `root` = the scratch folder).
4. Draw each beat's picture in its frames and fill the note's `PICTURE:` and `ASSETS:` lines, publishing a beat at a
   time.
5. Tell the creator the page name and what is still a placeholder.

The canvas holds 512 files and 40 pages, about 16 ten-beat videos. The script warns at 450 files; when it does, ask
The creator which released videos' pages to retire.

## Changes from the creator

A comment sent to Claude on an element names the frame. Read that file from the artifact first (the creator may have edited it
by hand), change only what he asked, publish that file. Fold what he settled into the visual plan when the plan is
written or revised.
