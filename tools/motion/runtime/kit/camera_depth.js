/*
 * camera_depth.js: one seek-safe camera that travels through a layered paper world (documentary-v0-9x16).
 * The camera is a base pose plus a sum of eased moves in x, y, log-zoom and roll, with an optional handheld breath.
 * Every layer carries data-z (its height above the board, in board px; 0 = the board, 120 = a print lifted toward
 * the lens, negative = behind the board) and is scaled by one perspective factor Pz = D / (D - z), so a single camera
 * gives correct parallax to every layer instead of each layer zooming around its own origin.
 * Every pose is a pure function of timeline time (one driver tween whose onUpdate reads only its own time), so
 * HyperFrames can seek to any frame in any order.
 *
 * Ported 2026-11-14 (Sid approved the port; plan:
 * workspace/4-Resources/research/tool-reviews/2026-11-13-oss-port-plan.md, pick 5):
 *
 *   bease(), the camera as a sum of eased moves, Pz = D/(D - z) and the three-sine handheld: restated from
 *     Lemo-Opuscar styles/briefing-board/demo/kit/board.js lines 25-38 and 120-167, commit 3a7132b.
 *     Lemo-Opuscar by Lemomo (LemoLab), https://github.com/lemomo-ai/lemo-opuscar, code under MIT, changed.
 *     MIT License, Copyright (c) 2026 Lemomo (LemoLab)
 *   zoom eased as ln(scale) so a push reads even: from parallax-doc
 *     plugin/skills/parallax-doc/template/film/assets/lib/parallax.js cameraRig(), lines 30-50, commit 6580f0a.
 *     MIT License, Copyright (c) 2026 Sanskar Prajapati, https://github.com/sanskarprajapati/parallax-doc
 *
 *   Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 *   documentation files (the "Software"), to deal in the Software without restriction, including without limitation
 *   the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and
 *   to permit persons to whom the Software is furnished to do so, subject to the following conditions:
 *   The above copyright notice and this permission notice shall be included in all copies or substantial portions of
 *   the Software.
 *   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
 *   THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
 *   CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS
 *   IN THE SOFTWARE.
 *
 * Changes from the originals: canvas setTransform replaced by CSS transforms on DOM layers (transform-origin 0 0);
 * the ease table is built once per (a, b) and sampled, never advanced; impact shakes and depth of field left out;
 * the handheld is off unless asked for and scales by one amplitude; driven by one GSAP tween on the builder's `tl`.
 *
 * 9:16 note (a pattern from animated-diagrams-skill, restated, nothing copied): on a vertical frame a zoom reads
 * about 15% stronger than the same zoom at 16:9, so take 0.1-0.2 off a planned zoom (or about 15% off dl) when a
 * move was designed wide.
 *
 * Use (inlined ahead of a builder's script, which provides `tl` and gsap):
 *   <div id="world">                                   world space: one board, origin at its top-left
 *     <div class="layer" data-z="0">   ...board, prints lying flat...  </div>
 *     <div class="layer" data-z="90">  ...a print lifted off the board... </div>
 *   </div>
 *   const rig = CAM.rig(tl, "#world .layer", {
 *     x: 540, y: 960, zoom: 1,                         base pose: the board point at frame centre, zoom 1
 *     moves: [{t: 0, d: 6, dl: Math.log(1.12)},         a slow push (log-zoom +0.113)
 *             {t: 2.5, d: 3, dx: 220, dy: -80, a: 2, b: 3}],   a drift that overlaps it, with no seam
 *     D: 1700, handheld: 0.6, W: 1080, H: 1920});
 *   rig.toScreen([x, y], z, t)                        where a board point lands on screen at time t
 */
const CAM = (() => {
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const seg = (t, a, b) => clamp((t - a) / Math.max(1e-6, b - a));
  const D2R = Math.PI / 180;

  // Beta ease: speed proportional to u^a (1-u)^b, integrated and normalised. With a, b >= 2 position, speed and
  // acceleration are all zero at both ends, so moves that overlap add up with no jump in speed. a < b starts quick
  // and settles long (inertia); a > b winds up slowly and arrives firmly. a = b = 2 is smootherstep.
  const tables = new Map();
  const N = 2048;
  function bease(u, a = 2, b = 2) {
    if (u <= 0) return 0;
    if (u >= 1) return 1;
    const key = a + "," + b;
    let tab = tables.get(key);
    if (!tab) {
      tab = new Float64Array(N + 1);
      let sum = 0;
      for (let i = 1; i <= N; i++) {
        const m = (i - 0.5) / N;
        sum += Math.pow(m, a) * Math.pow(1 - m, b);
        tab[i] = sum;
      }
      for (let i = 0; i <= N; i++) tab[i] /= sum;
      tables.set(key, tab);
    }
    const f = u * N, i = Math.floor(f), k = f - i;
    return tab[i] + (tab[Math.min(N, i + 1)] - tab[i]) * k;
  }

  // The camera at time t: base + every move's eased share (zoom summed as ln(zoom)) + an optional handheld made of
  // three slow sines per axis (smooth to every derivative, so it never jitters frame to frame).
  function at(spec, t) {
    let x = spec.x || 0, y = spec.y || 0, lz = Math.log(spec.zoom || 1), roll = spec.roll || 0;
    for (const m of spec.moves || []) {
      if (t <= m.t) continue;
      const u = bease(seg(t, m.t, m.t + m.d), m.a == null ? 2 : m.a, m.b == null ? 2 : m.b);
      x += (m.dx || 0) * u;
      y += (m.dy || 0) * u;
      lz += (m.dl || 0) * u;
      roll += (m.dr || 0) * u;
    }
    let dx = 0, dy = 0;
    const hd = spec.handheld || 0;
    if (hd) {
      const sn = (f, p) => Math.sin(2 * Math.PI * f * t + p);
      dx = hd * (2.4 * sn(0.21, 1.3) + 1.1 * sn(0.43, 4.1) + 0.45 * sn(0.83, 2.2));
      dy = hd * (1.8 * sn(0.17, 5.2) + 0.9 * sn(0.37, 0.4) + 0.35 * sn(0.91, 3.3));
      roll += hd * (0.07 * sn(0.13, 2.6) + 0.03 * sn(0.29, 1.1));
    }
    return { x, y, zoom: Math.exp(lz), roll, dx, dy };
  }

  // Perspective for a layer at height z: the camera stands D / zoom from the board, so a layer z closer to it
  // scales by dist / (dist - z). Floor the gap so a layer never passes through the lens.
  function pz(cam, z, D) {
    const dist = D / cam.zoom;
    return dist / Math.max(20, dist - z);
  }

  function transformFor(cam, z, D, W, H) {
    const s = cam.zoom * pz(cam, z, D);
    // translate(frame centre + handheld) rotate(roll) scale(s) translate(-camera point): a board point at the
    // camera point lands at frame centre for every z, and everything else spreads by its own s (the parallax)
    return `translate(${(W / 2 + cam.dx).toFixed(3)}px, ${(H / 2 + cam.dy).toFixed(3)}px) rotate(${cam.roll.toFixed(4)}deg) ` +
           `scale(${s.toFixed(5)}) translate(${(-cam.x).toFixed(3)}px, ${(-cam.y).toFixed(3)}px)`;
  }

  function toScreen(spec, p, z, t) {
    const D = spec.D || 1700, W = spec.W || 1080, H = spec.H || 1920, c = at(spec, t);
    const s = c.zoom * pz(c, z || 0, D), a = c.roll * D2R, dx = (p[0] - c.x) * s, dy = (p[1] - c.y) * s;
    return [W / 2 + c.dx + dx * Math.cos(a) - dy * Math.sin(a), H / 2 + c.dy + dx * Math.sin(a) + dy * Math.cos(a)];
  }

  /* rig(tl, layers, spec): layers is a selector, element or list; each layer's height comes from its data-z (0 when
     missing). spec: x, y, zoom, roll (base pose), moves [{t, d, dx, dy, dl, dr, a, b}] (dl = change in ln zoom),
     D (camera distance at zoom 1 in board px; smaller = stronger parallax; 1700 is Lemo's board default),
     handheld (0 = off, 1 = Lemo's breath, ~2.4 px), W, H (frame, default 1080x1920), start (s, default 0),
     dur (s, default the end of the last move, or tl.duration() when longer). Returns {at, toScreen, apply}. */
  function rig(tl, layers, spec = {}) {
    const D = spec.D || 1700, W = spec.W || 1080, H = spec.H || 1920, start = spec.start || 0;
    const els = gsap.utils.toArray(layers);
    const zs = els.map((el) => parseFloat(el.getAttribute("data-z")) || 0);
    els.forEach((el) => { el.style.transformOrigin = "0 0"; el.style.willChange = "transform"; });
    const lastMove = (spec.moves || []).reduce((m, mv) => Math.max(m, mv.t + mv.d), 0);
    const dur = Math.max(spec.dur || 0, lastMove, tl.duration() - start, 1 / 30);
    const apply = (t) => {
      const c = at(spec, t);
      for (let i = 0; i < els.length; i++) els[i].style.transform = transformFor(c, zs[i], D, W, H);
    };
    apply(0);
    const drive = { t: 0 };
    // one driver: its value is the camera clock, and the pose is read from it alone, so any seek order agrees
    tl.fromTo(drive, { t: 0 }, { t: dur, duration: dur, ease: "none", immediateRender: false,
      onUpdate: () => apply(drive.t) }, start);
    return { at: (t) => at(spec, t), toScreen: (p, z, t) => toScreen(spec, p, z, t), apply };
  }

  return { bease, at, pz, transformFor, toScreen, rig };
})();
