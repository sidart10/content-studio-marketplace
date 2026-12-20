# stick-explainer engine (canvas form)

The drawing engine for the `stick-explainer-v0-9x16` trial kit
(`<brand>/styles/stick-explainer-v0-9x16/`). Ported from Lemo-Opuscar's
`styles/stick-explainer/demo/` at commit `8ca0dd8` (MIT; `LICENSE` here, credit in
`studio-plugin/THIRD_PARTY_NOTICES.md`). None of the original's scripts were run; only this copy runs.

| File | What it holds |
|---|---|
| `rig.js` | `window.SE`: the 1080x1920 frame, two palettes (the kit uses light only), the safe area and the vertical zones (`ZONES`), paper, skeleton, the even-hose figure, critically damped springs (`simulate`, `grow`, `idle`), curves, type with a safe-area record, the headline with one underlined key word (`headline`), the page contract (`init`, `frame`, `fontsReady`) |
| `world.js` | people in world space (`wJ`), joined hands as one curve (`linkGeo`, `drawGroup`), the blue run along arms, per-person `headCol` and `linkCol` (the protagonist's solid head and blue hand-joins), `alongLink`, props (`note` with `pad`, `tray`, `ground`), the numbered step strip (`steps`), and `camera` (at most three moves, each with a `why`) |

## Use it in a graphic

1. `mmg new <root> <id> --form canvas ...`, then copy `rig.js`, `world.js` and `LICENSE` into the spec's `engine/`
   folder, with `Inter-Variable.ttf` and `Newsreader-Variable.ttf` (and their OFL texts) from
   `tools/motion/runtime/fonts/` in `engine/fonts/`.
2. Write a scene page that loads `rig.js`, then `world.js`, then its own script, and ends with:
   ```js
   window.render = t => SE.frame(t, draw);          // paints the whole frame, resets the seeded random stream
   window.canvasReady = SE.fontsReady().then(() => window.render(0));
   ```
3. Integrate poses once with `SE.simulate(n, target, t0, t1)` (a fixed step from a pre-roll), so `render(t)` only reads
   a table and any seek order gives the same frame.
4. Set `form_params.engine_credit` to "Lemo-Opuscar by Lemomo (LemoLab), code under MIT, changed (8ca0dd8)" and
   `license` to "MIT".

## What changed from the original, and why

| Change | Rule |
|---|---|
| 1080x1920; text boxes measured against x 96-984, y 220-1380 (`SE.violations`) | Shorts safe area and caption band (`<brand>/DESIGN.md`, `plan-short-visuals` vertical layouts) |
| Every spring critically damped; the 20 % pop-in became a critically damped step; no pull-back before a reach; no clasp rebound | craft-canon §4.2 and §11 (no overshoot, bounce or back easing) |
| No paper grain | craft-canon §11 (no visible grain over the whole canvas) |
| Inter and Newsreader; the Chinese font, subtitles and Jost are gone | English only; Sid's type |
| One seeded random stream reset every frame; no clock reads | canvas form contract, determinism lint |
| No sound events | DIRECTOR §16, shorts profile (no sound per action) |
| `camera()` throws on a fourth move or a move without a `why` | DIRECTOR §10, craft-canon §5 |
| A link can name a fixed clasp point; a hand can hold a prop (`reachL`, `reachR`); the envelope became a note with words | new, for the agents brief |
| `headline()`, `ZONES`, `headCol` / `linkCol`, `steps()`, `note({pad})` (added in round 2, original code) | the kit's round-2 rules: a headline with one blue word, a protagonist with a solid accent head and blue hand-joins, small people on a numbered baseline, every vertical zone used |
| Round 3 (the test clip, original code): `headline()` draws every word in ink and marks the key word with an ink underline drawn on by `ul`; `note({edgeCol})` | Sid's rule, never blue type; a note sent by someone other than the protagonist is not the accent |
