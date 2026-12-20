# Sketchnote 9:16 kit (sketchnote-9x16-v1)

The sketchnote Short page kit (9:16). Neutral starter SFX and objects replace private assets on export. The grammar is `../../references/sketchnote-9x16-v1.md`; the style record is `<brand>/styles/sketchnote-v1-9x16/`.

| Path | What it is |
|---|---|
| `page-assets/` | Copied into every page's `assets/`: `sk.js` (paper, ink, labels, stamps red/green/amber/grey, tape strips, pen paths, waveforms, timeline helpers draw/slam/punch/hit/rise/inkIn, camera `camAt`), `tape.js` (the cassette with a lettered label and FAIL/PASS/CLOSE/MEH stamps), vendored GSAP 3.14.2 and Architects Daughter (OFL) |
| `objects/` + `objects.json` | Reusable generated objects (cassette, reel, stopwatch, sticky, phone, magnifier, padlock, tape deck and its hubs, mic) with provenance, checksums and the prompt template for new ones |
| `sfx/` + `CREDITS.md` + `sfx.json` | The sound-hit set (stamp, click, key, chime, ping, pop) with source and licence per file; hits only where something lands, never on strokes. Pen, pen click, reel whir and whoosh are retired in `sfx/_retired/` |
| `templates/full`, `templates/top-panel` | Starter pages: hero on screen at frame 0, key word punch-up, verdict stamp, camera push; `cues.json` and `sfx.json` starters |
| `tools/` | Copied into each page's `assets/tools/`: `zones.py` (safe-zone geometry and frame scan), `sheet.py` (contact sheet), `cues_from_whisper.py` (cue times from whisper word times), `cutout.py` (cut generated objects off white) |
| `hyperframes.json` | Hyperframes project file copied into each page |

## Use

```sh
S=studio-plugin/skills/design-explainer-motion/scripts
python3 $S/new_short_page.py workspace/1-Projects/<VID>/assets/motion/<page-id> --kind full --objects cassette-cut,reel --line "..." --duration 3.6
python3 workspace/1-Projects/<VID>/assets/motion/<page-id>/assets/tools/cues_from_whisper.py <whisper.json> <page>/cues.json --line "..." --narration <file> --duration 3.6
python3 tools/editing/longform/hidden_code_check.py <page>/index.html
.venv/bin/python $S/build_short_page.py <page> --stills 0,1.5,3     # <id>-picture.mp4, <id>-sfx.wav, mix-report.json
.venv/bin/python $S/check_short_page.py <page>                      # QA gate; fix every error before Sid sees it
.venv/bin/python <page>/assets/tools/sheet.py <page> <page>/stills/sheet.png
```

A page owns its copy of the kit (`assets/KIT.json` lists versions and checksums), so changing this folder never alters an approved page. `new_short_page.py <page> --refresh-kit` moves one page to the newer kit, only when Sid wants that.

### Stroke handwriting

New pages write in stroke order by default (Sid picked it in the A/B, 2026-11-24): the templates load both assets and set `window.SK_WRITE_DEFAULT = {mode:"strokes", wobble:true, fps:30}`, so a plain `SK.write(tl, sel, t, dur)` draws strokes. Pass `{mode:"clip"}` for the old reveal. Pages made before this keep their own copy of the kit and do not change.

On a page without the default, load both assets before building a timeline that uses stroke handwriting.

```html
<script src="assets/handwriting-glyphs.js"></script>
<script src="assets/handwriting.js"></script>
```

Pass the start time and the time available before the spoken cue. Use the render's frame rate when enabling wobble. The pencil lifts at the cue and stays silent throughout.

```js
SK.write(tl, "#heading", start, spokenCue - start, {mode:"strokes", wobble:true, seed:11, fps:30});
```

Without `SK_WRITE_DEFAULT`, the four-argument call uses the original clip reveal. Stroke mode covers the kit's regular-weight uppercase lettering, digits, and common punctuation, including `<br>` lines and a single `.hl` wrapper. Labels with unsupported characters or markup use the clip reveal for the whole label. Wobble defaults off. When enabled, each line shifts by less than one pixel using a seeded position held for two frames. Set the composition's `data-duration` to have the wobble continue through the hold.

The glyphs use the bundled Architects Daughter outlines and hand-traced stroke guides. Regenerate them with `python -m tools.motion.explainer.build_handwriting_glyphs` in a Python environment with FontTools and Brotli. The render uses the compiled paths directly.

## Changing the kit

Improve it in place and keep the symbols Sid approved (the cassette, the stamps, the lime highlighter). Add an object only with its provenance in `objects.json`; add a sound only with its source and licence in `CREDITS.md` and `sfx.json`. Run `check_short_page.py --self-test` after any change to `tools/zones.py`, and change `plan-short-visuals/references/vertical-layouts.md` with it.
