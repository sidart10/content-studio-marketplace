/*
 * pose_track.js: keyframed poses for paper-collage pieces, stop-motion on twos, seek-safe (documentary-v0-9x16).
 * Our own code (2026-11-15), written for the chess-desk world of "How the AI race started" Part 1.
 *
 * Every piece's pose (x, y offset in px from its CSS place, r rotation in deg, s scale, o opacity) is a pure function
 * of timeline time: one driver tween reads its own time and sets every piece, so any seek order gives the same frame
 * (no tl.set chains, whose recorded start values depend on seek order). Pieces step on a 12 fps grid like hand-moved
 * paper; `smooth: true` (a camera) moves every frame. A piece lifted above scale 1 gets a longer, softer shadow, the
 * same lift-and-land read as PM.slap.
 *
 * Use (loaded as an asset script before the builder's script, which provides `tl`):
 *   PT.track(tl, [
 *     {sel: "#knight", keys: [{t: 0, x: 0, y: 0}, {t: 3.4, y: -195, e: "inout"}, {t: 3.7, x: -97}]},
 *     {sel: "#cam", smooth: true, lift: false, keys: [{t: 0, s: 1}, {t: 4, s: 1.04, e: "lin"}]},
 *   ], {total: 4.5, onFrame: (t) => {}});
 * A key carries only what changes; the pose (x y r s o) is taken from the key before it (defaults x 0, y 0, r 0, s 1, o 1);
 * `e` and `hold` are never carried over.
 * `e` is the ease into that key: lin, out (cubic), in, inout, back. `hold: true` jumps to the key at its time.
 * onFrame(t, tStepped) runs after every update for things that are not transforms (clock hands, path draws).
 */
const PT = (() => {
  const E = {
    lin: (u) => u,
    out: (u) => 1 - Math.pow(1 - u, 3),
    in: (u) => u * u * u,
    inout: (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2),
    back: (u) => { const c = 1.70158, c3 = c + 1; return 1 + c3 * Math.pow(u - 1, 3) + c * Math.pow(u - 1, 2); },
  };
  const P = ["x", "y", "r", "s", "o"];
  const norm = (keys) => {
    let prev = { x: 0, y: 0, r: 0, s: 1, o: 1 };
    // carry only the pose (x y r s o) forward; t, e and hold belong to their own key (2026-11-16: a carried hold made
    // every move keyed after a hold jump instead of easing)
    return keys.map((k) => { const q = { e: undefined, hold: false }; for (const p of P) q[p] = prev[p]; Object.assign(q, k); prev = q; return q; });
  };
  const poseAt = (keys, t) => {
    if (t <= keys[0].t) return keys[0];
    for (let i = 1; i < keys.length; i++) {
      const a = keys[i - 1], b = keys[i];
      if (t < b.t) {
        if (b.hold) return a;
        const u = (t - a.t) / (b.t - a.t), e = (E[b.e || "out"] || E.out)(u), o = {};
        for (const p of P) o[p] = a[p] + (b[p] - a[p]) * e;
        return o;
      }
    }
    return keys[keys.length - 1];
  };
  const step = (t, fps) => Math.floor(t * fps + 1e-6) / fps;
  function track(tl, items, opts = {}) {
    const fps = opts.fps || 12, total = opts.total;
    const els = items.map((it) => ({ it, el: document.querySelector(it.sel), keys: norm(it.keys) }));
    const st = { t: 0 };
    const render = () => {
      const ts = step(st.t, fps);
      for (const { it, el, keys } of els) {
        if (!el) continue;
        const p = poseAt(keys, it.smooth ? st.t : ts);
        el.style.opacity = String(p.o);
        el.style.transform = `translate(${p.x.toFixed(2)}px, ${p.y.toFixed(2)}px) rotate(${p.r.toFixed(3)}deg) scale(${p.s.toFixed(4)})`;
        if (it.lift !== false) {
          const l = Math.max(0, Math.min(1, (p.s - 1) / 0.15));
          el.style.filter = `drop-shadow(${(2 + 10 * l).toFixed(1)}px ${(3 + 22 * l).toFixed(1)}px ${(4 + 22 * l).toFixed(1)}px rgba(0,0,0,${(0.18 + 0.16 * l).toFixed(3)}))`;
        }
      }
      if (opts.onFrame) opts.onFrame(st.t, ts);
    };
    tl.set(st, { t: 0, onUpdate: render }, 0);
    tl.to(st, { t: total, duration: total, ease: "none", onUpdate: render }, 0);
    render();
  }
  return { track, poseAt, step, E };
})();
