# transit-map engine (canvas form)

The drawing engine for the transit-map style. Ported from Lemo-Opuscar's `styles/transit-map/` at commit `8ca0dd8`
(MIT; `LICENSE` here, credit in `studio-plugin/THIRD_PARTY_NOTICES.md`). None of the original's scripts were run.

| File | Kit | What it holds |
|---|---|---|
| `lib.js` | v1 | `window.TMLIB`: interpolation, easing, seeded random, monotone keys (the original's `core/lib.js`) |
| `plane.js` | v1 | `window.TMPlane`: the WebGL2 pass that lays the ink on procedural paper on a dark table under a perspective lens, with raking light, sheen, depth of field, vignette and grade (the original's `gl.js`) |
| `film.js` | v1 | `window.TMFilm(NET, DATA)`: network build, growth phases, labels with paper halos, levels of detail, the camera, drawing, interchanges that fall, trains, the counter (`odometer`) and the station plate (`makeSign`, `standingSign`); `TMFilm.net(G, ST, LINES, WATER, LINKS)` describes a network (the original's `film.js`, `net.js` helpers and `timeline.js` props) |
| `map.js` | v0 (round 1, superseded) | the flattened 2D engine of round 1, kept for the round-1 card only |

Kit: `<brand>/styles/transit-map-v1-9x16/DESIGN.md` (every difference from the
original and why). Worked example: `workspace/4-Resources/research/motion-system/2026-11-23-lemo-opuscar-review/practice/transit-map/assets/motion/transit-map-lineage-openai-v2/engine/`.

## Use it in a graphic

1. `mmg new ... --form canvas`, then copy `lib.js`, `plane.js`, `film.js` and `LICENSE` into the spec's `engine/`
   folder, with `Inter-Variable.ttf` (and its OFL text) from `tools/motion/runtime/fonts/` in `engine/fonts/`.
2. A page has two canvases (`#gl`, `#ov`), loads the three scripts, then its network and its direction:
   ```js
   const film = TMFilm(NET, DATA);                    // DATA: DUR, SHEET, PHASES, camera(t), hooks (film.js DEFAULTS)
   window.render = t => film.render(t);
   window.TEXTS = film.texts;                         // the words printed at t, for the probe's reading check
   window.canvasReady = TMFilm.fontsReady().then(() => { film.start(gl, ov); film.render(0); });
   ```
3. For phone-width reading set `TYPE` (printed sizes, 1.7 in the kit), `focusCut` (0.9), `nameFade` (0), `nameSize`
   (20), `secondColor` (`#2a2824`), `secondScale` (1.15-1.3), `secondWeight` (600) and `labelGap` (14); give counter
   rows `spin: .5`; cut counters and plates in and out (see the worked example).
4. Set `form_params.engine_credit` to "Lemo-Opuscar by Lemomo (LemoLab), code under MIT, changed (8ca0dd8)" and
   `license` to "MIT".

## How the WebGL pass passes the canvas checks

The checks render in software WebGL (SwiftShader), where the original's pass is deterministic: no time-based noise, a
seeded paper texture, `preserveDrawingBuffer: true`, device scale one. What had to change is listed in each file's
header: font sizes snap to whole pixels (a fresh page and a warm page rasterised fractional sizes differently), the ink
canvas is one fixed 3072 px CPU-backed canvas and every draw ends with a one-pixel read (hundreds of seeks inside one
task otherwise piled up uploads until the software GPU dropped the context). Two probe fixes made the probe measure
canvas pages at all (`tools/motion/runtime/probe.js`): it waits for the canvas host's `__hf.buildReady`, and it reads
the words a canvas page prints through `window.TEXTS(t)`.

## The reading contract (`TEXTS`)

`film.texts(t)` returns the words printed at `t` as `[{id, text, x, y, w, h}]` in frame pixels (it draws `t` first if
that was not the last frame drawn). Station names, people's names under the line bullets, the cartouche, the station
plate (while its blur is 2 px or less) and every held counter value register themselves as they are drawn (`regW` in
sheet space, `regS` in screen space); a word drawn at under half opacity, off the frame or shorter than its minimum
height is not listed, because it cannot be read. Not yet listed: the bullets' initials and the counter's row labels
and units. With `window.TEXTS = film.texts` on the page,
the probe holds each listed word to the same reading-time and in-frame rules as DOM text. A canvas page without `TEXTS`
reports its reading check as `not_checked`, never as a pass (contract: `tools/motion/runtime/assets/canvas-page.js`).
