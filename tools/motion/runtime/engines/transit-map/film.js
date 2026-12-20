/*
 * transit-map engine (round 2, the faithful port): a printed octilinear network drawn on by glowing pen tips, on a
 * sheet of paper lying on a dark table, under a perspective camera with tilt and depth of field. Generic: it holds no
 * network and no story. A page passes the network (NET) and the direction (DATA) to TMFilm(); see README.md here.
 * render(t) depends only on t: line growth, stations, trains, camera and counters are closed-form functions of t,
 * precomputed at load where needed (station light-up times, label placement); the paper is seeded.
 *
 * Ported 2026-11-28 from lemomo-ai/lemo-opuscar at commit 8ca0dd8:
 *   styles/transit-map/demo/film.js 1-543 (the whole engine: fillets and arc length, water and tunnel intervals,
 *   minor stops, the four line forms, piers, walking links, growth phases and light-up times, the tileable paper
 *   texture, placeLabels, the camera basis, toScreen and toPlane, the drawing helpers, the falling interchange,
 *   drawMap, regionFor, render);
 *   styles/transit-map/demo/timeline.js 392-485 (the odometer with rolling drums, the station plate standing on the
 *   sheet by the lens), made generic (rows and landings, the plate's words and bullets come from the page);
 *   styles/transit-map/demo/net.js 187-210 (pt, sid, expand: the octilinear bend), as TMFilm.net().
 * Changed for a 9:16 Short, English only:
 *   - screen space is a 1080x1920 portrait frame; the lens is the original's (focal 1883 px, 32 degrees across the
 *     short side), held upright, so the frame shows 32 degrees across and 54 degrees top to bottom;
 *   - labels hold one language: a name line and a second line in warm grey (a year or role) where the original had
 *     the native and second-language names; Inter only; the page may scale every size on the sheet (`TYPE`) so names
 *     read at phone width;
 *   - the score's events and cues are not built (no sound at this stage);
 *   - for the phone-text check: font sizes snap to whole pixels; a page may set focusCut (names too far out of focus
 *     to read are not printed in that frame), labelGap (a little more paper between a name and its line), nameFade (how fast a name comes in) and the second line's colour,
 *     size and weight; the counter drums' edge
 *     shading is lighter (the original's darker edges measured 2.7:1 against the figures);
 *   - the inked region is one fixed 3072 px canvas (the original sizes it to the region, up to 4096, every frame), so
 *     hundreds of seeks inside one task (the probe's reading pass) never run the software GPU out of memory;
 *   - classic scripts on window (TMLIB, TMPlane, TMFilm) instead of ES modules, so the canvas form can load the
 *     engine from a file URL; the page owns window.render and window.canvasReady.
 *   - texts(t) lists the words printed at t ({id, text, x, y, w, h} in the overlay canvas's pixels, which are the
 *     frame's), drawing t first if it was not the last frame drawn; a page sets window.TEXTS = film.texts so the probe
 *     times how long each word stays readable (the canvas reading contract in assets/canvas-page.js); station names,
 *     people's names under the bullets, the cartouche, the station plate and held counter values register as drawn.
 * Kept as the original: eight directions with one fillet radius, growth as drawing, pen tips with their halo, the
 * back-eased stop pop and its ring, interchanges that scale in (or fall, with shock rings), names with a paper halo
 * placed once against the finished network, levels of detail by zoom, trains on finished track, the veil, the paper,
 * light, sheet edge, table, depth of field, vignette and grade.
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
const { clamp, lerp, seg, ss, eio, eo, ei, back, monotone, mulberry, hash } = window.TMLIB;

// ---------------------------------------------------------------- network description helpers (net.js 187-210)
// ST: id -> [x, y, name, second line, tier] in G (tier 1 hub, 2 interchange, 3 named stop, 4 unnamed).
// Route items: 'ID' = the station's point; ['ID', dx, dy] = that station offset (parallel lines); [x, y] = a bend;
// '/' puts the next bend diagonal-first.
function net(G, ST, LINES, WATER = [], LINKS = []) {
  function pt(it) {
    if (typeof it === 'string') { const s = ST[it]; if (!s) throw new Error('no station ' + it); return [s[0], s[1]]; }
    if (typeof it[0] === 'string') { const s = ST[it[0]]; if (!s) throw new Error('no station ' + it[0]); return [s[0] + it[1], s[1] + it[2]]; }
    return [it[0], it[1]];
  }
  const sid = it => typeof it === 'string' ? it : (typeof it[0] === 'string' ? it[0] : null);
  function expand(route) {
    const out = [], ids = []; let diagFirst = false;
    for (const it of route) {
      if (it === '/') { diagFirst = true; continue; }
      const p = pt(it);
      if (out.length) {
        const a = out[out.length - 1], dx = p[0] - a[0], dy = p[1] - a[1], ax = Math.abs(dx), ay = Math.abs(dy);
        if (ax > 1e-6 && ay > 1e-6 && Math.abs(ax - ay) > 1e-6) {
          const d = Math.min(ax, ay), sx = Math.sign(dx), sy = Math.sign(dy);
          const bend = diagFirst ? [a[0] + sx * d, a[1] + sy * d] : [p[0] - sx * d, p[1] - sy * d];
          out.push(bend); ids.push(null);
        }
      }
      out.push(p); ids.push(sid(it)); diagFirst = false;
    }
    return { pts: out, ids };
  }
  return { G, ST, LINES, WATER, LINKS, pt, sid, expand };
}

function TMFilm(NET, TL) {
const DEFAULTS = {
  // required: DUR, SHEET [x0, y0, x1, y1] (world units), PHASES, camera(t) -> {x, y, z, tilt, head, ap, focus?, far?, vig?, dim?}
  TYPE: 1,                                      // scale of every printed size on the sheet (labels, bullets)
  LABEL_PREF: {}, nameAt: null, labelOnly: null, forceLabel: () => 0, hubLabelScale: z => clamp(Math.pow(.85 / z, .6), 1, 1.75),
  noRoundel: [], roundelPos: {}, roundelAlpha: () => 1, roundelScale: z => clamp(Math.pow(.9 / z, .55), 1, 1.8),
  drops: {}, dropRing: null,
  veil: () => 0, stationDim: () => 1, highlight: () => {},
  waterLabels: null, riverLabels: () => {}, furniture: () => {}, annotations: () => {}, trains: () => {}, overlay: () => {},
  init: () => {},
  edgeMargin: 24,                              // px: a name (station or bullet) is not printed while the frame edge would cut it
  focusCut: null,                               // blur (px) past which a name is not printed; null: always printed
  nameFade: .28,
  nameSize: 17,
  labelGap: 0,                                  // extra clearance (sheet px) between a station and its name
  secondColor: '#4a4740', secondScale: 1,       // the second line under a station name (a year or role)                                 // a person's name under the line bullet (sheet px, before TYPE)                                // seconds a name takes to come in
};
const DATA = { ...DEFAULTS, ...TL };
const { G, ST, LINES, WATER = [], LINKS = [], expand, pt: gpt } = NET;
const DUR = DATA.DUR;
const TY = DATA.TYPE;
let REG = [];
// screen space: a 1080 x 1920 reference frame (the canvases may be any size with that aspect)
const RW = 1080, RH = 1920, CX = RW / 2, CY = RH / 2;
function regBox(id, text, X0, Y0, X1, Y1, a, minH) {
  if (a < .5 || !text) return;
  if (!(X0 >= 0 && Y0 >= 0 && X1 <= RW && Y1 <= RH)) return;
  if (Y1 - Y0 < minH) return;
  REG.push({ id: String(id), text, x0: X0, y0: Y0, x1: X1, y1: Y1 });
}
function regW(id, text, x0, y0, x1, y1, a = 1, minH = 14) {
  const b = CUR.b; if (!b) return;
  const q = [[x0, y0], [x1, y0], [x0, y1], [x1, y1]].map(([x, y]) => toScreen(b, x, y)); if (q.some(p => !p)) return;
  const xs = q.map(p => p[0]), ys = q.map(p => p[1]);
  regBox(id, text, Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), a, minH);
}
function regS(id, text, x0, y0, x1, y1, a = 1) { regBox(id, text, x0, y0, x1, y1, a, 8); }
const RG = { regW, regS };
const CUR = { b: null, view: null };
const DEG = Math.PI / 180, FOV = 32 * DEG, FOCAL = 540 / Math.tan(FOV / 2);
const INK = '#1b1c1e', PAPER = '#f2eee5', MUTED = '#77736b', RIVERC = '#bcd6ea', RIVERE = '#8fb5d6', SECOND = DATA.secondColor;
// font sizes snap to whole sheet pixels: a size that drifts by fractions (hub names growing as the camera pulls back)
// rasterises a hair differently on a fresh page, and the canvas checks compare fresh and warm seeks pixel for pixel
const F = (w, px) => `${w} ${Math.round(px)}px Inter`;
// depth-of-field blur (reference px) where a sheet point lands: the same formula as the plane's second pass
function blurAt(x, y) {
  const b = CUR.b, v = CUR.view; if (!b || !v || !v.ap) return 0;
  const q = toScreen(b, x, y); if (!q) return 99;
  return v.ap * Math.abs(q[2] - b.D * (v.focus || 1)) / q[2];
}
// a name whose blur would pass DATA.focusCut is not printed in this frame (levels of detail by focus): it cuts out
// rather than smearing, so a word is either readable or absent (the phone-text check measures every frame it reads)
const outOfFocus = (x, y) => DATA.focusCut != null && blurAt(x, y) > DATA.focusCut;
// a sheet box [x0, y0]-[x1, y1] lands wholly inside the frame (DATA.edgeMargin px in from each edge): a station name
// or a person's name under a line bullet is not printed in a frame where the frame edge would cut it (it cuts out, like
// a name out of focus)
function inFrame(x0, y0, x1, y1) {
  const b = CUR.b, m = DATA.edgeMargin; if (!b) return true;
  for (const [x, y] of [[x0, y0], [x1, y0], [x0, y1], [x1, y1]]) { const q = toScreen(b, x, y);
    if (!q || q[0] < m || q[0] > RW - m || q[1] < m || q[1] > RH - m) return false; }
  return true;
}

// ---------------------------------------------------------------- geometry
function rounded(pts, r) {
  const P = pts.filter((q, i) => { if (i === 0 || i === pts.length - 1) return true; const a = pts[i - 1], b = pts[i + 1];
    return Math.abs((q[0] - a[0]) * (b[1] - q[1]) - (q[1] - a[1]) * (b[0] - q[0])) > 1e-6; });
  const out = [P[0]];
  for (let i = 1; i < P.length - 1; i++) {
    const [ax, ay] = P[i - 1], [bx, by] = P[i], [cx, cy] = P[i + 1];
    let ux = ax - bx, uy = ay - by, vx = cx - bx, vy = cy - by;
    const lu = Math.hypot(ux, uy), lv = Math.hypot(vx, vy); ux /= lu; uy /= lu; vx /= lv; vy /= lv;
    const ang = Math.acos(clamp(ux * vx + uy * vy, -1, 1));
    const tlen = Math.min(r / Math.tan(ang / 2), lu * .45, lv * .45), rr = tlen * Math.tan(ang / 2);
    const p1 = [bx + ux * tlen, by + uy * tlen], p2 = [bx + vx * tlen, by + vy * tlen];
    const bis = [ux + vx, uy + vy], bl = Math.hypot(...bis), d = rr / Math.sin(ang / 2);
    const ox = bx + bis[0] / bl * d, oy = by + bis[1] / bl * d;
    let a1 = Math.atan2(p1[1] - oy, p1[0] - ox), a2 = Math.atan2(p2[1] - oy, p2[0] - ox);
    let da = a2 - a1; while (da > Math.PI) da -= 2 * Math.PI; while (da < -Math.PI) da += 2 * Math.PI;
    out.push(p1); for (let k = 1; k < 12; k++) { const a = a1 + da * k / 12; out.push([ox + Math.cos(a) * rr, oy + Math.sin(a) * rr]); } out.push(p2);
  }
  out.push(P[P.length - 1]);
  const L = [0]; for (let i = 1; i < out.length; i++) L.push(L[i - 1] + Math.hypot(out[i][0] - out[i - 1][0], out[i][1] - out[i - 1][1]));
  return { p: out, L, total: L[L.length - 1] };
}
function project(path, x, y) {
  let best = 1e18, bl = 0; const { p, L } = path;
  for (let i = 1; i < p.length; i++) {
    const [ax, ay] = p[i - 1], [bx, by] = p[i], dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy || 1;
    const f = clamp(((x - ax) * dx + (y - ay) * dy) / l2), qx = ax + dx * f, qy = ay + dy * f, d = (x - qx) ** 2 + (y - qy) ** 2;
    if (d < best) { best = d; bl = L[i - 1] + f * (L[i] - L[i - 1]); }
  }
  return bl;
}
function pointAt(path, len) {
  const { p, L } = path; if (len <= 0) return p[0]; if (len >= path.total) return p[p.length - 1];
  let lo = 0, hi = L.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (L[m] < len) lo = m; else hi = m; }
  const f = (len - L[lo]) / (L[hi] - L[lo] || 1); return [lerp(p[lo][0], p[hi][0], f), lerp(p[lo][1], p[hi][1], f)];
}
function dirAt(path, len) { const a = pointAt(path, len - 2), b = pointAt(path, len + 2); return Math.atan2(b[1] - a[1], b[0] - a[0]); }
function subPath(c, path, a, b) {
  if (b < a) [a, b] = [b, a]; if (b - a < .01) return false;
  const { p, L } = path; const s = pointAt(path, a); c.moveTo(s[0], s[1]);
  for (let i = 1; i < p.length; i++) { if (L[i] <= a) continue; if (L[i] >= b) break; c.lineTo(p[i][0], p[i][1]); }
  const e = pointAt(path, b); c.lineTo(e[0], e[1]); return true;
}
const W = v => v * G;

// water: bands {line, outer, inner} and areas {area}; tunnel: true makes lines crossing it run dashed underneath
const WAT = WATER.map(w => ({ ...w, pts: (w.line || w.area).map(q => [W(q[0]), W(q[1])]), outerW: W(w.outer ?? .81), innerW: W(w.inner ?? .75) }));
function inPoly(poly, x, y) { let ins = false; for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) { const [xi, yi] = poly[i], [xj, yj] = poly[j]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) ins = !ins; } return ins; }
function distPoly(poly, x, y) { let best = 1e18; for (let i = 1; i < poly.length; i++) { const [ax, ay] = poly[i - 1], [bx, by] = poly[i], dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy || 1; const f = clamp(((x - ax) * dx + (y - ay) * dy) / l2); best = Math.min(best, Math.hypot(x - ax - dx * f, y - ay - dy * f)); } return best; }
function inWater(x, y) {
  for (const w of WAT) { if (!w.tunnel) continue;
    if (w.area) { if (inPoly(w.pts, x, y) || distPoly([...w.pts, w.pts[0]], x, y) < 7.5) return true; }
    else if (distPoly(w.pts, x, y) < w.outerW / 2 + 7.5) return true; }
  return false;
}

// ---------------------------------------------------------------- modes (line form carries the mode; colour carries identity)
const MODES = {
  metro: { lw: 15, fillet: 34, minor: true }, light: { lw: 7, fillet: 30 },
  bus: { lw: 15, fillet: 34, hollow: true, square: true, surface: true }, ferry: { lw: 7, fillet: 30, lane: 25, square: true, surface: true, pier: true },
};
const modeOf = L => MODES[L.mode || (L.thin ? 'light' : 'metro')];
const lum = hex => { const v = [1, 3, 5].map(i => { const c = parseInt(hex.slice(i, i + 2), 16) / 255; return c <= .04045 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4); }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
const inkOn = L => L.ink ?? lum(L.color) > .4;

// ---------------------------------------------------------------- network build
const PATHS = {};
const LINE = {};
for (const L of LINES) {
  LINE[L.id] = L;
  for (const key of ['route', 'branch']) {
    if (!L[key]) continue;
    const ex = expand(L[key]);
    const path = rounded(ex.pts.map(q => [W(q[0]), W(q[1])]), modeOf(L).fillet);
    path.line = L.id; path.color = L.color; path.key = L.id + (key === 'branch' ? 'b' : '');
    path.st = [];
    L[key].forEach(it => { if (it === '/') return; const id = NET.sid(it); if (!id) return; const q = gpt(it); path.st.push({ id, x: W(q[0]), y: W(q[1]), s: project(path, W(q[0]), W(q[1])) }); });
    path.tun = []; let inT = false, s0 = 0;
    for (let s = 0; s <= path.total; s += 4) { const q = pointAt(path, s); const now = !modeOf(L).surface && inWater(q[0], q[1]);
      if (now && !inT) { inT = true; s0 = s; } if (!now && inT) { inT = false; path.tun.push([s0, s]); } }
    if (inT) path.tun.push([s0, path.total]);
    path.minor = [];
    const st = [...path.st].sort((a, b) => a.s - b.s);
    if (L.minor !== false) for (let i = 1; i < st.length; i++) {
      const gap = st[i].s - st[i - 1].s, n = Math.floor(gap / 78);
      for (let k = 1; k < n; k++) { const s = st[i - 1].s + gap * k / n; if (path.tun.some(([a, b]) => s > a - 20 && s < b + 20)) continue; path.minor.push(s); }
    }
    PATHS[path.key] = path;
  }
}
const SNODE = {};
for (const path of Object.values(PATHS)) for (const q of path.st) {
  const n = SNODE[q.id] || (SNODE[q.id] = { id: q.id, pts: [], lines: new Set() });
  // one point per path (the original keeps one per line): a branch that comes back through a station it already
  // passed (a person returning to a lab) widens the capsule to hold both tracks
  if (!n.pts.some(p => p.path === path.key)) n.pts.push({ line: path.line, x: q.x, y: q.y, path: path.key, s: q.s });
  n.lines.add(path.line);
}
for (const n of Object.values(SNODE)) {
  const s = ST[n.id]; n.name = s[2]; n.sub = s[3]; n.tier = s[4]; n.x = W(s[0]); n.y = W(s[1]);
  const xs = n.pts.map(p => p.x), ys = n.pts.map(p => p.y);
  n.box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  n.cx = (n.box[0] + n.box[2]) / 2; n.cy = (n.box[1] + n.box[3]) / 2;
}

// ---------------------------------------------------------------- growth phases
const PH = DATA.PHASES.map(ph => {
  const path = PATHS[ph.path]; if (!path) throw new Error('no path ' + ph.path);
  const fa = path.st.find(q => q.id === ph.a), fb = ph.bLast ? path.st.filter(q => q.id === ph.b).pop() : path.st.find(q => q.id === ph.b);
  if (!fa || !fb) throw new Error('phase station missing ' + ph.path + ' ' + ph.a + ' ' + ph.b);
  const o = { ...ph, path, s0: fa.s, s1: fb.s };
  if (ph.keys) { const ks = ph.keys.map(([t, id]) => [t, Math.abs(path.st.find(q => q.id === id).s - o.s0) / Math.abs(o.s1 - o.s0)]); o.f = monotone(ks); o.t0 = ks[0][0]; o.t1 = ks[ks.length - 1][0]; }
  else o.f = t => { const u = seg(t, o.t0, o.t1); return ph.lin ? u : (u < .5 ? 2 * u * u : 1 - 2 * (1 - u) * (1 - u)) * .35 + u * .65; };
  return o;
});
const phaseHead = (o, t) => t <= o.t0 ? o.s0 : t >= o.t1 ? o.s1 : lerp(o.s0, o.s1, clamp(o.f(t)));
function arrival(o, s) {
  const lo0 = Math.min(o.s0, o.s1) - 1, hi0 = Math.max(o.s0, o.s1) + 1; if (s < lo0 || s > hi0) return Infinity;
  let a = o.t0, b = o.t1; const want = Math.abs(s - o.s0);
  for (let k = 0; k < 40; k++) { const m = (a + b) / 2; if (Math.abs(phaseHead(o, m) - o.s0) >= want - .5) b = m; else a = m; }
  return b;
}
for (const n of Object.values(SNODE)) {
  for (const p of n.pts) { p.tl = Infinity; for (const o of PH) if (o.path.key === p.path) p.tl = Math.min(p.tl, arrival(o, p.s)); }
  const ts = n.pts.map(p => p.tl).sort((a, b) => a - b);
  n.t1 = ts[0]; n.t2 = ts.length > 1 ? ts[1] : Infinity;
}
for (const path of Object.values(PATHS)) path.minorT = path.minor.map(s => { let tl = Infinity; for (const o of PH) if (o.path === path) tl = Math.min(tl, arrival(o, s)); return tl; });
const lineStart = {}; for (const o of PH) { const k = o.path.line; if (!(k in lineStart) || o.t0 < lineStart[k].t0) lineStart[k] = o; }

// ---------------------------------------------------------------- paper texture (tileable, seeded)
function paperTexture() {
  const N = 1024, c = document.createElement('canvas'); c.width = c.height = N; const g = c.getContext('2d');
  const img = g.createImageData(N, N), d = img.data, R = mulberry(7);
  const lat = (p, seed) => { const a = new Float32Array(p * p); const r = mulberry(seed); for (let i = 0; i < a.length; i++) a[i] = r(); return a; };
  const L1 = lat(16, 3), L2 = lat(64, 5), L3 = lat(256, 9);
  const vn = (a, p, x, y) => { const xi = Math.floor(x), yi = Math.floor(y), fx = x - xi, fy = y - yi, ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
    const at = (i, j) => a[((j % p + p) % p) * p + ((i % p + p) % p)];
    return lerp(lerp(at(xi, yi), at(xi + 1, yi), ux), lerp(at(xi, yi + 1), at(xi + 1, yi + 1), ux), uy); };
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const i = (y * N + x) * 4, u = x / N, v = y / N;
    const cloud = .55 * vn(L1, 16, u * 16, v * 16) + .3 * vn(L2, 64, u * 64, v * 64) + .15 * vn(L3, 256, u * 256, v * 256);
    d[i] = cloud * 255; d[i + 1] = (R() * .6 + vn(L3, 256, u * 256, v * 256) * .4) * 255; d[i + 2] = 0; d[i + 3] = 255;
  }
  g.putImageData(img, 0, 0);
  const f = document.createElement('canvas'); f.width = f.height = N; const fg = f.getContext('2d'); fg.fillStyle = '#000'; fg.fillRect(0, 0, N, N);
  fg.strokeStyle = '#fff'; fg.lineCap = 'round';
  for (let k = 0; k < 2600; k++) { const x = R() * N, y = R() * N, a = R() * 6.283, l = 8 + R() * 34; fg.globalAlpha = .25 + R() * .6; fg.lineWidth = .6 + R() * 1.1;
    for (const ox of [-N, 0, N]) for (const oy of [-N, 0, N]) { fg.beginPath(); fg.moveTo(x + ox, y + oy); fg.quadraticCurveTo(x + ox + Math.cos(a + .8) * l * .5, y + oy + Math.sin(a + .8) * l * .5, x + ox + Math.cos(a) * l, y + oy + Math.sin(a) * l); fg.stroke(); } }
  const fd = fg.getImageData(0, 0, N, N).data; const id2 = g.getImageData(0, 0, N, N); for (let i = 0; i < fd.length; i += 4) id2.data[i + 2] = fd[i]; g.putImageData(id2, 0, 0);
  return c;
}

// ---------------------------------------------------------------- label placement (static, on the full network)
const meas = document.createElement('canvas').getContext('2d');
const LBL = {};
function placeLabels() {
  const pts = []; for (const p of Object.values(PATHS)) for (let s = 0; s < p.total; s += 12) pts.push(pointAt(p, s));
  const grid = new Map(); const key = (x, y) => (Math.floor(x / 60)) + ',' + (Math.floor(y / 60));
  for (const q of pts) { const k = key(q[0], q[1]); (grid.get(k) || grid.set(k, []).get(k)).push(q); }
  const boxes = [];
  const nodes = Object.values(SNODE).filter(n => n.tier <= 3).sort((a, b) => a.tier - b.tier || b.lines.size - a.lines.size);
  for (const n of nodes) {
    const zs = TY * (n.tier === 1 ? 30 : n.tier === 2 ? 23 : 20), es = TY * DATA.secondScale * (n.tier === 1 ? 17 : 14), K = n.tier === 1 ? 1.35 : 1;
    meas.font = F(n.tier === 1 ? 700 : 600, zs * K); const zw = meas.measureText(n.name).width; meas.font = F(500, es * K); const ew = n.sub ? meas.measureText(n.sub).width : 0;
    const w = Math.max(zw, ew), h = (zs + (n.sub ? es + 4 * TY : 0)) * K;
    const hw = (n.box[2] - n.box[0]) / 2 + 16 + DATA.labelGap, hh = (n.box[3] - n.box[1]) / 2 + 16 + DATA.labelGap;
    const cands = [['e', hw + 6, -h / 2, 0], ['w', -hw - 6 - w, -h / 2, 1], ['ne', hw - 2, -hh - h + 6, 2], ['se', hw - 2, hh - 6, 2], ['nw', -hw + 2 - w, -hh - h + 6, 3], ['sw', -hw + 2 - w, hh - 6, 3], ['n', -w / 2, -hh - h - 2, 2.5], ['s', -w / 2, hh + 2, 2.5]];
    const pref = DATA.LABEL_PREF[n.id];
    let best = null;
    for (const [nm, ox, oy, pen] of cands) {
      const x0 = n.cx + ox, y0 = n.cy + oy, x1 = x0 + w, y1 = y0 + h;
      let sc = pen * 4 + (pref ? (pref === nm ? -1000 : 0) : 0);
      for (let gx = Math.floor(x0 / 60); gx <= Math.floor(x1 / 60); gx++) for (let gy = Math.floor(y0 / 60); gy <= Math.floor(y1 / 60); gy++) {
        for (const q of grid.get(gx + ',' + gy) || []) if (q[0] > x0 - 9 && q[0] < x1 + 9 && q[1] > y0 - 9 && q[1] < y1 + 9) sc += 3; }
      for (const b of boxes) if (x0 < b[2] && x1 > b[0] && y0 < b[3] && y1 > b[1]) sc += 60;
      if (!best || sc < best.sc) best = { sc, nm, x0, y0, w, h };
    }
    boxes.push([best.x0 - 4, best.y0 - 4, best.x0 + best.w + 4, best.y0 + best.h + 4]);
    const right = best.nm === 'w' || best.nm === 'nw' || best.nm === 'sw';
    const centre = best.nm === 'n' || best.nm === 's';
    LBL[n.id] = { nm: best.nm, hw, hh, zs, es, align: right ? 'right' : centre ? 'center' : 'left' };
  }
}

// ---------------------------------------------------------------- camera
function basis(c) {
  const th = c.head * DEG, ti = c.tilt * DEG;
  const Fv = [Math.sin(th) * Math.sin(ti), -Math.cos(th) * Math.sin(ti), -Math.cos(ti)];
  const R = [Math.cos(th), Math.sin(th), 0];
  const U = [Fv[1] * R[2] - Fv[2] * R[1], Fv[2] * R[0] - Fv[0] * R[2], Fv[0] * R[1] - Fv[1] * R[0]];
  const D = FOCAL / c.z;
  const pos = [c.x - Fv[0] * D, c.y - Fv[1] * D, -Fv[2] * D];
  return { pos, F: Fv, R, Up: U, focal: FOCAL, D, c };
}
function toScreen(b, x, y, z = 0) {
  const v = [x - b.pos[0], y - b.pos[1], z - b.pos[2]];
  const zc = v[0] * b.F[0] + v[1] * b.F[1] + v[2] * b.F[2]; if (zc <= 1) return null;
  const xc = v[0] * b.R[0] + v[1] * b.R[1] + v[2] * b.R[2], yc = v[0] * b.Up[0] + v[1] * b.Up[1] + v[2] * b.Up[2];
  return [CX + FOCAL * xc / zc, CY - FOCAL * yc / zc, zc];
}
function toPlane(b, sx, sy, maxT) {
  const px = sx - CX, py = CY - sy;
  const d = [b.F[0] * FOCAL + b.R[0] * px + b.Up[0] * py, b.F[1] * FOCAL + b.R[1] * px + b.Up[1] * py, b.F[2] * FOCAL + b.R[2] * px + b.Up[2] * py];
  const l = Math.hypot(...d); d[0] /= l; d[1] /= l; d[2] /= l;
  let t = d[2] < -1e-4 ? -b.pos[2] / d[2] : maxT; t = Math.min(t, maxT);
  return [b.pos[0] + d[0] * t, b.pos[1] + d[1] * t, t];
}
const CAM = DATA.camera;

// ---------------------------------------------------------------- drawing helpers (world space)
function stopDot(c, x, y, color, r = 8.5, ring = 4.6) { c.beginPath(); c.arc(x, y, r, 0, 7); c.fillStyle = '#fff'; c.fill(); c.lineWidth = ring; c.strokeStyle = color; c.stroke(); }
function capsule(c, n, sc = 1, lw = 5.5) {
  const pad = 13, [x0, y0, x1, y1] = n.box, w = (x1 - x0) / 2 + pad, h = (y1 - y0) / 2 + pad;
  c.save(); c.translate(n.cx, n.cy); c.scale(sc, sc);
  c.beginPath(); c.roundRect(-w, -h, 2 * w, 2 * h, Math.min(w, h)); c.fillStyle = '#fff'; c.fill(); c.lineWidth = lw; c.strokeStyle = INK; c.stroke();
  c.restore();
}
function labelText(c, n, a, scaleK = 1) {
  const L = LBL[n.id]; if (!L || a <= .01 || outOfFocus(n.cx, n.cy)) return;
  const k = scaleK, zs = L.zs * k, es = L.es * k, { hw, hh } = L;
  const nm = DATA.nameAt ? DATA.nameAt(n, c.__t) : [n.name, n.sub];
  const h = zs + (nm[1] ? es + 4 * TY * k : 0);
  const P = { e: [hw + 6, -h / 2], w: [-hw - 6, -h / 2], ne: [hw - 2, -hh - h + 6], se: [hw - 2, hh - 6], nw: [-hw + 2, -hh - h + 6], sw: [-hw + 2, hh - 6], n: [0, -hh - h - 2], s: [0, hh + 2] }[L.nm];
  const ox = P[0], oy = P[1];
  // the frame edge would cut it: not printed in this frame (it cuts out, like a name out of focus)
  c.font = F(n.tier === 1 ? 700 : 600, zs); let w0 = c.measureText(nm[0]).width;
  if (nm[1]) { c.font = F(DATA.secondWeight || 500, es); w0 = Math.max(w0, c.measureText(nm[1]).width); }
  const bx = n.cx + (L.align === 'left' ? ox : L.align === 'right' ? ox - w0 : ox - w0 / 2);
  if (!inFrame(bx, n.cy + oy, bx + w0, n.cy + oy + h)) return;
  c.save(); c.globalAlpha *= a; c.textAlign = L.align; c.textBaseline = 'top';
  c.translate(n.cx, n.cy);
  c.lineJoin = 'round'; c.strokeStyle = 'rgba(242,238,229,.92)';
  c.font = F(n.tier === 1 ? 700 : 600, zs); const wz = c.measureText(nm[0]).width; c.lineWidth = 5 * TY * k; c.strokeText(nm[0], ox, oy); c.fillStyle = INK; c.fillText(nm[0], ox, oy);
  let we = 0;
  if (nm[1]) { c.font = F(DATA.secondWeight || 500, es); we = c.measureText(nm[1]).width; c.fillStyle = SECOND; c.strokeText(nm[1], ox, oy + zs + 3 * TY * k); c.fillText(nm[1], ox, oy + zs + 3 * TY * k); }
  c.restore();
  const w = Math.max(wz, we), lx = L.align === 'left' ? ox : L.align === 'right' ? ox - w : ox - w / 2;
  regW('st-' + n.id, nm[0] + (nm[1] ? ' ' + nm[1] : ''), n.cx + lx, n.cy + oy, n.cx + lx + w, n.cy + oy + h, a, 26);
}
function roundel(c, x, y, line, sc, r = 25) {
  const L = LINE[line]; c.save(); c.translate(x, y); c.scale(sc * TY, sc * TY);
  c.beginPath(); if (modeOf(L).square) c.roundRect(-24, -24, 48, 48, 12); else c.arc(0, 0, r, 0, 7); c.fillStyle = L.color; c.fill();
  const txt = L.bullet ?? L.id;
  c.fillStyle = inkOn(L) ? INK : '#fff';
  c.font = F(800, txt.length > 2 ? 15 : txt.length > 1 ? 22 : 27); c.textAlign = 'center'; c.textBaseline = 'middle';
  c.fillText(txt, 0, 1.5); c.restore();
}
function tipGlow(c, x, y, color, a) {
  const rgb = [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)).join(',');
  const g = c.createRadialGradient(x, y, 0, x, y, 80); g.addColorStop(0, `rgba(${rgb},${.45 * a})`); g.addColorStop(.4, `rgba(${rgb},${.14 * a})`); g.addColorStop(1, `rgba(${rgb},0)`);
  c.fillStyle = g; c.beginPath(); c.arc(x, y, 80, 0, 7); c.fill();
  c.save(); c.globalAlpha = a; c.beginPath(); c.arc(x, y, 11, 0, 7); c.fillStyle = '#fff'; c.shadowColor = `rgba(${rgb},1)`; c.shadowBlur = 22; c.fill(); c.shadowBlur = 0; c.lineWidth = 5; c.strokeStyle = color; c.stroke(); c.restore();
}
function train(c, path, s, color, a, scale = 1) {
  const q = pointAt(path, s), ang = dirAt(path, s);
  c.save(); c.globalAlpha *= a; c.translate(q[0], q[1]); c.rotate(ang); c.scale(scale, scale);
  c.beginPath(); c.roundRect(-20, -7, 40, 14, 7); c.fillStyle = '#fff'; c.fill(); c.lineWidth = 2.6; c.strokeStyle = INK; c.stroke();
  c.fillStyle = color; for (const wx of [-10, 0, 10]) c.fillRect(wx - 3.2, -2.8, 6.4, 5.6);
  c.restore();
}
function surfaceLine(c, path, a, b, L, M, z) {
  c.save(); c.lineCap = 'round'; c.lineJoin = 'round';
  const px = 1 / Math.max(z, .01);
  if (M.hollow) {
    const e = Math.max(4, 2.5 * px), w = Math.max(M.lw, 2 * e + 2.5 * px);
    if (lum(L.color) > .4) { c.strokeStyle = INK; c.lineWidth = w + 2 * Math.max(1.5, px); c.beginPath(); subPath(c, path, a, b); c.stroke(); }
    c.strokeStyle = L.color; c.lineWidth = w; c.beginPath(); subPath(c, path, a, b); c.stroke();
    c.globalCompositeOperation = 'destination-out'; c.lineWidth = w - 2 * e; c.lineCap = 'butt'; c.beginPath(); subPath(c, path, a + 1, b - 1); c.stroke();
  } else if (M.lane) {
    c.globalCompositeOperation = 'destination-out'; c.lineWidth = Math.max(M.lane, 10 * px); c.beginPath(); subPath(c, path, a, b); c.stroke();
    c.globalCompositeOperation = 'source-over'; c.strokeStyle = L.color; c.lineWidth = M.lw; c.beginPath(); subPath(c, path, a, b); c.stroke();
  }
  c.restore();
}
function pier(c, x, y, color, sc = 1) { c.save(); c.translate(x, y); c.scale(sc, sc); c.beginPath(); c.roundRect(-8.5, -8.5, 17, 17, 4); c.fillStyle = '#fff'; c.fill(); c.lineWidth = 4; c.strokeStyle = color; c.stroke(); c.restore(); }
function drawLinks(c, t) {
  for (const k of LINKS) {
    const A = SNODE[k.a], B = SNODE[k.b]; if (!A || !B) continue;
    const t0 = Math.max(A.t1, B.t1); if (t < t0) continue;
    const u = eo(seg(t, t0, t0 + .35)), x1 = lerp(A.cx, B.cx, u), y1 = lerp(A.cy, B.cy, u);
    c.save(); c.lineCap = 'round';
    if (k.out) { const len = Math.hypot(x1 - A.cx, y1 - A.cy), n = Math.floor(len / 8); c.fillStyle = INK;
      for (let i = 0; i <= n; i++) { const f = n ? i / n : 0; c.beginPath(); c.arc(lerp(A.cx, x1, f), lerp(A.cy, y1, f), 1.5, 0, 7); c.fill(); } }
    else { c.strokeStyle = INK; c.lineWidth = 6 + 2 * 5.5; c.beginPath(); c.moveTo(A.cx, A.cy); c.lineTo(x1, y1); c.stroke();
      c.strokeStyle = '#fff'; c.lineWidth = 6; c.stroke(); }
    c.restore();
  }
}
function dropRing(c, n, k2) {
  if (k2 < 0) return;
  if (k2 < .9) { const v = k2 / .9, cols = [...n.pts].sort((p, q) => p.tl - q.tl).map(p => LINE[p.line].color);
    c.save(); c.globalAlpha *= (1 - v) * .75; c.lineWidth = 7; c.strokeStyle = INK; c.beginPath(); c.arc(n.cx, n.cy, 30 + 230 * eo(v), 0, 7); c.stroke();
    cols.forEach((col, i) => { c.lineWidth = 5; c.strokeStyle = col; c.beginPath(); c.arc(n.cx, n.cy, 26 - 4 * i + (170 - 50 * i) * eo(clamp(v * (1.15 + .15 * i))), 0, 7); c.stroke(); });
    c.restore(); }
  capsule(c, n, 1 + .18 * Math.exp(-k2 * 14) * Math.cos(k2 * 40), 7);
}
function fallingCapsule(c, t) {
  for (const id of Object.keys(DATA.drops)) {
    const n = SNODE[id]; if (!n) continue; const k = t - n.t2; if (!(k > -.42 && k < 0)) continue;
    const u = 1 + k / .42, h = 1 - ei(u);
    c.save();
    c.globalAlpha = .35 * u; c.fillStyle = '#000'; c.filter = `blur(${(14 * h).toFixed(1)}px)`;
    c.beginPath(); c.ellipse(n.cx + 60 * h, n.cy + 70 * h, 34 + 40 * h, 34 + 40 * h, 0, 0, 7); c.fill(); c.filter = 'none';
    c.globalAlpha = clamp(u * 2.5);
    const sc = 1 + 2.4 * h; c.translate(n.cx - 10 * h, n.cy - 30 * h); c.scale(sc, sc);
    const w = (n.box[2] - n.box[0]) / 2 + 15, hh = (n.box[3] - n.box[1]) / 2 + 15;
    c.beginPath(); c.roundRect(-Math.max(w, 28), -Math.max(hh, 28), 2 * Math.max(w, 28), 2 * Math.max(hh, 28), 28); c.fillStyle = '#fff'; c.fill(); c.lineWidth = 7; c.strokeStyle = INK; c.stroke();
    c.restore();
  }
}

// ---------------------------------------------------------------- map
const SHEET = DATA.SHEET;
const HELP = () => ({ blurAt, outOfFocus, F, INK, MUTED, SECOND, PAPER, roundel, stopDot, capsule, W, pointAt, subPath, PATHS, SNODE, LINE, TY, ...RG });
function drawMap(c, t, view) {
  const z = view.z; c.__t = t;
  const lodMinor = ss(seg(z, .55, .85)), lod2 = ss(seg(z, .62, .9)), lod3 = ss(seg(z, 1.0, 1.3));
  const veil = DATA.veil(t);
  c.lineJoin = 'round'; c.lineCap = 'round';
  c.save();
  for (const w of WAT) { c.beginPath(); w.pts.forEach((q, i) => c[i ? 'lineTo' : 'moveTo'](q[0], q[1]));
    if (w.area) { c.closePath(); c.strokeStyle = RIVERE; c.lineWidth = W(.05); c.stroke(); c.fillStyle = RIVERC; c.fill(); }
    else { c.strokeStyle = RIVERE; c.lineWidth = w.outerW; c.stroke(); c.strokeStyle = RIVERC; c.lineWidth = w.innerW; c.stroke(); } }
  c.restore();
  (DATA.waterLabels || DATA.riverLabels)(c, t, view, HELP());
  DATA.furniture(c, t, view, HELP());
  drawLinks(c, t);
  const active = [];
  for (const pass of [0, 1]) for (const o of PH) {
    if (t <= o.t0) continue;
    const head = phaseHead(o, t), path = o.path, L = LINE[path.line], M = modeOf(L);
    if ((pass === 0) !== !!M.surface) continue;
    const a = Math.min(o.s0, head), b = Math.max(o.s0, head);
    if (b - a < .5) continue;
    const lw = M.lw;
    if (M.surface) { surfaceLine(c, path, a, b, L, M, view.z); if (t < o.t1 + .15) active.push({ o, head, fade: 1 - seg(t, o.t1, o.t1 + .15) }); continue; }
    c.save(); c.strokeStyle = path.color; c.lineWidth = lw; c.lineCap = 'round';
    let cur = a; const cuts = path.tun.filter(([x, y]) => y > a && x < b).sort((p, q) => p[0] - q[0]);
    for (const [x, y] of cuts) {
      if (x > cur) { c.beginPath(); subPath(c, path, cur, x); c.stroke(); }
      const ta = Math.max(x, a), tb = Math.min(y, b);
      c.save(); c.lineCap = 'butt'; c.setLineDash([16, 11]); c.lineDashOffset = -ta; c.globalAlpha = .9; c.beginPath(); subPath(c, path, ta, tb); c.stroke();
      c.setLineDash([]); c.globalAlpha = .55; c.lineWidth = 2; c.strokeStyle = INK;
      for (const side of [-1, 1]) { c.beginPath(); const n = 24; for (let k = 0; k <= n; k++) { const s = lerp(ta, tb, k / n), q = pointAt(path, s), an = dirAt(path, s); const px = q[0] - Math.sin(an) * side * (lw / 2 + 5), py = q[1] + Math.cos(an) * side * (lw / 2 + 5); k ? c.lineTo(px, py) : c.moveTo(px, py); } c.stroke(); }
      c.restore(); cur = tb;
    }
    if (b > cur) { c.beginPath(); subPath(c, path, cur, b); c.stroke(); }
    c.restore();
    if (t < o.t1 + .15) active.push({ o, head, fade: 1 - seg(t, o.t1, o.t1 + .15) });
  }
  DATA.highlight(c, t, HELP());
  if (veil > 0) { c.save(); c.fillStyle = `rgba(242,238,229,${.62 * veil})`; c.fillRect(SHEET[0], SHEET[1], SHEET[2] - SHEET[0], SHEET[3] - SHEET[1]); c.restore(); DATA.highlight(c, t, HELP(), true); }
  DATA.trains(c, t, { PATHS, PH, phaseHead, train, pointAt, hash });
  if (lodMinor > 0) for (const path of Object.values(PATHS)) {
    if (!modeOf(LINE[path.line]).minor) continue;
    path.minor.forEach((s, i) => { const tl = path.minorT[i]; if (t < tl) return; const q = pointAt(path, s), k = t - tl;
      c.save(); c.globalAlpha = lodMinor * (1 - .6 * veil); stopDot(c, q[0], q[1], path.color, 6.5 * (.6 + .4 * back(seg(k, 0, .25), 3)), 3.6); c.restore(); });
  }
  for (const n of Object.values(SNODE)) {
    if (t < n.t1) continue;
    const k1 = t - n.t1, multi = n.pts.length > 1, inter = t >= n.t2 && multi;
    const dim = DATA.stationDim(n, t, veil);
    c.save(); c.globalAlpha = dim;
    if (!inter) {
      if (n.tier <= 3 || lodMinor > 0) { const p = n.pts.reduce((a, b) => a.tl <= b.tl ? a : b); const col = LINE[p.line].color;
        const sc = .6 + .4 * back(seg(k1, 0, .28), 3);
        if (k1 < .6) { c.save(); c.globalAlpha *= (1 - k1 / .6) * .6; c.lineWidth = 3; c.strokeStyle = col; c.beginPath(); c.arc(p.x, p.y, 10 + 32 * eo(k1 / .6), 0, 7); c.stroke(); c.restore(); }
        c.globalAlpha *= n.tier <= 3 ? 1 : lodMinor; if (modeOf(LINE[p.line]).pier) pier(c, p.x, p.y, col, sc); else stopDot(c, p.x, p.y, col, 8.5 * sc, 4.6); }
    } else {
      const k2 = t - n.t2, drop = DATA.drops[n.id];
      if (drop) (DATA.dropRing || dropRing)(c, n, k2, { capsule, INK });
      else { const u = seg(k2, 0, .22), sc = lerp(2.0, 1, eo(u));
        if (k2 < .55) { c.save(); c.globalAlpha *= (1 - k2 / .55) * .5; c.lineWidth = 3.5; c.strokeStyle = INK; c.beginPath(); c.arc(n.cx, n.cy, 18 + 46 * eo(k2 / .55), 0, 7); c.stroke(); c.restore(); }
        c.globalAlpha *= clamp(u * 3); capsule(c, n, sc); }
    }
    c.restore();
  }
  for (const { o, head, fade } of active) { const q = pointAt(o.path, head); tipGlow(c, q[0], q[1], o.path.color, fade * (o.glow ?? 1)); }
  for (const [id, o] of Object.entries(lineStart)) {
    if (DATA.noRoundel.includes(id)) continue;
    const u = seg(t, o.t0 - .05, o.t0 + .3); if (u <= 0) continue;
    const p = pointAt(o.path, o.s0), an = dirAt(o.path, o.s0 + (o.s1 > o.s0 ? 3 : -3)) + (o.s1 > o.s0 ? Math.PI : 0);
    const rp = DATA.roundelPos[id]; const rx = rp ? W(rp[0]) : p[0] + Math.cos(an) * 44 * TY, ry = rp ? W(rp[1]) : p[1] + Math.sin(an) * 44 * TY;
    c.save(); c.globalAlpha = (1 - .6 * veil) * DATA.roundelAlpha(t, id, z);
    roundel(c, rx, ry, id, back(u, 2.2) * DATA.roundelScale(z));
    const yr = o.yearLabel; if (yr && !outOfFocus(rx, ry)) { const ys = DATA.roundelScale(z) * TY; c.font = F(700, DATA.nameSize * ys); c.fillStyle = INK; c.textAlign = 'center'; c.textBaseline = 'top'; c.globalAlpha *= seg(t, o.t0 + .1, o.t0 + .1 + DATA.nameFade);
      const hw = c.measureText(yr).width / 2, ty0 = ry + 30 * ys; if (inFrame(rx - hw, ty0, rx + hw, ty0 + DATA.nameSize * ys)) { c.fillText(yr, rx, ty0); regW('name-' + id, yr, rx - hw, ty0, rx + hw, ty0 + DATA.nameSize * ys, c.globalAlpha); } }
    c.restore();
  }
  for (const n of Object.values(SNODE)) {
    if (n.tier > 3 || t < n.t1) continue;
    const only = DATA.labelOnly && DATA.labelOnly(t); if (only && !only.includes(n.id)) continue;
    const vis = n.tier === 1 ? 1 : n.tier === 2 ? lod2 : lod3;
    const forced = DATA.forceLabel(n, t);
    const a = Math.max(vis, forced) * seg(t, n.t1 + .02, n.t1 + .02 + DATA.nameFade) * DATA.stationDim(n, t, veil);
    if (a <= 0) continue;
    labelText(c, n, a, n.tier === 1 ? DATA.hubLabelScale(z) : 1);
  }
  DATA.annotations(c, t, view, HELP());
  fallingCapsule(c, t);
}

// ---------------------------------------------------------------- props in screen space (timeline.js 392-485, made generic)
// The odometer: a dark enamel plate with cream rolling drums. Each row lands only on sourced values; between two
// landings the drums spin (blurred, unreadable) and settle on the next value.
function digitsAt(v, n) { const out = []; for (let i = n - 1; i >= 0; i--) { const p = Math.pow(10, i); const d = Math.floor(v / p) % 10; const rest = v % p; const roll = p === 1 ? v % 1 : (rest > p - 1 ? rest - (p - 1) : 0); out.push(d + (p === 1 ? v % 1 : roll)); } return out; }
function drum(c, x, y, w, h, pos, dim, blur = 0) {
  c.save(); c.beginPath(); c.roundRect(x, y, w, h, 5); c.clip();
  const g = c.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, '#c9c3b6'); g.addColorStop(.18, '#efe9dc'); g.addColorStop(.5, '#faf6ee'); g.addColorStop(.82, '#efe9dc'); g.addColorStop(1, '#c9c3b6');
  c.fillStyle = g; c.fillRect(x, y, w, h);
  const d = Math.floor(pos) % 10, f = pos - Math.floor(pos);
  c.font = F(800, h * .7); c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = dim ? 'rgba(27,28,30,.28)' : '#1b1c1e';
  const n = blur > 0 ? 7 : 1;
  for (let k = 0; k < n; k++) { const off = n > 1 ? (k / (n - 1) - .5) * blur * h * .9 : 0; c.globalAlpha = n > 1 ? .26 : 1;
    for (const dd of [-1, 0, 1, 2]) c.fillText(String((d + dd + 10) % 10), x + w / 2, y + h / 2 + (dd - f) * h + 2 + off); }
  c.globalAlpha = 1;
  const sh = c.createLinearGradient(0, y, 0, y + h); sh.addColorStop(0, 'rgba(0,0,0,.16)'); sh.addColorStop(.25, 'rgba(0,0,0,0)'); sh.addColorStop(.75, 'rgba(0,0,0,0)'); sh.addColorStop(1, 'rgba(0,0,0,.16)'); c.fillStyle = sh; c.fillRect(x, y, w, h);
  c.restore();
}
// row: {label, sub?, digits, lands: [[t, value], ...] (sourced values only), spin (s, default 1.4), unit?, unitSub?}
// unit may be a function of the value on the drums (e.g. LAB / LABS)
function rowCells(row, t) {
  const L = row.lands, sp = row.spin ?? 1.4, n = row.digits;
  let i = L.findIndex(([tl]) => t < tl);           // the next landing still to come
  if (i === -1) return { cells: digitsAt(L[L.length - 1][1], n).map(p => ({ pos: p, blur: 0 })), held: String(L[L.length - 1][1]) };
  const [b, v] = L[i], a = b - sp;
  if (t <= a) { if (i === 0) return { cells: digitsAt(v, n).map(p => ({ pos: p, blur: 0, dim: true })), held: null };
    return { cells: digitsAt(L[i - 1][1], n).map(p => ({ pos: p, blur: 0 })), held: String(L[i - 1][1]) }; }
  const target = digitsAt(v, n), rem = b - t, wake = seg(t, a, a + .5);
  const rates = [3, 9, 17, 26, 34, 41].slice(0, n);
  if (sp >= 1.2) return { cells: target.map((p, j) => { const rate = rates[Math.min(j, rates.length - 1)] * wake; const g = rem < 1.2 ? Math.pow(rem / 1.2, 2) * 1.2 : rem;
    return { pos: ((p - rate * g) % 10 + 10) % 10, blur: clamp(rate * (rem < 1.2 ? 2 * rem / 1.2 : 1) / 6) }; }), held: null };
  // a short spin (the page's choice, for phone reading): slower drums that settle with a cubic ease and stop blurring
  // 0.15 s before they land, so no half-rolled figure is on screen when the value becomes readable
  const k = sp / 1.4;
  return { cells: target.map((p, j) => { const rate = rates[Math.min(j, rates.length - 1)] * wake * k; const g = sp * Math.pow(rem / sp, 3);
    return { pos: ((p - rate * g) % 10 + 10) % 10, blur: rem < .15 ? 0 : clamp(rate * rem / sp / 6) }; }), held: null };
}
// spec: {x, y, w, rh, rows, vis: t -> 0..1, scale}
function odometer(c, t, spec) {
  const vis = spec.vis(t); if (vis <= 0) return;
  const k = spec.scale || 1, rh = (spec.rh || 86);
  const x = spec.x - 30 * (1 - eo(vis)), y = spec.y, w = spec.w, h = 26 + spec.rows.length * rh;
  c.save(); c.globalAlpha = vis; c.translate(x, y); c.scale(k, k);
  c.shadowColor = 'rgba(0,0,0,.35)'; c.shadowBlur = 18; c.shadowOffsetY = 6;
  c.beginPath(); c.roundRect(0, 0, w, h, 14); const pg = c.createLinearGradient(0, 0, 0, h); pg.addColorStop(0, '#2a2d31'); pg.addColorStop(1, '#17191c'); c.fillStyle = pg; c.fill();
  c.shadowColor = 'transparent'; c.lineWidth = 1.5; c.strokeStyle = 'rgba(255,255,255,.12)'; c.stroke();
  for (const [sx, sy] of [[12, 12], [w - 12, 12], [12, h - 12], [w - 12, h - 12]]) { c.beginPath(); c.arc(sx, sy, 3.2, 0, 7); c.fillStyle = '#8b8577'; c.fill(); }
  c.beginPath(); c.rect(0, 0, w, h); c.clip();
  spec.rows.forEach((row, i) => {
    const ry = 18 + i * rh, { cells, held } = rowCells(row, t);
    c.fillStyle = '#efe8d8'; c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.font = F(700, 26); c.fillText(row.label, 26, ry + (row.sub ? 34 : 46));
    if (row.sub) { c.font = F(500, 18); c.fillStyle = '#aaa395'; c.fillText(row.sub, 26, ry + 60); }
    const cw = cells.length * 42, ux = row.unit ? 110 : 0;
    let cx = w - 26 - cw - ux;
    if (held) regS('odo-' + i, held, x + cx * k, y + (ry + 6) * k, x + (cx + cw) * k, y + (ry + 66) * k, vis);
    for (const q of cells) { drum(c, cx, ry + 6, 38, 60, q.pos, q.dim, q.blur || 0); cx += 42; }
    // the unit follows the drums: it changes once they start to spin (strictly after the previous value's last held frame)
    const shown = (row.lands.filter(([tl]) => t > tl - (row.spin ?? 1.4)).pop() || row.lands[0])[1];
    const unit = typeof row.unit === 'function' ? row.unit(shown) : row.unit;
    if (unit) { c.fillStyle = '#efe8d8'; c.font = F(700, row.unitSub ? 22 : 26); c.textAlign = 'left'; c.fillText(unit, cx + 8, ry + (row.unitSub ? 34 : 46)); if (row.unitSub) { c.font = F(500, 16); c.fillStyle = '#aaa395'; c.fillText(row.unitSub, cx + 8, ry + 58); } }
  });
  c.restore();
}
// The station plate: a cream enamel plate in a dark frame on a grey post, standing on the sheet; drawn once and used
// as a billboard in the world, blurred by its depth like the paper. spec: {name, sub, bullets: [{text, color, ink?}],
// bar (colour), at: [x, y] world (its base), h (world height), maxBlur}
function makeSign(spec) {
  const W0 = 1000, H0 = 900, c = document.createElement('canvas'); c.width = W0; c.height = H0; const g = c.getContext('2d');
  const pg = g.createLinearGradient(470, 0, 530, 0); pg.addColorStop(0, '#5d5f62'); pg.addColorStop(.5, '#9a9c9f'); pg.addColorStop(1, '#4a4c4f');
  g.fillStyle = pg; g.fillRect(476, 330, 48, 570);
  g.fillStyle = '#2b2d31'; g.beginPath(); g.roundRect(0, 0, W0, 360, 26); g.fill();
  const fg = g.createLinearGradient(0, 18, 0, 342); fg.addColorStop(0, '#fbf9f3'); fg.addColorStop(1, '#e9e4d8');
  g.fillStyle = fg; g.beginPath(); g.roundRect(18, 18, W0 - 36, 324, 16); g.fill();
  g.fillStyle = spec.bar; g.fillRect(18, 268, W0 - 36, 16);
  const nb = spec.bullets.length, step = Math.min(74, 200 / Math.max(1, nb - 1 || 1)), r = Math.min(30, step * .42);
  spec.bullets.forEach((b, i) => {
    const by = nb === 1 ? 144 : 70 + i * (148 / (nb - 1));
    g.beginPath(); g.arc(90, by, r, 0, 7); g.fillStyle = b.color; g.fill(); g.fillStyle = b.ink ? '#1b1c1e' : '#fff'; g.font = F(800, r * (b.text.length > 1 ? .9 : 1.25)); g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(b.text, 90, by + 2); });
  g.fillStyle = '#1b1c1e'; g.textAlign = 'left'; g.textBaseline = 'alphabetic';
  let fs = 120; g.font = F(800, fs); while (g.measureText(spec.name).width > W0 - 210 && fs > 40) { fs -= 4; g.font = F(800, fs); }
  g.fillText(spec.name, 160, 166);
  if (spec.sub) { g.font = F(700, 60); g.fillStyle = '#2b2925'; g.fillText(spec.sub, 166, 236); }
  return c;
}
function standingSign(c, img, spec, a, b) {
  if (a <= 0) return null;
  const [X, Y] = spec.at, h = spec.h;
  const base = toScreen(b, X, Y, 0), top = toScreen(b, X, Y, h); if (!base || !top) return null;
  const ph = base[1] - top[1]; if (ph < 4) return null;
  const pw = ph * 1000 / 900, cx = (base[0] + top[0]) / 2;
  const blur = Math.min(spec.maxBlur ?? 5, 6 * Math.abs(base[2] - b.D) / base[2]);
  c.save(); c.globalAlpha = a;
  c.filter = `blur(${(blur + 6).toFixed(1)}px)`; c.fillStyle = 'rgba(0,0,0,.25)'; c.beginPath(); c.ellipse(base[0] + pw * .05, base[1], pw * .12, ph * .02 + 3, 0, 0, 7); c.fill();
  c.filter = blur > .05 ? `blur(${blur.toFixed(2)}px)` : 'none';
  c.drawImage(img, cx - pw / 2, top[1], pw, ph); c.restore();
  const face = { x0: cx - pw / 2, y0: top[1], x1: cx + pw / 2, y1: top[1] + ph * 360 / 900, blur };
  if (blur <= 2) regS('plate', spec.name + (spec.sub ? ' ' + spec.sub : ''), face.x0, face.y0, face.x1, face.y1, a);   // too soft to read past 2 px
  return face;
}

// ---------------------------------------------------------------- frame
let glC, ov, oc, plane = null;
// the inked region: one fixed-size, CPU-backed canvas for the whole piece (the original resizes it every frame; checks
// seek hundreds of frames inside one task, and a new GPU allocation per frame there drops the WebGL context)
const INK_PX = 3072;
const mapC = document.createElement('canvas'); mapC.width = mapC.height = INK_PX;
const mc = mapC.getContext('2d', { willReadFrequently: true });
function regionFor(b, view) {
  const maxT = b.D * (view.far || 5);
  const xs = [], ys = [];
  for (let i = 0; i <= 12; i++) for (const [sx, sy] of [[i * RW / 12, 0], [i * RW / 12, RH], [0, i * RH / 12], [RW, i * RH / 12]]) { const q = toPlane(b, sx, sy, maxT); xs.push(q[0]); ys.push(q[1]); }
  let x0 = Math.min(...xs) - 30, x1 = Math.max(...xs) + 30, y0 = Math.min(...ys) - 30, y1 = Math.max(...ys) + 30;
  x0 = Math.max(x0, SHEET[0] - 40); y0 = Math.max(y0, SHEET[1] - 40); x1 = Math.min(x1, SHEET[2] + 40); y1 = Math.min(y1, SHEET[3] + 40);
  if (x1 <= x0) x1 = x0 + 10; if (y1 <= y0) y1 = y0 + 10;
  const near = toPlane(b, CX, RH, maxT), zn = FOCAL / Math.max(1, near[2]);
  const want = 1.35 * Math.max(b.c.z, Math.min(zn, b.c.z * 2.2)) * (glC.width / RW);
  const s = Math.min(want, INK_PX / (x1 - x0), INK_PX / (y1 - y0));
  return { x0, y0, x1, y1, s };
}
let drawnAt = null;
function render(t) {
  drawnAt = t;
  REG = [];
  const SX = ov.width / RW;
  const view = CAM(t);
  const b = basis(view);
  CUR.b = b;
  oc.setTransform(1, 0, 0, 1, 0, 0); oc.clearRect(0, 0, ov.width, ov.height);
  const R = regionFor(b, view);
  const w = INK_PX, h = INK_PX;
  // clear in pixel space: clearing under last frame's transform leaves old ink behind
  mc.setTransform(1, 0, 0, 1, 0, 0); mc.clearRect(0, 0, w, h);
  mc.setTransform(R.s, 0, 0, R.s, -R.x0 * R.s, -R.y0 * R.s);
  CUR.view = view;
  drawMap(mc, t, { ...view, region: R, b });
  plane.draw(b, [R.x0, R.y0, R.x0 + w / R.s, R.y0 + h / R.s], mapC, { sheet: SHEET, focusD: b.D * (view.focus || 1), aperture: view.ap || 0, vig: view.vig ?? .24, dim: view.dim || 0, ref: RW });
  oc.setTransform(SX, 0, 0, SX, 0, 0);
  DATA.overlay(oc, t, { b, toScreen, toPlane, F, INK, view, odometer, standingSign, ...RG });
}
function start(glCanvas, ovCanvas) {
  glC = glCanvas; ov = ovCanvas; oc = ov.getContext('2d');
  for (const k of [glC, ov]) { k.width = innerWidth; k.height = innerHeight; }
  plane = window.TMPlane(glC, paperTexture());
  placeLabels();
  DATA.init({ PATHS, SNODE, PH, LINE, pointAt, project, W, F, meas, basis, toScreen, toPlane, makeSign, FOCAL });
  return render;
}
// the canvas reading contract: the words visible at t, in the overlay's pixels (screen space x ov.width / RW)
function texts(t) {
  if (t !== undefined && (drawnAt === null || Math.abs(t - drawnAt) > 1e-6)) render(t);
  const k = ov ? ov.width / RW : 1;
  return REG.map(r => ({ id: r.id, text: r.text, x: r.x0 * k, y: r.y0 * k, w: (r.x1 - r.x0) * k, h: (r.y1 - r.y0) * k }));
}
return { start, render: t => render(t), texts, PATHS, SNODE, PH, LINE, basis, toScreen, toPlane, pointAt, phaseHead, FOCAL, DUR };
}

const FONTS = ['400 20px Inter', '500 20px Inter', '600 20px Inter', '700 20px Inter', '800 20px Inter'];
TMFilm.fontsReady = () => Promise.all(FONTS.map(f => document.fonts.load(f, 'A1'))).then(() => document.fonts.ready);
TMFilm.net = net;
window.TMFilm = TMFilm;
})();
