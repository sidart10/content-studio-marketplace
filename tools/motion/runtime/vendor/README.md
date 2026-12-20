# Vendored motion runtimes

Pinned copies, so a render never depends on a CDN. `versions.py` names them; `project.make(..., runtimes=("pixi",))`
copies a runtime into the HyperFrames project and loads it after GSAP. GSAP uses its no-charge Standard License; the rest are MIT.

| File | Runtime key | Use it for | Source |
|---|---|---|---|
| `gsap` (resolved at runtime, not vendored) | always loaded | the clock every graphic runs on | npm `gsap` |
| `pixi-8.22.0.min.js`, `pixi-filters-6.1.5.js` | `pixi` | GPU 2D effects: glow, bloom, glitch, displacement, RGB split, shockwave | npm `pixi.js`, `pixi-filters` |
| `thinking-orbs-0.3.2.engine.js` | `orbs` | nine dotted "AI is doing something" orbs: working, searching, solving, listening, connecting, weaving, composing, breathing, shaping | npm `thinking-orbs` `dist/index-B8WsUNf5.js` (github.com/Jakubantalik/thinking-orbs), ES export swapped for a `window.ThinkingOrbs` global; nothing else changed (source sha256 `4b43963f…b949`) |

Added 2026-10-19 from Ian Tang's "Claude motion tips" reel. These serve every graphic type (editorial, vlog, long-form,
sketch), not one style. Removed the same day: **p5.brush** (natural-media strokes). Sid watched it next to our SVG pen
and saw no value: "your initial one was actually looking better." Also dropped: our pinned **Anime.js** copy, after Sid
watched it (letter-by-letter title, self-drawing chart): "I don't think Anime.js does much." It overlaps GSAP;
HyperFrames' own Anime.js adapter is still there if a graphic ever needs it. Not added: Eagle (Crate does this), Promptopus (a
prompt gallery to browse).

## Driving a canvas runtime frame-exactly

None of these canvases is seekable on its own. The pattern that passed (two renders byte-identical, 3 parallel workers):

1. Keep the GSAP timeline as the clock: `tl.to(clock, { t: T, duration: T, ease: "none", onUpdate: () => renderAt(clock.t) })`.
2. Also `window.addEventListener("hf-seek", e => renderAt(e.detail.time))`.
3. `renderAt(t)` redraws the whole frame from nothing for time `t`. Never accumulate across frames.
4. Seed every random source at the top of `renderAt`.

PixiJS v8 (global `PIXI`, filters on `PIXI.filters`): `await app.init({ ..., autoStart: false })`, then
`app.ticker.stop()`, set every property from `t` in `renderAt`, finish with `app.render()`. Filters that randomise
internally (GlitchFilter's `refresh()` uses `Math.random`) must be seeded per frame: swap in a seeded PRNG keyed on
`Math.floor(t * fps)`, call `refresh()`, restore `Math.random`. Glow shows GPU rounding noise around 65 dB PSNR
between renders, which is invisible.

Thinking orbs (global `ThinkingOrbs`; pure geometry, no randomness). Presets are tuned at 64 px; scale the context for
any size. `dark` = light dots for dark backgrounds; `tint` `{r,g,b}` colours them (far dots fade toward black, so pick a
light tint). Two renders differ by about 55 dB PSNR on every frame, frame 0 included: GPU anti-aliasing on hundreds of
small dots, invisible, not a timing fault (checked 2026-10-19 through `project.make(runtimes=("orbs",))`):

```js
function drawOrb(ctx, state, cx, cy, px, t, tint) {
  const r = ThinkingOrbs.resolvePreset(state, 64);
  ctx.save(); ctx.translate(cx - px / 2, cy - px / 2); ctx.scale(px / 64, px / 64);
  ThinkingOrbs.paintFrame(ctx, ThinkingOrbs.MODE_FRAMES[r.mode](64, t * r.speed, r.opts), true, tint);
  ctx.restore();
}
```
