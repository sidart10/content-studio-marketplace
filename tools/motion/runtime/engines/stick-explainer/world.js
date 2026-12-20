/*
 * stick-explainer world: people placed in world coordinates (upright or turned on a circle), joined hands drawn as
 * one curve, the accent run along joined arms, a note carried hand to hand, props, and one camera with at most three
 * moves. Needs rig.js first. See README.md in this folder.
 *
 * Ported 2026-11-27 for Sid's trial of the style on a practice brief. Adapted from lemomo-ai/lemo-opuscar at commit
 * 8ca0dd8, styles/stick-explainer/demo/full.js: 33-38 (V, lerpZ), 58-63 (wJ), 67-87 (linkGeoW, engaged, lwOf,
 * pathOf), 90-125 (drawGroup), 127-142 (alongLink, envelope, here a written note card). The camera keeps the
 * original's world camera with zoom interpolated in log space.
 * Changed for Sid's rules: the reach no longer pulls back before it goes (no back easing) and the clasp no longer
 * rebounds (no bounce); people grow in on a critically damped step; a link can name its clasp point (a slot, a
 * table); a hand can hold a prop; the envelope became a note that carries the words; at most three camera moves, and
 * a fourth throws; no sound events, no subtitles, no glow.
 * Added 2026-11-27 (round 2, original code for the kit): a person can carry its own link colour (`linkCol`) and head
 * colour (`headCol`), so the protagonist's hand-joins share its accent; the numbered step strip on a baseline
 * (`steps`). Round 3 (2026-11-27, the test clip): `note({edgeCol})` for words a non-protagonist sends.
 *
 * Lemo-Opuscar by Lemomo (LemoLab), https://github.com/lemomo-ai/lemo-opuscar, code under MIT, changed.
 *
 * MIT License
 *
 * Copyright (c) 2026 SecondFirst Pty Ltd, trading as LemoLab (Lemomo)
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
 * documentation files (the "Software"), to deal in the Software without restriction, including without limitation
 * the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
 * permit persons to whom the Software is furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all copies or substantial portions of
 * the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
 * THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,
 * TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */
(function () {
'use strict';
const SE = window.SE;
const { clamp, lerp, seg, ss, GEO, HOSE } = SE;
const g = () => SE.g;

const V = { add: (a, b) => [a[0] + b[0], a[1] + b[1]], sub: (a, b) => [a[0] - b[0], a[1] - b[1]], mul: (a, k) => [a[0] * k, a[1] * k],
  len: a => Math.hypot(a[0], a[1]), norm: a => { const l = Math.hypot(a[0], a[1]) || 1; return [a[0] / l, a[1] / l]; } };
const L2D = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)];
const lerpZ = (a, b, u) => Math.exp(lerp(Math.log(a), Math.log(b), u));

// ---------------- people ----------------
// A person: {x, y (feet), rot (0 upright; radial on a ring), S, appear, col(T), fill(T), headCol?(T), linkCol?(T),
// pose(T), reachL?(T), reachR?(T)}. linkCol colours that person's half of every joined link (default: col).
// Joints are computed in the person's own frame and mapped to the world.
function wJ(e, T) {
  const sc = SE.grow(T - (e.appear ?? -9)); if (sc <= .01) return null;
  const S = e.S * sc, p = e.pose(T), j = SE.joints({ x: 0, gy: 0, S }, p);
  const c = Math.cos(e.rot || 0), s = Math.sin(e.rot || 0), M = q => [e.x + c * q[0] - s * q[1], e.y + s * q[0] + c * q[1]];
  return { S, sc, p, Sh: M(j.Sh), aL: [M(j.aL[0]), M(j.aL[1])], aR: [M(j.aR[0]), M(j.aR[1])], head: M(j.Hd), down: [-s, c] };
}
// A handshake between a (its right hand) and b (its left hand):
// {a, b, c: clasp time, rel?: release time, sag?(T) (x S below the shoulders; negative lifts), pc?(T): a fixed
//  clasp point in world space, over?: [{t0, t1, from?}] accent runs along the joined arms (from a's shoulder to b's,
//  or reversed with rev: true)}
function linkGeo(L, T, A, B) {
  const c = L.c;
  let r = ss(seg(T, c - .45, c));                                     // straight reach, no pull-back first
  if (L.rel != null) r = Math.min(r, 1 - ss(seg(T, L.rel, L.rel + .32)));
  const joined = T >= c && (L.rel == null || T < L.rel);
  const down = V.norm(V.add(A.down, B.down)), S = (A.S + B.S) / 2;
  const mid = V.mul(V.add(A.Sh, B.Sh), .5);
  const Pc = L.pc ? L.pc(T) : V.add(mid, V.mul(down, (L.sag ? L.sag(T) : .17) * S));
  const hi = L2D(A.aR[1], Pc, r), hj = L2D(B.aL[1], Pc, r);
  const Ei = SE.elbowD(A.Sh, hi, GEO.upper * A.S, GEO.fore * A.S, down), Ej = SE.elbowD(B.Sh, hj, GEO.upper * B.S, GEO.fore * B.S, down);
  let Qi = SE.ctrl(A.Sh, Ei, hi, HOSE.k), Qj = SE.ctrl(B.Sh, Ej, hj, HOSE.k);
  const jw = joined ? ss(seg(T, c, c + .18)) : 0;                     // the two arms line up into one hose, no rebound
  if (jw > 0) {
    const d = V.norm(V.sub(Qj, Qi)), li = V.len(V.sub(Pc, Qi)), lj = V.len(V.sub(Qj, Pc));
    Qi = L2D(Qi, V.sub(Pc, V.mul(d, li)), jw); Qj = L2D(Qj, V.add(Pc, V.mul(d, lj)), jw);
  }
  return { Si: A.Sh, Qi, hi, Sj: B.Sh, Qj, hj, Pc, joined };
}
const engaged = (L, T) => T >= L.c - .45 && (L.rel == null || T < L.rel + .32);
function lwOf(e, J) { return Math.max(1.2, HOSE.w * SE.lineScale(J.S) * clamp(J.sc * 1.6)); }
function pathOf(G) { return SE.quadPts(G.Si, G.Qi, G.hi).concat(SE.quadPts(G.hj, G.Qj, G.Sj).slice(1)); }

// Links first (behind), accent runs on top of them, then the people without the arms that hold hands.
function drawGroup(P, Ls, T, o = {}) {
  const ctx = g(), C = SE.C, J = P.map(e => wJ(e, T)), alpha = o.alpha ?? 1;
  if (alpha <= 0) return { J, G: [] };
  ctx.save(); ctx.globalAlpha = alpha;
  const G = [];
  for (const L of Ls) {
    const A = J[L.a], B = J[L.b];
    if (!A || !B || !engaged(L, T)) continue;
    const geo = linkGeo(L, T, A, B); G.push([L, geo]);
    ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    const lc = e => (e.linkCol || e.col)(T);
    ctx.strokeStyle = lc(P[L.a]); ctx.lineWidth = lwOf(P[L.a], A);
    ctx.beginPath(); ctx.moveTo(geo.Si[0], geo.Si[1]); ctx.quadraticCurveTo(geo.Qi[0], geo.Qi[1], geo.hi[0], geo.hi[1]); ctx.stroke();
    ctx.strokeStyle = lc(P[L.b]); ctx.lineWidth = lwOf(P[L.b], B);
    ctx.beginPath(); ctx.moveTo(geo.hj[0], geo.hj[1]); ctx.quadraticCurveTo(geo.Qj[0], geo.Qj[1], geo.Sj[0], geo.Sj[1]); ctx.stroke();
  }
  for (const [L, geo] of G) {
    if (!geo.joined || !L.over) continue;
    const pts = pathOf(geo), len = SE.polyLen(pts);
    for (const ov of L.over) {
      const f = SE.eio(seg(T, ov.t0, ov.t1)); if (f <= 0) continue;
      const tail = ov.tail != null ? SE.eio(seg(T, ov.tail[0], ov.tail[1])) : 0;
      ctx.strokeStyle = ov.col || C.accent; ctx.lineWidth = lwOf(P[L.a], J[L.a]) + .8;
      SE.strokePoly(ov.rev ? pts.slice().reverse() : pts, f * len, tail * len);
    }
  }
  P.forEach((e, i) => {
    const j = J[i]; if (!j) return;
    let noL = false, noR = false;
    for (const L of Ls) { if (!engaged(L, T) || !J[L.a] || !J[L.b]) continue; if (L.a === i) noR = true; if (L.b === i) noL = true; }
    const c = Math.cos(-(e.rot || 0)), s = Math.sin(-(e.rot || 0));
    const local = q => q && [c * (q[0] - e.x) - s * (q[1] - e.y), s * (q[0] - e.x) + c * (q[1] - e.y)];
    ctx.save(); ctx.translate(e.x, e.y); ctx.rotate(e.rot || 0);
    SE.figure({ x: 0, gy: 0, S: j.S, col: e.col(T), fill: e.fill(T), headCol: e.headCol ? e.headCol(T) : null, noL, noR,
      reachL: e.reachL ? local(e.reachL(T)) : null, reachR: e.reachR ? local(e.reachR(T)) : null }, j.p);
    ctx.restore();
  });
  ctx.restore();
  return { J, G };
}
// a point at fraction u along a joined link
function alongLink(geo, u) {
  const pts = pathOf(geo), len = SE.polyLen(pts); let L = 0; const target = clamp(u) * len;
  for (let i = 1; i < pts.length; i++) { const s = V.len(V.sub(pts[i], pts[i - 1]));
    if (L + s >= target) { const k = (target - L) / (s || 1); return L2D(pts[i - 1], pts[i], k); }
    L += s; }
  return pts[pts.length - 1];
}

// ---------------- props ----------------
// A written note: a paper card with an accent edge and ink words, anchored by its bottom centre (or centre). It is
// kept inside the safe area's width unless keepIn is false.
// Its blue edge marks words the protagonist sends or receives. o.edgeCol gives another sender's words an ink edge
// (added for the test clip, round 3: the person asking is not the protagonist).
function note(x, y, lines, o = {}) {
  const ctx = g(), C = SE.C, size = o.size || 44, font = o.font || SE.FONT.sans, w = o.w || 600, a = o.a ?? 1;
  if (a <= 0) return null;
  const lh = size * 1.22, pad = o.pad ?? size * .55;   // pad: room between the words and the blue edge
  const tw = Math.max(...lines.map(s => SE.textWidth(s, { size, w, font, italic: o.italic })));
  const bw = tw + pad * 2, bh = lh * lines.length + pad * 1.3;
  if (o.keepIn !== false) { const m = 20 + bw / 2; x = Math.min(Math.max(x, SE.SAFE.x0 + m), SE.SAFE.x1 - m); }   // the words stay in the safe area
  const x0 = x - bw / 2, y0 = o.anchor === 'center' ? y - bh / 2 : y - bh;
  ctx.save(); ctx.globalAlpha = clamp(a);
  ctx.translate(x, y); ctx.rotate(o.tilt || 0); ctx.translate(-x, -y);
  ctx.fillStyle = o.fill || C.paper; ctx.strokeStyle = o.edgeCol || C.accent; ctx.lineWidth = o.edge || 5; ctx.lineJoin = 'round';
  ctx.beginPath(); ctx.roundRect(x0, y0, bw, bh, size * .22); ctx.fill(); ctx.stroke();
  lines.forEach((s, i) => SE.text(s, x0 + pad, y0 + pad * .65 + lh * (i + .78), { size, w, font, col: C.ink, a, italic: o.italic }));
  ctx.restore();
  return { x0, y0, x1: x0 + bw, y1: y0 + bh };
}
// An open tray (the tool): an ink outline with sheets inside, standing on the ground at (x, gy).
function tray(x, gy, w, T, o = {}) {
  const ctx = g(), C = SE.C, h = w * .42, lw = o.lw || 7;
  ctx.save(); ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  const lift = o.lift || 0;
  for (let i = 0; i < 3; i++) {
    const dy = i === 2 ? -lift * h * 1.1 : 0, sx = x - w * .34 + i * w * .03, sy = gy - h * (.82 + i * .09) + dy;
    ctx.fillStyle = C.fill; ctx.strokeStyle = C.mute; ctx.lineWidth = lw * .55;
    ctx.beginPath(); ctx.roundRect(sx, sy, w * .62, h * .9, 6); ctx.fill(); ctx.stroke();
  }
  ctx.strokeStyle = C.ink; ctx.lineWidth = lw; ctx.fillStyle = C.paper;
  ctx.beginPath(); ctx.moveTo(x - w / 2, gy - h * .55); ctx.lineTo(x - w / 2 + w * .06, gy); ctx.lineTo(x + w / 2 - w * .06, gy); ctx.lineTo(x + w / 2, gy - h * .55); ctx.closePath(); ctx.fill(); ctx.stroke();
  ctx.restore();
  return { mouth: [x, gy - h * .55], top: gy - h };
}
// The ground line ("system line"), drawn in the light tone, with an optional accent run [from, to] in x.
function ground(x0, x1, y, run) {
  const ctx = g(), C = SE.C;
  ctx.save(); ctx.lineCap = 'round'; ctx.strokeStyle = C.tint; ctx.lineWidth = SE.LW;
  ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
  if (run && Math.abs(run[1] - run[0]) > 1) { ctx.strokeStyle = C.accent; ctx.beginPath(); ctx.moveTo(run[0], y); ctx.lineTo(run[1], y); ctx.stroke(); }
  ctx.restore();
}

// The numbered step strip: a baseline in the light tone with one dot per step and its number and name under it.
// ticks: [{x, n, name, lx?}] in the order the thing travels (right to left is fine). prog: how far the accent run has
// gone, in steps (0 = at the first tick, ticks.length - 1 = at the last); reached dots fill with the accent. The
// number is ink, the name is the label grey; both are one text box each, measured like all words.
function steps(ticks, y, prog, o = {}) {
  const ctx = g(), C = SE.C, n = ticks.length, size = o.size || 28, r = o.r || 10, pad = o.pad ?? 60;
  const xs = ticks.map(k => k.x), lo = Math.min(...xs) - pad, hi = Math.max(...xs) + pad;
  ctx.save(); ctx.lineCap = 'round'; ctx.strokeStyle = C.tint; ctx.lineWidth = o.lw || 6;
  ctx.beginPath(); ctx.moveTo(o.x0 ?? lo, y); ctx.lineTo(o.x1 ?? hi, y); ctx.stroke();
  const p = clamp(prog, 0, n - 1), i0 = Math.floor(p), f = p - i0;
  if (prog > 0) {
    const xe = i0 >= n - 1 ? xs[n - 1] : lerp(xs[i0], xs[i0 + 1], f);
    ctx.strokeStyle = C.accent; ctx.beginPath(); ctx.moveTo(xs[0], y); ctx.lineTo(xe, y); ctx.stroke();
    if (o.head && prog < n - 1) { ctx.fillStyle = C.accent; ctx.beginPath(); ctx.arc(xe, y, r * 1.35, 0, Math.PI * 2); ctx.fill(); }
  }
  ticks.forEach((k, i) => {
    const on = prog >= i - 1e-6 && prog >= 0;
    ctx.beginPath(); ctx.arc(k.x, y, on ? r : r * .8, 0, Math.PI * 2);
    ctx.fillStyle = on ? C.accent : C.paper; ctx.fill();
    if (!on) { ctx.strokeStyle = C.tint; ctx.lineWidth = 4; ctx.stroke(); }
    if (!k.name && k.n == null) return;
    const num = k.n != null ? String(k.n) : '', gap = num && k.name ? size * .45 : 0;
    const wn = num ? SE.textWidth(num, { size, w: 800 }) : 0, wl = k.name ? SE.textWidth(k.name, { size, w: 700, track: 2 }) : 0;
    const x0 = (k.lx ?? k.x) - (wn + gap + wl) / 2, ty = y + (o.dy || 56);   // lx: nudge a label off its dot
    if (num) SE.text(num, x0, ty, { size, w: 800, col: C.ink });
    if (k.name) SE.text(k.name, x0 + wn + gap, ty, { size, w: 700, track: 2, col: C.mute });
  });
  ctx.restore();
}

// ---------------- camera ----------------
// One camera over the world: centre (x, y) and zoom, zoom interpolated in log space. A page passes its moves once;
// each carries a `why` (DIRECTOR section 10). More than three moves throws.
function camera(moves, base) {
  if (moves.length > 3) throw new Error(`stick-explainer: ${moves.length} camera moves; the kit allows at most three`);
  for (const m of moves) if (!m.why) throw new Error('stick-explainer: every camera move needs a why');
  const b = base || { x: SE.W / 2, y: SE.H / 2, z: 1 };
  return {
    moves, at(T) {
      let s = { ...b };
      for (const m of moves) {
        const u = SE.eio(seg(T, m.t0, m.t1)); if (T < m.t0) break;
        const to = { ...s, ...m.to };
        s = { x: lerp(s.x, to.x, u), y: lerp(s.y, to.y, u), z: lerpZ(s.z, to.z, u) };
      }
      return s;
    },
    apply(T) { const s = this.at(T), ctx = g(); ctx.setTransform(s.z, 0, 0, s.z, SE.W / 2 - s.x * s.z, SE.H / 2 - s.y * s.z); return s; },
  };
}

Object.assign(SE, { V, L2D, lerpZ, wJ, linkGeo, engaged, pathOf, drawGroup, alongLink, note, tray, ground, steps, camera });
})();
