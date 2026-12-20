# Sketchnote 9:16 v1 (Shorts graphics grammar)

The creator picked this look on 2026-10-12 from a four-way bake-off (sketchnote, kinetic type, AI frames + video, 3D) on the hook of `VID-YYYY-MM-example`. It replaced one-pass agent pages he called "extremely mediocre", and the rebuilt Short (rough cut v4) got "this one is actually pretty fucking good. I absolutely love it." Use it for every Short's graphic beats until he changes it. Style record: `<brand>/styles/sketchnote-v1-9x16/`.

## Kit and tools (start here)

- `tools/motion/explainer/assets/sketchnote-9x16-kit/`: page code (`sk.js`, `tape.js`), reusable objects with provenance, the SFX set with credits, `full` and `top-panel` templates, and tools (zones, contact sheet, whisper cues, cut-out).
- `python3 -m tools.motion.explainer.new_short_page <VID>/assets/motion/<id> --kind full|top-panel`: a new page with its own copy of the kit.
- `python3 -m tools.motion.explainer.build_short_page <page>`: `<id>-picture.mp4`, `<id>-sfx.wav`, `mix-report.json`.
- `python3 -m tools.motion.explainer.check_short_page <page>`: the QA gate (frame 0, label size, SFX, zones); fix every error before the creator sees the page.

## Reference builds

- Hook (picked): `<projects>/VID-YYYY-MM-example/assets/motion/bakeoff-b1/1-sketchnote/` (index.html, styleframes, receipt.json).
- Full Short in the style: `<projects>/VID-YYYY-MM-example/assets/motion/v2/` (shared `_kit/` with build.py, zones.py, sheet.py and SFX; `_objects/` with generated objects and generation-log.json; one folder per beat with `renders/<b>-picture.mp4`, `<b>-sfx.wav`, `mix-report.json`).
- Approved Short (v4, the one the creator loved): `.../VID-YYYY-MM-example/assets/motion/v4/` (b1-b5 full pages, b6-b7 top panels), assembled by `scripts-build/assemble_v4.py`. Read-only: never re-render these; the kit in the plugin is their promoted copy.
- Assembly of v2: `.../VID-YYYY-MM-example/scripts-build/assemble_v2.py`.

## Grammar

1. **Full frame from frame 0.** Never open on blank paper; the beat's main object is on screen at 0 s and the build adds to it.
2. **One hero object per beat, big.** A generated object (text-free, multiply-blended on the paper; the model and price come from the generation config: `generate menu --job image --video-type sketchnote`. The kit was approved on Nano Banana 2 at $0.08 an image, which is the config's sketchnote default; another model changes the look, so it is the creator's call) plus hand ink. The hero fills about half the frame width or more.
3. **A recurring character.** One object carries across beats (the cassette tape in the voice Short) so the Short reads as one story. Reuse it before adding a new symbol.
4. **Scale contrast for the payoff.** The key word gets a punch-up (about 2.7x, expo.out, about 0.34 s) while the rest recede, then a small camera push (1.0 to 1.07, power3.out).
5. **Stamps, ticks and arrows drawn on** for verdicts (FAIL, PASS, NOT ME, ALMOST, NO). Repetition gets a rhythm (about 0.16 s between hits).
6. **Sound only where something lands.** No sound on handwriting or pen strokes, ever (the creator, 2026-10-13). Soft hits for a stamp, an object or label landing, a key, a counter end: stamp, pop, click, key, ping, chime (kit `sfx/`, credits in `sfx/CREDITS.md`). Pen, pen click, reel whir and whoosh are retired to `sfx/_retired/`, and `tools.motion.explainer.check_short_page` fails a page that uses them (`sfx_pen_scratch`). Each hit 9 to 14 dB under the narration peak; log each event in `mix-report.json`.
7. **Words land on the spoken word.** Time every object to whisper.cpp word timings, not estimates.
8. **Type:** all-caps hand lettering, labels at least 64 px at 1080 wide (smaller reads as grey noise on a phone). Sparse colour: red for fail, lime highlighter for pass or emphasis, ink black.
9. **One style for the whole Short.** No dark UI screens or other looks mixed in; comparisons are drawn too (two tape decks with live drawn waveforms).

## Layout

- Full pages: 1080x1920, art centred inside `[96, 220, 984, 1360]`, no text at x>930 for y 900-1580, y 1380-1580 kept free for burned captions (the v4 caption box sits with its bottom edge at y 1580).
- Split top panels: 1080x960, critical content in y 220-860 (the seam caption box starts at y 880 and QA flags art below 860), seam captions at y 880 of the stacked frame; the twin sits below as a native 1080x960 crop at x 420, y 120 of the 1920x1080 landscape twin (no upscale). A full-face beat uses the 608x1080 crop.
- Captions off on a beat whose page carries its own labels (the hook).

## Process (do not skip)

Two or three still styleframes first, pick with a stated reason, then animate. Render picture and SFX separately; narration is added at assembly. Read frames at the start, middle and end of each beat before showing the creator.

## Known open points

- Full pages leave the bottom band for captions and platform UI; the creator asked for more centred graphics, so centre the art in y 220-1360 and check it on a phone at each review.
- `plan-short-visuals/references/vertical-layouts.md` holds the shared geometry; change both together.
