/*
 * paper_motion.js: stop-motion paper pieces for the collage look (documentary-v0-9x16 look D).
 * Eased motion held on twos, a slap-down with a damped landing settle, a shadow that grows as a piece lifts,
 * and a tiny per-step jitter while a piece moves. Every pose is a pure function of timeline time (tl.set /
 * tl.to at fixed times, a seeded hash), so HyperFrames can seek to any frame.
 *
 * Ported 2026-11-13 (Sid: "OK to port the open-source code"; plan:
 * workspace/4-Resources/research/tool-reviews/2026-11-13-oss-port-plan.md, pick 1):
 *
 *   stepped(): from vox-style-animation kit/vox.js lines 89-93
 *     MIT License, Copyright (c) 2026 Ishan Dubey (@original.ishan), https://github.com/om-dubeyyy/vox-style-animation
 *   landing settle, slap pose and height shadow: adapted from Lemo-Opuscar styles/vintage-collage/demo/index.html
 *     (pose() land term, slap(), drawSprite() shadow offsets), lines 97-144
 *     MIT License, Copyright (c) 2026 Lemomo (LemoLab), https://github.com/lemomo-ai/lemo-opuscar
 *
 *   Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 *   documentation files (the "Software"), to deal in the Software without restriction, including without limitation
 *   the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
 *   to permit persons to whom the Software is furnished to do so, subject to the following conditions: The above
 *   copyright notice and this permission notice shall be included in all copies or substantial portions of the
 *   Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.
 *
 * Changes from the originals: canvas drawing replaced by GSAP tweens on DOM elements; the settle and jitter are
 * baked as tl.set() keys on the 12 fps grid instead of computed per draw; shadow offsets become a CSS drop-shadow.
 *
 * PM.lens() / PM.lensHTML() (the living lens, plan pick 2, 2026-11-14) are appended at the end of this file with
 * their own MIT notices (vox-style-animation, Lemo-Opuscar, parallax-doc).
 *
 * Use (inlined ahead of a builder's script, which provides `tl`):
 *   PM.slap(tl, "#piece", 3.0, {base: -2, dx: 0, dy: -120, rot: 4, land: 0.9});
 *   PM.stick(tl, "#tape", 3.6);
 */
const PM = (() => {
  const FPS = 12, STEP = 1 / FPS;
  // vox: hold each pose for 1/fps s, so an eased move also reads hand-made ("on twos")
  function stepped(ease, dur, fps) {
    const e = typeof ease === "function" ? ease : gsap.parseEase(ease || "none");
    const n = Math.max(1, Math.round(dur * (fps || FPS)));
    return (p) => e(p <= 0 ? 0 : Math.min(1, Math.ceil(p * n - 1e-9) / n));
  }
  const q = (t) => Math.round(t * FPS) / FPS;                     // snap a time to the 12 fps grid
  function hash(a, b) {                                              // deterministic 0..1 from two integers
    let h = (a * 374761393 + b * 668265263) | 0;
    h = (h ^ (h >>> 13)) * 1274126177 | 0;
    return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
  }
  // Lemo drawSprite(): shadow offset and strength grow with height z (0 = lying on the page)
  function shadowFor(z) {
    const zz = Math.max(0, z), ox = 3 + 4.2 * zz, oy = 4 + 5.4 * zz, a = 0.30 - 0.035 * Math.min(zz, 4);
    const blur = 6 + 9 * Math.min(zz / 2.2, 1);
    return `drop-shadow(${ox.toFixed(1)}px ${oy.toFixed(1)}px ${blur.toFixed(1)}px rgba(0,0,0,${a.toFixed(3)}))`;
  }
  /* Slap a piece down (Lemo slap(): 0.17 s before landing it is higher, larger and tilted), eased and held on twos,
     then a damped settle (Lemo pose() land term: rotation alternates, decaying by 0.45 a step, for ~0.34 s).
     o: base (resting rotation, deg), dx/dy (start offset, px), rot (extra start tilt), dur (s), land (settle deg),
        id (jitter seed), z0 (start height for the shadow). */
  function slap(tl, sel, t0, o = {}) {
    const base = o.base || 0, dur = o.dur || 0.42, land = o.land == null ? 0.9 : o.land, id = o.id || 1;
    const z0 = o.z0 == null ? 4.5 : o.z0, t = q(t0);
    const els = gsap.utils.toArray(sel);
    gsap.set(els, { opacity: 0 });
    tl.set(els, { opacity: 1, x: o.dx || 0, y: o.dy == null ? -60 : o.dy, rotation: base + (o.rot || 0) - 5, scale: 1.12,
                  filter: shadowFor(z0) }, t);
    const st = { p: 0 }, ease = stepped("power3.out", dur);
    tl.to(st, { p: 1, duration: dur, ease: "none", onUpdate: () => {
      const e = ease(st.p), n = Math.round(st.p * dur * FPS);
      const jx = e < 1 ? (hash(id, n) - 0.5) * 1.4 : 0, jy = e < 1 ? (hash(id + 7, n) - 0.5) * 1.4 : 0;
      gsap.set(els, { x: (o.dx || 0) * (1 - e) + jx, y: (o.dy == null ? -60 : o.dy) * (1 - e) + jy,
                      rotation: base + ((o.rot || 0) - 5) * (1 - e), scale: 1.12 - 0.12 * e, filter: shadowFor(z0 * (1 - e)) });
    } }, t);
    for (let n = 1; n <= 4; n++) {                                   // the settle, one pose per step
      const dec = Math.pow(0.45, n), sgn = n % 2 ? -1 : 1;
      tl.set(els, { rotation: base + land * dec * sgn, y: (n % 2 ? 0 : -2.2 * dec) }, q(t + dur + n * STEP));
    }
    tl.set(els, { rotation: base, y: 0 }, q(t + dur + 5 * STEP));
  }
  // tape sticks on: no travel, a quick press from slightly large, held on twos, a one-step settle
  function stick(tl, sel, t0, o = {}) {
    const base = o.base || 0, t = q(t0), els = gsap.utils.toArray(sel);
    gsap.set(els, { opacity: 0 });
    tl.set(els, { opacity: 1, scale: 1.16, rotation: base - 1.5 }, t);
    tl.to(els, { scale: 1, rotation: base, duration: 0.25, ease: stepped("expo.out", 0.25) }, t);
    tl.set(els, { rotation: base + 0.6 }, q(t + 0.25 + STEP));
    tl.set(els, { rotation: base }, q(t + 0.25 + 2 * STEP));
  }
  return { stepped, q, hash, shadowFor, slap, stick, FPS, STEP };
})();

/*
 * PM.lens(): the living lens for the collage look (plan pick 2, ported 2026-11-14). Grain and dust frames swap on the
 * 12 fps grid with hashed offsets and flips; the world (default "#cam", never a lens layer) weaves like film in a gate
 * and flickers in exposure; sparse damage (specks, a hair for about 11 steps, a rare one-step blotch, a thin scratch
 * every 4-5 s) is drawn into an SVG. Every value is a pure function of timeline time t through k = floor(t * 12),
 * driven by one proxy tween whose onUpdate computes from its own time, so any seek gives the same frame.
 *
 * Portions adapted from om-dubeyyy/vox-style-animation (kit/vox.js lines 236-268, kit/vox.css lines 45-66,
 * commit 4c62dc5), MIT License.
 * Copyright (c) 2026 Ishan Dubey (@original.ishan)
 * Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 * documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
 * rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to the following conditions:
 * The above copyright notice and this permission notice shall be included in all copies or substantial portions of
 * the Software.
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
 * WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
 * COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
 * OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 * Changes: the per-frame proc becomes a GSAP proxy tween's onUpdate on the paused timeline; the preview setTimeout and
 * the optional camera drift are not ported; layer CSS inlined into PM.lensHTML(); opacities scaled from strengths.
 *
 * Portions adapted from lemomo-ai/lemo-opuscar (styles/silent-film/demo/engine/film.js lines 113-126 weaveAt and
 * flickerAt, lines 151-180 damage, commit 3a7132b), MIT License.
 * Copyright (c) 2026 Lemomo (LemoLab)
 * Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 * documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
 * rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to the following conditions:
 * The above copyright notice and this permission notice shall be included in all copies or substantial portions of
 * the Software.
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
 * WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
 * COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
 * OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 * Changes: weave and flicker applied as a CSS translate and brightness on the world element on the 12 fps grid
 * instead of shader uniforms; damage() drawn as SVG markup instead of canvas 2D paths; the WebGL FilmPost shader is
 * not ported (a DOM composition has no frame texture).
 * Lemo-Opuscar by Lemomo (LemoLab), https://github.com/lemomo-ai/lemo-opuscar, code under MIT, changed.
 *
 * Default strengths and the scratch timing from sanskarprajapati/parallax-doc
 * (plugin/skills/parallax-doc/template/finish/index.html lines 65-84, references/style.md lines 60-86, commit 6580f0a),
 * MIT License.
 * Copyright (c) 2026 Sanskar Prajapati
 * Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 * documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
 * rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to the following conditions:
 * The above copyright notice and this permission notice shall be included in all copies or substantial portions of
 * the Software.
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
 * WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
 * COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
 * OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
 * Changes: the measured finish values (grain 0.35, film artifacts 0.5, vignette 0.42, a 6 px dot grid at 12% multiply,
 * 2 px scratches at 50% white for 6-11 frames every 4-5 s) become this lens's default strengths; its warning holds:
 * stronger reads cheap, so compare against the reference before raising any of them.
 *
 * Use (textures from studio-plugin/lib/motion/textures.py build, copied into the build's assets/ as grain_0..7.png
 * and dust_0..11.png):
 *   root.insertAdjacentHTML("beforeend", PM.lensHTML("assets/"));   // above the world, inside the composition root
 *   PM.lens(tl, {total: T + TAIL});                                    // defaults: parallax-doc's measured finish
 *   PM.lens(tl, {total, grain: .3, dust: .4, flicker: .4, weave: .5, damage: .4, vignette: 0, dots: 0});
 * Strength 0 turns a part off. The world needs about 6 px of bleed past the frame for the weave.
 */
Object.assign(PM, (() => {
  const hash = PM.hash;
  const rnd = (n) => { n = Math.sin(n * 91.3458 + 17.123) * 47453.5453; return n - Math.floor(n); };   // Lemo FilmPost.rnd
  const LENS = { grain: 0.35, dust: 0.5, flicker: 0.5, weave: 0.5, damage: 0.5, scratches: 0.5, vignette: 0.42,
                 dots: 0.12, world: "#cam", fps: 12, w: 1080, h: 1920, id: "pm-lens" };

  // The overlay DOM, placed above the world (after it in the body). No CSS animation or transition here; lens() drives it.
  function lensHTML(assetPrefix = "assets/", id = "pm-lens") {
    const P = assetPrefix;
    return `<div id="${id}" data-prefix="${P}" style="position:absolute;inset:0;pointer-events:none;z-index:90;overflow:hidden">
<style>
#${id} > div, #${id} > svg { position:absolute; inset:0; pointer-events:none; }
#${id} .pm-grain { background-image:url("${P}grain_0.png"); background-size:512px 512px; mix-blend-mode:overlay; opacity:0; }
#${id} .pm-dust { background-image:url("${P}dust_0.png"); background-size:cover; background-position:center; opacity:0; }
#${id} .pm-dots { background-image:radial-gradient(circle, #141414 0 1.1px, rgba(20,20,20,0) 1.6px); background-size:6px 6px;
  mix-blend-mode:multiply; opacity:0; }
#${id} .pm-vig { background:radial-gradient(ellipse 80% 70% at 50% 46%, rgba(20,12,0,0) 50%, rgba(20,12,0,1) 100%); opacity:0; }
</style>
<div class="pm-dots"></div><div class="pm-grain"></div><div class="pm-dust"></div>
<svg class="pm-damage" xmlns="http://www.w3.org/2000/svg" width="100%" height="100%"></svg><div class="pm-vig"></div></div>`;
  }

  // Lemo weaveAt(): two incommensurate sines plus hashed jitter, an occasional 4 px perforation jump. px.
  function weaveAt(k, s) {
    const f = k;
    let x = (Math.sin(f * 0.31) * 0.6 + Math.sin(f * 0.113 + 1.3) * 0.8 + (rnd(k) - 0.5) * 0.5) * 1.4 * s;
    let y = (Math.sin(f * 0.23 + 0.7) * 0.7 + Math.sin(f * 0.071 + 2.1) * 0.9 + (rnd(k + 99) - 0.5) * 0.6) * 1.6 * s;
    if (rnd(Math.floor(k / 2) * 3.7) < 0.025 * s) y += 4 * s;
    return [x, y];
  }
  // Lemo flickerAt(): exposure multiplier around 1
  function flickerAt(k, s) {
    return 1 + ((rnd(k) - 0.5) * 0.09 + Math.sin(k * 1.9) * 0.025 + Math.sin(k * 0.37) * 0.02) * s;
  }
  // Lemo damage() as SVG markup for step k: dust polygons, a hair for ~11 steps, a rare one-step blotch.
  // Plus parallax-doc scratches: a 2 px vertical line at 50% white for 6-11 frames (at 30 fps) every 4-5 s.
  function damageSVG(k, t, s, sc, W, H) {
    let out = "";
    if (s > 0) {
      const n = Math.floor((2 + rnd(k * 1.3) * 7) * s);
      for (let i = 0; i < n; i++) {
        const a = rnd(k * 7.1 + i * 3.3), b = rnd(k * 3.7 + i * 5.9), c = rnd(k * 1.9 + i * 8.1);
        const px = a * W, py = b * H, rad = (0.8 + c * c * 3.2) * (W / 1080) * 1.4;
        const white = rnd(k + i * 11.7) < 0.35;
        const fill = white ? `rgba(240,232,215,${(0.55 + c * 0.4).toFixed(3)})` : `rgba(20,20,20,${(0.6 + c * 0.35).toFixed(3)})`;
        const m = 5 + Math.floor(c * 4), pts = [];
        for (let j = 0; j < m; j++) {
          const an = j / m * Math.PI * 2, rr = rad * (0.6 + rnd(i * 13 + j + k) * 0.7);
          pts.push(`${(px + Math.cos(an) * rr).toFixed(1)},${(py + Math.sin(an) * rr).toFixed(1)}`);
        }
        out += `<polygon points="${pts.join(" ")}" fill="${fill}"/>`;
      }
      const life = Math.floor(k / 11);                                    // a hair caught in the gate
      if (rnd(life * 5.3) < 0.22 * s) {
        const hx = rnd(life * 2.1) * W, hy = rnd(life * 4.7) * H, len = (40 + rnd(life) * 90) * (W / 1080) * 1.3, pts = [];
        for (let j = 0; j <= 20; j++) {
          const u = j / 20;
          pts.push(`${(hx + Math.sin(u * 5 + life) * 14 * u + u * len * 0.6).toFixed(1)},${(hy + u * len + Math.sin(u * 9 + k * 0.3) * 3).toFixed(1)}`);
        }
        out += `<polyline points="${pts.join(" ")}" fill="none" stroke="rgba(20,20,20,.7)" stroke-width="${(1.2 * W / 1080 * 1.3).toFixed(2)}"/>`;
      }
      if (rnd(k * 2.9) < 0.012 * s) {                                     // rare blotch, one step
        const bx = (0.2 + rnd(k) * 0.6) * W, by = (0.15 + rnd(k * 3) * 0.3) * H, r = (10 + rnd(k * 5) * 18) * (W / 1080) * 1.3;
        out += `<circle cx="${bx.toFixed(1)}" cy="${by.toFixed(1)}" r="${r.toFixed(1)}" fill="rgba(245,238,222,.5)"/>`;
      }
    }
    if (sc > 0) {                                                         // one scratch slot every 4.5 s
      const slot = Math.floor(t / 4.5), t0 = slot * 4.5 + 0.6 + hash(slot, 11) * 1.0;
      const dur = (6 + Math.floor(hash(slot, 12) * 6)) / 30;
      if (t >= t0 && t < t0 + dur) {
        const x = (0.08 + hash(slot, 13) * 0.84) * W + (hash(k, 14) - 0.5) * 2;
        const op = (hash(slot, 15) < 0.3 ? 0.6 : 1) * sc;
        out += `<rect x="${x.toFixed(1)}" y="0" width="2" height="${H}" fill="rgba(255,255,255,${op.toFixed(3)})"/>`;
      }
    }
    return out;
  }

  function lens(tl, opts = {}) {
    const o = Object.assign({}, LENS, opts);
    const root = document.getElementById(o.id);
    if (!root) throw new Error(`PM.lens: no #${o.id}; place PM.lensHTML() above the world first`);
    const P = root.dataset.prefix || "assets/", q = (c) => root.querySelector(".pm-" + c);
    const g = q("grain"), d = q("dust"), dmg = q("damage"), world = o.world ? document.querySelector(o.world) : null;
    // static strengths (set once at build; nothing here depends on time). Grain opacity is half the strength, so the
    // 0.35 default lands near vox's 0.16 overlay; dust at its strength; vignette at 0.8 x strength.
    g.style.opacity = (o.grain * 0.5).toFixed(3);
    d.style.opacity = o.dust.toFixed(3);
    q("dots").style.opacity = o.dots.toFixed(3);
    q("vig").style.opacity = (o.vignette * 0.8).toFixed(3);
    const G = [...Array(8)].map((_, i) => `url("${P}grain_${i}.png")`);
    const D = [...Array(12)].map((_, i) => `url("${P}dust_${i}.png")`);
    const apply = (t) => {
      const k = Math.floor(t * o.fps + 1e-6);
      if (o.grain > 0) {
        g.style.backgroundImage = G[k % 8];
        g.style.backgroundPosition = `${Math.floor(hash(k, 1) * 512)}px ${Math.floor(hash(k, 2) * 512)}px`;
      }
      if (o.dust > 0) {
        d.style.backgroundImage = D[(k * 7) % 12];
        d.style.transform = `scale(${hash(k, 3) > 0.5 ? -1 : 1},${hash(k, 4) > 0.5 ? -1 : 1})`;
      }
      if (world && o.weave > 0) {
        const [x, y] = weaveAt(k, o.weave);
        world.style.translate = `${x.toFixed(2)}px ${y.toFixed(2)}px`;
      }
      if (world && o.flicker > 0) world.style.filter = `brightness(${flickerAt(k, o.flicker).toFixed(4)})`;
      dmg.innerHTML = damageSVG(k, t, o.damage, o.scratches, o.w, o.h);
    };
    const total = o.total || tl.duration();
    const st = { t: 0 }, upd = () => apply(st.t);
    apply(0);
    tl.set(st, { t: 0, onUpdate: upd }, 0);
    tl.fromTo(st, { t: 0 }, { t: total, duration: total, ease: "none", immediateRender: false, onUpdate: upd }, 0);
  }
  return { lens, lensHTML, weaveAt, flickerAt, damageSVG, LENS };
})());
