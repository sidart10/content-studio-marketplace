/*
 * transit-map engine: a flat metro schematic on plain paper, drawn on by pen tips, for the transit-map-v0-9x16 trial
 * kit. Lines keep to eight directions with rounded corners; stops grow in as a tip passes; an interchange forms where a
 * second line arrives; names are placed once against the finished map; trains run on finished track. One 2D canvas,
 * hosted by the make-motion-graphics `canvas` form through window.render(seconds); see README.md in this folder.
 *
 * Ported 2026-11-28 for Sid's trial of the style on practice styleframes (graphics-layer-proposal.md, "The cautious
 * path", step 3). Adapted from lemomo-ai/lemo-opuscar at commit 8ca0dd8:
 *   styles/transit-map/demo/film.js 50-91 (rounded fillets, project, pointAt, dirAt, subPath), 118-157 (network
 *   build: paths, station points, nodes and their boxes), 159-185 (growth phases, phaseHead, arrival by bisection,
 *   light-up times), 211-241 (placeLabels: eight candidates scored against the finished network), 269-275 (stopDot,
 *   capsule), 306-312 (train);
 *   styles/transit-map/demo/net.js 187-210 (pt, sid, expand: the octilinear bend);
 *   core/lib.js 17-36 (monotone, Fritsch-Carlson).
 * Changed for Sid's rules: 1080x1920 portrait with screen zones and the map's ink clipped above the caption band; a
 * flat top view drawn straight onto one 2D canvas (the WebGL plane, perspective, tilt, depth of field, procedural
 * paper, raking light, vignette and dark table in gl.js are not ported); flat off-white paper with no grain; the pen
 * tip is a white disc with a ring and no halo or glow; stops and interchanges grow on a critically damped step (the
 * original's back-eased pop, spreading rings and falling capsule with shock rings are gone); single-language labels
 * in Inter (the Chinese face and second-language lines are gone); names have no paper halo (Sid's rule) and placement
 * keeps lines out from under them; names cut in rather than fade; no counter plate,
 * no water, no bus or ferry forms, no sound events; one seeded random stream reset every draw; at most three camera
 * moves, each with a why; every text box measured against the Shorts safe area.
 * Original code for the kit (not from Lemo-Opuscar): the page contract, text and the headline with one underlined
 * key word (carried over from this repo's stick-explainer engine), the camera, the legend and the line diagram.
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

// ---------------- frame, palette, safe area, zones ----------------
const W = 1080, H = 1920;
const C = { paper: '#F4F4F1', ink: '#16181D', mute: '#4F535A', tint: '#D9DBDE', white: '#FFFFFF', accent: '#5B8CFF',
  green: '#2A8C6A', amber: '#B8741A', plum: '#97508E', fourth: '#4F535A' };
const SAFE = { x0: 96, y0: 220, x1: 984, y1: 1380, captionBand: [1380, 1580] };
const ZONES = { headline: [220, 540], map: [540, 1130], lower: [1130, 1380], captions: [1380, 1580], ui: [1580, 1920] };
const FONT = 'Inter';
const SIZE = { line: 18, fillet: 36, stopR: 13, stopRing: 6, termR: 18, termRing: 7, tickR: 9, tickRing: 5, pad: 16,
  capLw: 7, hubLw: 9, tipR: 15, tipRing: 6 };

let cv = null, g = null;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lerp = (a, b, t) => a + (b - a) * t;
const seg = (t, a, b) => clamp((t - a) / (b - a)), ss = t => { t = clamp(t); return t * t * (3 - 2 * t); };
const eo = x => { x = clamp(x); return 1 - Math.pow(1 - x, 3); };
const eio = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
// a critically damped step 0 -> 1: arrives and stops, never past 1
const grow = (tau, w = 14) => tau <= 0 ? 0 : 1 - (1 + w * tau) * Math.exp(-w * tau);
function mulberry(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
// monotone cubic interpolation (Fritsch-Carlson): keys [[t, v], ...] never overshoot between keys
function monotone(keys) {
  const n = keys.length, xs = keys.map(k => k[0]), ys = keys.map(k => k[1]);
  if (n === 1) return () => ys[0];
  const d = [], m = new Array(n).fill(0);
  for (let i = 0; i < n - 1; i++) d.push((ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]));
  m[0] = d[0]; m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) m[i] = d[i - 1] * d[i] <= 0 ? 0 : (d[i - 1] + d[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (d[i] === 0) { m[i] = m[i + 1] = 0; continue; }
    const a = m[i] / d[i], b = m[i + 1] / d[i], s = a * a + b * b;
    if (s > 9) { const k = 3 / Math.sqrt(s); m[i] = k * a * d[i]; m[i + 1] = k * b * d[i]; }
  }
  return t => {
    if (t <= xs[0]) return ys[0]; if (t >= xs[n - 1]) return ys[n - 1];
    let i = 0; while (t > xs[i + 1]) i++;
    const h = xs[i + 1] - xs[i], u = (t - xs[i]) / h, u2 = u * u, u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * ys[i] + (u3 - 2 * u2 + u) * h * m[i] + (-2 * u3 + 3 * u2) * ys[i + 1] + (u3 - u2) * h * m[i + 1];
  };
}

let SEED = 7, rnd = mulberry(SEED);
const random = () => rnd();

// ---------------- type, with a safe-area record ----------------
let boxes = [], violations = [];
function record(box, a, what) {
  boxes.push(box);
  if (a > .05 && (box.x0 < SAFE.x0 || box.x1 > SAFE.x1 || box.y0 < SAFE.y0 || box.y1 > SAFE.y1)) {
    violations.push(box); console.error(`transit-map: ${what} outside the safe area`, JSON.stringify(box));
  }
}
function screenBox(x0, y0, x1, y1) {
  const T = g.getTransform(), map = (px, py) => [T.a * px + T.c * py + T.e, T.b * px + T.d * py + T.f];
  const p0 = map(x0, y0), p1 = map(x1, y1);
  return { x0: Math.min(p0[0], p1[0]), y0: Math.min(p0[1], p1[1]), x1: Math.max(p0[0], p1[0]), y1: Math.max(p0[1], p1[1]) };
}
function textWidth(s, { size = 40, w = 600, track = 0 } = {}) {
  g.save(); g.font = `${w} ${size}px ${FONT}`; g.letterSpacing = track + 'px'; const m = g.measureText(s).width; g.restore(); return m;
}
// text(s, x, y, {size, w, col, align, track, a, halo}): one line, measured after the current transform
function text(s, x, y, { size = 40, w = 600, col = null, align = 'left', track = 0, a = 1, halo = 0 } = {}) {
  if (a <= 0 || !s) return null;
  g.save(); g.globalAlpha = clamp(a); g.font = `${w} ${size}px ${FONT}`; g.letterSpacing = track + 'px';
  g.textAlign = align; g.textBaseline = 'alphabetic';
  if (halo > 0) { g.lineJoin = 'round'; g.strokeStyle = C.paper; g.lineWidth = halo; g.strokeText(s, x, y); }
  g.fillStyle = col || C.ink; g.fillText(s, x, y);
  const m = g.measureText(s), x0 = align === 'left' ? x : align === 'right' ? x - m.width : x - m.width / 2;
  const box = { text: s, ...screenBox(x0, y - size * .78, x0 + m.width, y + size * .24) };
  record(box, a, 'text');
  g.restore();
  return box;
}

// ---------------- curves (for the headline underline) ----------------
const qpt = (A, Q, E, t) => { const s = 1 - t; return [s * s * A[0] + 2 * s * t * Q[0] + t * t * E[0], s * s * A[1] + 2 * s * t * Q[1] + t * t * E[1]]; };
function quadPts(A, Q, E, n = 16) { const o = []; for (let i = 0; i <= n; i++) o.push(qpt(A, Q, E, i / n)); return o; }
function polyLen(P) { let L = 0; for (let i = 1; i < P.length; i++) L += Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]); return L; }
function strokePoly(P, upto) {
  g.beginPath(); let L = 0; g.moveTo(P[0][0], P[0][1]);
  for (let i = 1; i < P.length; i++) {
    const s = Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]), u = clamp((upto - L) / (s || 1));
    g.lineTo(lerp(P[i - 1][0], P[i][0], u), lerp(P[i - 1][1], P[i][1], u)); L += s; if (L >= upto) break;
  }
  g.stroke();
}

// ---------------- headline ----------------
// All ink (never blue type); one *key* word carries an ink underline drawn on with o.ul (0 to 1). Screen space.
function headline(lines, o = {}) {
  const size = o.size || 96, x = o.x ?? SAFE.x0 + 4, lh = size * (o.leading || 1.08), w = 800, track = o.track ?? -1;
  let y = o.y ?? (ZONES.headline[0] + size * .9);
  const a = o.a ?? 1, ul = clamp(o.ul ?? 1);
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0);
  for (const line of lines) {
    const parts = line.split('*'); let cx = x;
    parts.forEach((s, i) => {
      if (!s) return;
      const sw = textWidth(s, { size, w, track });
      g.save(); g.globalAlpha = clamp(a); g.font = `${w} ${size}px ${FONT}`; g.letterSpacing = track + 'px';
      g.fillStyle = C.ink; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillText(s, cx, y); g.restore();
      if (i % 2 && ul > 0) {
        const x0 = cx + size * .02, x1 = cx + sw - size * .06, uy = y + size * .17, sag = size * .035;
        const P = quadPts([x0, uy], [(x0 + x1) / 2, uy + sag * 2], [x1, uy - sag * .3], 24);
        g.save(); g.globalAlpha = clamp(a); g.strokeStyle = C.ink; g.lineCap = 'round'; g.lineWidth = Math.max(5, size * .075);
        strokePoly(P, ul * polyLen(P)); g.restore();
      }
      cx += sw;
    });
    record({ text: parts.join(''), x0: x, y0: y - size * .78, x1: cx, y1: y + size * .24 }, a, 'headline');
    y += lh;
  }
  g.restore();
  return y - lh + size * .24;
}

// ---------------- geometry (film.js 50-91, net.js 187-210) ----------------
function rounded(pts, r) {   // dense polyline with circular fillets at corners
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
function subPath(path, a, b) {
  if (b < a) [a, b] = [b, a]; if (b - a < .01) return false;
  const { p, L } = path; const s = pointAt(path, a); g.moveTo(s[0], s[1]);
  for (let i = 1; i < p.length; i++) { if (L[i] <= a) continue; if (L[i] >= b) break; g.lineTo(p[i][0], p[i][1]); }
  const e = pointAt(path, b); g.lineTo(e[0], e[1]); return true;
}

// ---------------- the network ----------------
// def: {G (px per grid step), origin [x, y] (world px of grid 0,0), stations: {id: {at: [gx, gy], name, sub, tier,
//   label (preferred side), nudge [dx, dy] (px after placement), nameAtInterchange (the name waits for the second
//   line, when it is about that arrival), terminus, hidden; a station with only sub shows one grey
//   line}}, nameScale, lines: [{id, color, name, route}], phases: [{line, a, b, t0, t1, keys?, lin?}]}.
// Route items: 'ID' (the station's point), ['ID', dx, dy] (that station offset in grid steps, for lines that share a
// stretch), [gx, gy] (a bend), '/' (the next bend goes diagonal first). tier: 1 hub, 2 station, 3 year tick.
// World units are screen px at zoom 1.
function network(def) {
  const G = def.G || 60, O = def.origin || [0, 0], ST = def.stations;
  const wp = q => [O[0] + q[0] * G, O[1] + q[1] * G];
  const sid = it => typeof it === 'string' ? it : (typeof it[0] === 'string' ? it[0] : null);
  function pt(it) {
    if (typeof it === 'string') { const s = ST[it]; if (!s) throw new Error('transit-map: no station ' + it); return s.at; }
    if (typeof it[0] === 'string') { const s = ST[it[0]]; if (!s) throw new Error('transit-map: no station ' + it[0]); return [s.at[0] + it[1], s.at[1] + it[2]]; }
    return [it[0], it[1]];
  }
  function expand(route) {   // insert one bend between points not on the eight directions
    const out = []; let diagFirst = false;
    for (const it of route) {
      if (it === '/') { diagFirst = true; continue; }
      const p = pt(it);
      if (out.length) {
        const a = out[out.length - 1], dx = p[0] - a[0], dy = p[1] - a[1], ax = Math.abs(dx), ay = Math.abs(dy);
        if (ax > 1e-6 && ay > 1e-6 && Math.abs(ax - ay) > 1e-6) {
          const d = Math.min(ax, ay), sx = Math.sign(dx), sy = Math.sign(dy);
          out.push(diagFirst ? [a[0] + sx * d, a[1] + sy * d] : [p[0] - sx * d, p[1] - sy * d]);
        }
      }
      out.push(p); diagFirst = false;
    }
    for (let i = 1; i < out.length; i++) {      // every segment on one of the eight directions, or it is an error
      const dx = Math.abs(out[i][0] - out[i - 1][0]), dy = Math.abs(out[i][1] - out[i - 1][1]);
      if (dx > 1e-6 && dy > 1e-6 && Math.abs(dx - dy) > 1e-6) throw new Error('transit-map: off-grid segment');
    }
    return out;
  }
  const LINE = {}, PATHS = {};
  for (const L of def.lines) {
    LINE[L.id] = L;
    const path = rounded(expand(L.route).map(wp), SIZE.fillet);
    path.line = L.id; path.color = L.color; path.st = [];
    L.route.forEach(it => { if (it === '/') return; const id = sid(it); if (!id) return; const q = wp(pt(it)); path.st.push({ id, x: q[0], y: q[1], s: project(path, q[0], q[1]) }); });
    PATHS[L.id] = path;
  }
  const NODE = {};
  for (const path of Object.values(PATHS)) for (const q of path.st) {
    const n = NODE[q.id] || (NODE[q.id] = { id: q.id, pts: [], lines: new Set() });
    if (!n.pts.some(p => p.line === path.line)) n.pts.push({ line: path.line, x: q.x, y: q.y, s: q.s });
    n.lines.add(path.line);
  }
  for (const n of Object.values(NODE)) {
    const s = ST[n.id]; Object.assign(n, { name: s.name, sub: s.sub, nudge: s.nudge || [0, 0], nameAtInterchange: !!s.nameAtInterchange, tier: s.tier || 2, pref: s.label, terminus: !!s.terminus, hidden: !!s.hidden, hub: s.tier === 1 });
    const xs = n.pts.map(p => p.x), ys = n.pts.map(p => p.y);
    n.box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
    n.cx = (n.box[0] + n.box[2]) / 2; n.cy = (n.box[1] + n.box[3]) / 2;
  }
  // growth phases: part of a line from station a toward station b between t0 and t1
  const PH = (def.phases || []).map(ph => {
    const path = PATHS[ph.line]; if (!path) throw new Error('transit-map: no line ' + ph.line);
    const fa = path.st.find(q => q.id === ph.a), fb = path.st.filter(q => q.id === ph.b).pop();
    if (!fa || !fb) throw new Error('transit-map: phase station missing ' + ph.line + ' ' + ph.a + ' ' + ph.b);
    const o = { ...ph, path, s0: fa.s, s1: fb.s };
    if (ph.keys) { const ks = ph.keys.map(([t, id]) => [t, Math.abs(path.st.find(q => q.id === id).s - o.s0) / Math.abs(o.s1 - o.s0)]); o.f = monotone(ks); o.t0 = ks[0][0]; o.t1 = ks[ks.length - 1][0]; }
    else o.f = t => { const u = seg(t, o.t0, o.t1); return ph.lin ? u : (u < .5 ? 2 * u * u : 1 - 2 * (1 - u) * (1 - u)) * .35 + u * .65; };
    return o;
  });
  const head = (o, t) => t <= o.t0 ? o.s0 : t >= o.t1 ? o.s1 : lerp(o.s0, o.s1, clamp(o.f(t)));
  function arrival(o, s) {
    const lo0 = Math.min(o.s0, o.s1) - 1, hi0 = Math.max(o.s0, o.s1) + 1; if (s < lo0 || s > hi0) return Infinity;
    let a = o.t0, b = o.t1; const want = Math.abs(s - o.s0);
    for (let k = 0; k < 40; k++) { const m = (a + b) / 2; if (Math.abs(head(o, m) - o.s0) >= want - .5) b = m; else a = m; }
    return b;
  }
  for (const n of Object.values(NODE)) {
    for (const p of n.pts) { p.tl = Infinity; for (const o of PH) if (o.path.line === p.line) p.tl = Math.min(p.tl, arrival(o, p.s)); }
    const ts = n.pts.map(p => p.tl).sort((a, b) => a - b);
    n.t1 = ts[0]; n.t2 = ts.length > 1 ? ts[1] : Infinity;
  }

  // ---- names: placed once against the finished network (film.js 211-241), before they are first drawn ----
  const LBL = {}; let placed = false;
  const ns = def.nameScale || 1, nameSize = n => Math.round((n.hub ? 50 : n.tier === 3 ? 34 : 42) * ns), subSize = Math.round(30 * Math.max(ns, .94));
  function placeLabels(bounds) {
    const pts = []; for (const p of Object.values(PATHS)) for (let s = 0; s < p.total; s += 10) pts.push(pointAt(p, s));
    const placedBoxes = [];
    const nodes = Object.values(NODE).filter(n => (n.name || n.sub) && !n.hidden).sort((a, b) => a.tier - b.tier || b.lines.size - a.lines.size);
    for (const n of nodes) {
      const zs = n.name ? nameSize(n) : 0, w = Math.max(n.name ? textWidth(n.name, { size: zs, w: 700, track: 1 }) : 0, n.sub ? textWidth(n.sub, { size: subSize, w: 600 }) : 0);
      const h = n.name ? zs * .78 + (n.sub ? subSize + 8 : 0) + zs * .24 : subSize;
      const multi = n.pts.length > 1 || n.hub;
      const hw = (n.box[2] - n.box[0]) / 2 + (multi ? SIZE.pad : SIZE.stopR) + 12, hh = (n.box[3] - n.box[1]) / 2 + (multi ? SIZE.pad : SIZE.stopR) + 10;
      const cands = [['e', hw, -h / 2, 0], ['w', -hw - w, -h / 2, 1], ['ne', hw - 8, -hh - h, 2], ['se', hw - 8, hh, 2],
        ['nw', -hw + 8 - w, -hh - h, 3], ['sw', -hw + 8 - w, hh, 3], ['n', -w / 2, -hh - h, 2.5], ['s', -w / 2, hh, 2.5]];
      let best = null;
      for (const [nm, ox, oy, pen] of cands) {
        const x0 = n.cx + ox, y0 = n.cy + oy, x1 = x0 + w, y1 = y0 + h;
        let sc = pen * 4 + (n.pref ? (n.pref === nm ? -1000 : 0) : 0);
        // no halo (Sid, N007): a name must sit on clear paper, so every line point under it costs a lot
        for (const q of pts) if (q[0] > x0 - 14 && q[0] < x1 + 14 && q[1] > y0 - 14 && q[1] < y1 + 14) sc += 12;
        for (const b of placedBoxes) if (x0 < b[2] && x1 > b[0] && y0 < b[3] && y1 > b[1]) sc += 60;
        if (bounds && (x0 < bounds[0] || x1 > bounds[2] || y0 < bounds[1] || y1 > bounds[3])) sc += 500;
        if (!best || sc < best.sc) best = { sc, nm, x0, y0, w, h };
      }
      placedBoxes.push([best.x0 - 6, best.y0 - 6, best.x0 + best.w + 6, best.y0 + best.h + 6]);
      const right = ['w', 'nw', 'sw'].includes(best.nm), centre = ['n', 's'].includes(best.nm);
      LBL[n.id] = { nm: best.nm, x0: best.x0 + n.nudge[0], y0: best.y0 + n.nudge[1], w: best.w, zs, align: right ? 'right' : centre ? 'center' : 'left' };
    }
    placed = true;
  }

  // ---- marks (film.js 269-275, 306-312) ----
  function stopDot(x, y, color, r, ring) { g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fillStyle = C.white; g.fill(); g.lineWidth = ring; g.strokeStyle = color; g.stroke(); }
  function capsule(n, sc, lw) {
    const pad = SIZE.pad, [x0, y0, x1, y1] = n.box, w = Math.max((x1 - x0) / 2 + pad, pad + 2), h = Math.max((y1 - y0) / 2 + pad, pad + 2);
    g.save(); g.translate(n.cx, n.cy); g.scale(sc, sc);
    g.beginPath(); g.roundRect(-w, -h, 2 * w, 2 * h, Math.min(w, h)); g.fillStyle = C.white; g.fill(); g.lineWidth = lw; g.strokeStyle = C.ink; g.stroke();
    g.restore();
  }
  function train(path, s, color, sc) {
    const q = pointAt(path, s), ang = dirAt(path, s);
    g.save(); g.translate(q[0], q[1]); g.rotate(ang); g.scale(sc, sc);
    g.beginPath(); g.roundRect(-26, -9.5, 52, 19, 9.5); g.fillStyle = C.white; g.fill(); g.lineWidth = 3; g.strokeStyle = C.ink; g.stroke();
    g.fillStyle = color; for (const wx of [-13, 0, 13]) g.fillRect(wx - 4, -3.5, 8, 7);
    g.restore();
  }
  function tip(x, y, color, a) {   // a white disc with a ring: no halo, no glow
    g.save(); g.globalAlpha = a; g.beginPath(); g.arc(x, y, SIZE.tipR, 0, Math.PI * 2); g.fillStyle = C.white; g.fill();
    g.lineWidth = SIZE.tipRing; g.strokeStyle = color; g.stroke(); g.restore();
  }
  function label(n, z, view) {
    const L = LBL[n.id]; if (!L) return;
    // names keep a readable size on screen: they shrink a little less than the map when the camera pulls back
    // sizes snap to whole pixels: a font size that drifts by fractions every frame rasterises differently depending on
    // the glyphs drawn before it, so a seek would not repeat the forward frame exactly
    const k0 = clamp(Math.pow(1 / z, .55), .8, 1.25), zs = Math.round(L.zs * k0), ss2 = Math.round(subSize * k0), k = zs / L.zs;
    const ax = L.align === 'left' ? L.x0 : L.align === 'right' ? L.x0 + L.w : L.x0 + L.w / 2;
    // anchor on the side nearest the station (the bottom for names above it), so a bigger name grows away from it
    const hAt = (a, b) => n.name ? a * .78 + (n.sub ? b + 8 : 0) + a * .24 : b;
    const top = L.nm.startsWith('n') ? L.y0 + hAt(L.zs, subSize) - hAt(zs, ss2) : L.y0;
    const y = top + zs * .78;
    // a name is read whole or not at all: skip it while any part of it is outside the visible window
    const wk = L.w * k, bx = L.align === 'left' ? ax : L.align === 'right' ? ax - wk : ax - wk / 2;
    const sb = screenBox(bx - 4, top - 4, bx + wk + 4, top + hAt(zs, ss2) + 4), v = view || SAFE;
    if (sb.x0 < v.x0 || sb.x1 > v.x1 || sb.y0 < v.y0 || sb.y1 > v.y1) return;
    // nor while its station is outside the window: a name never points at nothing
    const st = screenBox(n.cx, n.cy, n.cx, n.cy);
    if (st.x0 < v.x0 || st.x0 > v.x1 || st.y0 < v.y0 || st.y0 > v.y1) return;
    // plain ink on paper: no halo, stroke or shadow (Sid, N007); placement keeps lines out from under the words
    if (n.name) text(n.name, ax, y, { size: zs, w: 700, col: C.ink, align: L.align, track: 1 });
    if (n.sub) text(n.sub, ax, n.name ? y + ss2 + 8 : top + ss2 * .78, { size: ss2, w: 600, col: C.mute, align: L.align });
  }

  // ---- one frame of the map: o = {z (camera zoom), dim(line id, t) -> 0..1, stationDim(node, t), trains, only (ids of
  // names to show), bounds (world rect for placing names), view (screen rect {x0, y0, x1, y1} a name must fit inside)} ----
  function draw(t, o = {}) {
    if (!placed) placeLabels(o.bounds);
    const z = o.z || 1;
    g.lineCap = 'round'; g.lineJoin = 'round';
    const order = def.lines.map(L => L.id).sort((a, b) => (LINE[a].top ? 1 : 0) - (LINE[b].top ? 1 : 0));
    const active = [];
    for (const id of order) for (const ph of PH) {
      if (ph.line !== id || t <= ph.t0) continue;
      const h = head(ph, t), a = Math.min(ph.s0, h), b = Math.max(ph.s0, h);
      if (b - a < .5) continue;
      g.save(); g.globalAlpha = o.dim ? o.dim(id, t) : 1; g.strokeStyle = ph.path.color; g.lineWidth = SIZE.line;
      g.beginPath(); subPath(ph.path, a, b); g.stroke(); g.restore();
      if (t < ph.t1 + .15) active.push({ ph, h, fade: 1 - seg(t, ph.t1, ph.t1 + .15) });
    }
    // trains on finished track: evenly spaced, one even speed, each grows in once its stretch is finished
    if (o.trains !== false) for (const ph of PH) {
      if (t < ph.t1 + .2) continue;
      const len = Math.abs(ph.s1 - ph.s0), sp = ph.trainSpeed || 120, gap = ph.trainGap || 260, sc = grow(t - ph.t1 - .2);
      const lo = Math.min(ph.s0, ph.s1) + 30, hi = Math.max(ph.s0, ph.s1) - 30; if (hi - lo < 60) continue;
      const n = Math.max(1, Math.floor((hi - lo) / gap));
      for (let k = 0; k < n; k++) {
        const u = ((t - ph.t1) * sp + k * (hi - lo) / n + (ph.trainPhase || 0)) % (hi - lo);
        // a train shrinks away into each end of its stretch, so the wrap from end to start is continuous in time
        const edge = Math.min(1, u / 40, (hi - lo - u) / 40);
        if (edge <= 0) continue;
        g.save(); g.globalAlpha = o.dim ? o.dim(ph.line, t) : 1; train(ph.path, lo + u, ph.path.color, sc * edge); g.restore();
      }
    }
    // stations
    for (const n of Object.values(NODE)) {
      if (t < n.t1 || n.hidden) continue;
      const dim = o.stationDim ? o.stationDim(n, t) : 1;
      g.save(); g.globalAlpha = dim;
      const inter = n.pts.length > 1 && t >= n.t2;
      if (n.hub) capsule(n, lerp(.85, 1, grow(t - n.t1)), SIZE.hubLw);
      else if (inter) capsule(n, lerp(.85, 1, grow(t - n.t2)), SIZE.capLw);
      else {
        const p = n.pts.reduce((a, b) => a.tl <= b.tl ? a : b), col = LINE[p.line].color, sc = lerp(.6, 1, grow(t - n.t1));
        if (n.tier === 3) stopDot(p.x, p.y, col, SIZE.tickR * sc, SIZE.tickRing);
        else if (n.terminus) { stopDot(p.x, p.y, C.ink, SIZE.termR * sc, SIZE.termRing); }
        else stopDot(p.x, p.y, col, SIZE.stopR * sc, SIZE.stopRing);
      }
      g.restore();
    }
    for (const { ph, h, fade } of active) { const q = pointAt(ph.path, h); tip(q[0], q[1], ph.path.color, fade); }
    // names cut in once their station has landed (full strength or not at all)
    for (const n of Object.values(NODE)) {
      if (!(n.name || n.sub) || n.hidden || t < (n.nameAtInterchange ? n.t2 : n.t1) + .08) continue;
      if (o.only && !o.only.includes(n.id)) continue;
      if (o.stationDim && o.stationDim(n, t) < .999) continue;   // under the veil a name is hidden, never half-read
      label(n, z, o.view);
    }
  }
  return { PATHS, NODE, LINE, PH, head, draw, pointAt: (id, s) => pointAt(PATHS[id], s), placeLabels, LBL,
    tipAt: (i, t) => pointAt(PH[i].path, head(PH[i], t)), station: id => NODE[id] };
}

// ---------------- camera ----------------
// Flat, from straight above: centre (x, y) in world px and zoom (log space). At most three moves, each with a why.
const lerpZ = (a, b, u) => Math.exp(lerp(Math.log(a), Math.log(b), u));
function camera(moves, base) {
  if (moves.length > 3) throw new Error(`transit-map: ${moves.length} camera moves; the kit allows at most three`);
  for (const m of moves) if (!m.why) throw new Error('transit-map: every camera move needs a why');
  const b = base || { x: W / 2, y: H / 2, z: 1 };
  return {
    moves, at(T) {
      let s = { ...b };
      for (const m of moves) {
        if (T < m.t0) break;
        const u = (m.ease === 'lin' ? seg : (x, a, c) => eio(seg(x, a, c)))(T, m.t0, m.t1);
        const to = { ...s, ...(typeof m.to === 'function' ? m.to(T) : m.to) };
        s = { x: lerp(s.x, to.x, u), y: lerp(s.y, to.y, u), z: lerpZ(s.z, to.z, u) };
      }
      return s;
    },
    apply(T) { const s = this.at(T); g.setTransform(s.z, 0, 0, s.z, W / 2 - s.x * s.z, H / 2 - s.y * s.z); return s; },
  };
}
// the map's ink stays between the headline and the caption band
function clipMap(top = ZONES.map[0], bottom = SAFE.y1) { g.setTransform(1, 0, 0, 1, 0, 0); g.beginPath(); g.rect(0, top, W, bottom - top); g.clip(); }

// ---------------- lower third ----------------
// legend(rows, y, o): one row per line: a disc in its colour, the name in ink caps, the route in grey. Rows cut in at
// row.at. Screen space.
function legend(rows, y, t, o = {}) {
  const gap = o.gap || 62, x = o.x ?? SAFE.x0 + 18, size = o.size || 32;
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0);
  rows.forEach((r, i) => {
    if (t < (r.at ?? -1)) return;
    const yy = y + i * gap;
    g.beginPath(); g.arc(x, yy - size * .34, 15, 0, Math.PI * 2); g.fillStyle = r.color; g.fill();
    const b = text(r.name, x + 32, yy, { size, w: 700, track: 1, col: C.ink });
    if (r.route) text(r.route, (o.routeX ?? b.x1 + 18), yy, { size: o.routeSize || 28, w: 600, col: C.mute });
  });
  g.restore();
}
// lineDiagram(stops, y, prog, o): the protagonist's route as a straight strip, like the diagram over a train door.
// stops: [{x, name, sub}], prog 0..n-1 along it. A tint line, the blue run, stops ringed blue once reached.
function lineDiagram(stops, y, prog, o = {}) {
  const n = stops.length, col = o.color || C.accent, xs = stops.map(s => s.x);
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.lineCap = 'round';
  g.strokeStyle = C.tint; g.lineWidth = SIZE.line; g.beginPath(); g.moveTo(xs[0], y); g.lineTo(xs[n - 1], y); g.stroke();
  const p = clamp(prog, 0, n - 1), i0 = Math.floor(p), f = p - i0, xe = i0 >= n - 1 ? xs[n - 1] : lerp(xs[i0], xs[i0 + 1], f);
  if (prog > 0) { g.strokeStyle = col; g.beginPath(); g.moveTo(xs[0], y); g.lineTo(xe, y); g.stroke(); }
  stops.forEach((s, i) => {
    const on = prog >= i - 1e-6;
    stopDot(s.x, y, on ? col : C.tint, SIZE.stopR + 2, SIZE.stopRing + 1);
    const al = s.align || 'center';
    text(s.name, s.x, y - 36, { size: o.size || 32, w: 700, track: 1, col: on ? C.ink : C.mute, align: al });
    if (s.sub) text(s.sub, s.x, y + 66, { size: 30, w: 600, col: C.mute, align: al });
  });
  if (prog > 0 && prog < n - 1) { g.beginPath(); g.arc(xe, y, SIZE.tipR, 0, Math.PI * 2); g.fillStyle = C.white; g.fill(); g.lineWidth = SIZE.tipRing; g.strokeStyle = col; g.stroke(); }
  g.restore();
  function stopDot(x, yy, c, r, ring) { g.beginPath(); g.arc(x, yy, r, 0, Math.PI * 2); g.fillStyle = C.white; g.fill(); g.lineWidth = ring; g.strokeStyle = c; g.stroke(); }
}

// ---------------- page contract ----------------
function paper() { g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = C.paper; g.fillRect(0, 0, W, H); }
function init(canvas, o = {}) { cv = canvas; cv.width = W; cv.height = H; g = cv.getContext('2d'); SEED = o.seed ?? 7; return g; }
function frame(t, draw) {
  rnd = mulberry(SEED); boxes = []; violations = [];
  g.save(); paper(); draw(t); g.restore();
  TM.textBoxes = boxes; TM.violations = violations; g.setTransform(1, 0, 0, 1, 0, 0);
}
function fontsReady() {
  const want = [`800 40px ${FONT}`, `700 40px ${FONT}`, `600 40px ${FONT}`];
  return Promise.all(want.map(f => document.fonts.load(f))).then(() => document.fonts.ready);
}

const TM = window.TM = {
  W, H, C, SAFE, ZONES, SIZE, FONT,
  clamp, lerp, seg, ss, eo, eio, grow, mulberry, monotone, random,
  text, textWidth, headline, network, camera, clipMap, legend, lineDiagram, init, frame, fontsReady,
  get g() { return g; },
  textBoxes: [], violations: [],
};
})();
