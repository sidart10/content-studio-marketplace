/*
 * evidence_string.js: a red string pulled pin to pin across an evidence wall (documentary-v0-9x16).
 * The string sags under its own weight (a catenary that hangs by a share of its length, always downward), draws on
 * from the first pin, the second pin lands when it arrives, it settles with a small damped bounce of the sag, and
 * it fades a few seconds after it lands unless it is told to persist ("a wall full of strings reads as clutter").
 * A dark core with a thin light strand reads as twisted thread; an offset blurred copy is its shadow on the board.
 * Every pose is a pure function of timeline time (one driver tween per string, read only from its own time).
 *
 * Ported 2026-11-14 (Sid approved the port; plan:
 * workspace/4-Resources/research/tool-reviews/2026-11-13-oss-port-plan.md, pick 10):
 *
 *   draw-on, two-tone strand, offset shadow, pins and fade-after-hold: restated from cinematic-skill
 *     skills/cinematic-film/scripts/engine.py StringLine, lines 575-615, commit bf43556.
 *     MIT License, Copyright (c) 2026 exploraX, https://github.com/Moh4696/cinematic-skill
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
 * Changes from the original: Skia paths replaced by SVG paths drawn on with pathLength="1" and a dash offset; the
 * quadratic sag replaced by a catenary that always hangs down; a damped settle of the sag after landing added (our
 * own, seek-safe); pins drawn as SVG with a small cast shadow; no glow (marker ink and paper shadows only).
 *
 * Use (inlined ahead of a builder's script, which provides `tl` and gsap; the svg sits in the board's world layer,
 * so camera_depth.js moves it with the board):
 *   <svg id="strings" width="1080" height="1920" viewBox="0 0 1080 1920" style="position:absolute;left:0;top:0;overflow:visible"></svg>
 *   ES.string(tl, "#strings", {a: [180, 420], b: [860, 1180], t: 2.0, dur: 0.9, hold: 5});
 *   ES.string(tl, "#strings", {a: [860, 1180], b: [300, 1500], t: 4.2, persist: true});
 */
const ES = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const eio = (u) => { u = clamp(u); return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; };
  let count = 0;

  // A hanging thread from a to b: the chord plus a downward drop shaped like a catenary (cosh), zero at both pins,
  // deepest mid-span, depth = sag x length. k sets how U-shaped it is (1.6 reads as a light thread).
  function catenaryPath(a, b, sag, k = 1.6, n = 28) {
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]), drop = sag * L, ck = Math.cosh(k);
    let d = "";
    for (let i = 0; i <= n; i++) {
      const u = i / n, s = (Math.cosh(k * (2 * u - 1)) - ck) / (ck - 1);   // 0 at the ends, -1 mid-span
      const x = a[0] + (b[0] - a[0]) * u, y = a[1] + (b[1] - a[1]) * u - s * drop;
      d += (i ? " L" : "M") + x.toFixed(2) + " " + y.toFixed(2);
    }
    return d;
  }

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function pin(parent, p, r, id) {
    const g = el("g", { opacity: "0" }, parent);
    el("circle", { cx: p[0] + r * 0.35, cy: p[1] + r * 0.55, r: r, fill: "rgba(0,0,0,0.32)", filter: `url(#${id}-blur)` }, g);
    el("circle", { cx: p[0], cy: p[1], r: r, fill: `url(#${id}-pin)` }, g);
    el("circle", { cx: p[0] - r * 0.3, cy: p[1] - r * 0.32, r: r * 0.28, fill: "rgba(255,255,255,0.55)" }, g);
    return g;
  }

  /* string(tl, svg, o): o.a, o.b ([x, y] in the svg's units), o.t (s, start of the draw), o.dur (draw, s, 1.0),
     o.sag (share of length it hangs, 0.05), o.width (core px, 9), o.hold (s after landing before it fades, 5),
     o.fade (s, 0.6), o.persist (never fades), o.pins (true), o.pinR (px, 13), o.color (core, #961814), o.light (strand),
     o.settle (sag overshoot, 0.35 = 35% deeper at the first swing; 0 = none), o.shadow ([dx, dy] px, [5, 11]). */
  function string(tl, svgSel, o = {}) {
    const svg = typeof svgSel === "string" ? document.querySelector(svgSel) : svgSel;
    const id = "es" + (++count);
    const a = o.a, b = o.b, t0 = o.t || 0, dur = o.dur || 1.0, sag = o.sag == null ? 0.05 : o.sag;
    const w = o.width || 9, hold = o.hold == null ? 5 : o.hold, fade = o.fade || 0.6, persist = !!o.persist;
    const color = o.color || "#961814", light = o.light || "#d2463c", settle = o.settle == null ? 0.35 : o.settle;
    const sh = o.shadow || [5, 11], pinR = o.pinR || 13;

    const defs = el("defs", {}, svg);
    const fb = el("filter", { id: id + "-blur", x: "-20%", y: "-20%", width: "140%", height: "140%" }, defs);
    el("feGaussianBlur", { stdDeviation: "3" }, fb);
    const rg = el("radialGradient", { id: id + "-pin", cx: "0.38", cy: "0.35", r: "0.7" }, defs);
    el("stop", { offset: "0", "stop-color": o.pinLight || "#f0533f" }, rg);
    el("stop", { offset: "1", "stop-color": o.pinDark || "#7a120c" }, rg);

    const g = el("g", { opacity: "0" }, svg);
    const common = { fill: "none", "stroke-linecap": "round", "stroke-linejoin": "round", pathLength: "1",
                     "stroke-dasharray": "1 1", "stroke-dashoffset": "1" };
    const shadow = el("path", { ...common, stroke: "rgba(0,0,0,0.4)", "stroke-width": w,
                                transform: `translate(${sh[0]} ${sh[1]})`, filter: `url(#${id}-blur)` }, g);
    const core = el("path", { ...common, stroke: color, "stroke-width": w }, g);
    const strand = el("path", { ...common, stroke: light, "stroke-opacity": "0.35", "stroke-width": w * 0.35 }, g);
    const paths = [shadow, core, strand];
    const pa = o.pins === false ? null : pin(g, a, pinR, id), pb = o.pins === false ? null : pin(g, b, pinR, id);

    const settleDur = settle ? 1.4 : 0;
    const total = dur + (persist ? settleDur : Math.max(settleDur, hold) + fade);
    // the pose at local time s (0 = draw starts): everything below is a function of s alone
    const pose = (s) => {
      const u = eio(s / dur);
      const tau = s - dur;
      const swing = tau > 0 && settle ? settle * Math.exp(-4.2 * tau) * Math.cos(7.5 * tau) : 0;
      const alpha = persist || tau <= hold ? 1 : 1 - clamp((tau - hold) / fade);
      const d = catenaryPath(a, b, sag * (1 + swing));
      g.setAttribute("opacity", s <= 0 ? "0" : alpha.toFixed(4));
      for (const p of paths) { p.setAttribute("d", d); p.setAttribute("stroke-dashoffset", (1 - u).toFixed(5)); }
      if (pa) pa.setAttribute("opacity", s > 0 ? "1" : "0");
      if (pb) pb.setAttribute("opacity", u >= 0.999 ? "1" : "0");
    };
    pose(0);
    const drive = { s: 0 };
    tl.fromTo(drive, { s: 0 }, { s: total, duration: total, ease: "none", immediateRender: false,
      onUpdate: () => pose(drive.s) }, t0);
    return { pose, total, path: catenaryPath };
  }

  return { string, catenaryPath };
})();
