/*
 * stick-explainer rig: paper, the stick-figure skeleton, the even-hose figure drawer, critically damped springs and
 * type, for the stick-explainer-v0-9x16 trial kit. Hosted by the make-motion-graphics `canvas` form through
 * window.render(seconds); see README.md in this folder.
 *
 * Ported 2026-11-27 for Sid's trial of the style on a practice brief (graphics-layer-proposal.md, "The cautious path",
 * step 2). Adapted from lemomo-ai/lemo-opuscar at commit 8ca0dd8, styles/stick-explainer/demo/index.html:
 *   24-29 (clamp, lerp, seg, ss, bell, mulberry, hex, mix), 46-75 (GEO, rest, ik, joints), 87-97 (the even-hose
 *   figure A, ctrl, qpt, qder), 120-150 (headDisc, figure: hose drawing only), 159-185 (springs, simulate),
 *   223-230 (text), 406-417 (popS, elbow), 474-484 (quadPts, polyLen, strokePoly).
 * Changed for Sid's rules: 1080x1920 portrait; every spring critically damped (zeta = 1, no overshoot) and popS
 * replaced by a critically damped step; no paper grain (flat paper); no glow; Inter / Newsreader only, English only
 * (the Chinese face and subtitle code are gone); one seeded random stream, reset at the start of every draw; every
 * text box measured against the Shorts safe area. The tapered (B) and one-line (C) figure drawings, the sound events
 * and the subtitles were not ported.
 * Added 2026-11-27 (round 2, original code for the kit): the headline with one key word (`headline`), a filled
 * accent head for the protagonist (`headCol`), and the vertical composition zones (`ZONES`). Round 3 (2026-11-27, the
 * test clip): the key word is ink like the rest (Sid: never blue type) and is marked by an ink underline instead.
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

// ---------------- frame, palettes, safe area ----------------
const W = 1080, H = 1920;
// Light: neutral paper (not beige), near-black ink, Sid's blue as the one accent. Dark: the black-led variant.
// mute went from #5C6068 to #4F535A in round 3: 28 px grey labels measured 4.42:1 on the rendered frames (phone check).
const PALETTES = {
  light: { paper: '#F4F4F1', ink: '#16181D', mute: '#4F535A', tint: '#D9DBDE', fill: '#E9EAEC', accent: '#5B8CFF' },
  dark:  { paper: '#121419', ink: '#F2F3F5', mute: '#A9AEB8', tint: '#3A3F48', fill: '#1E2229', accent: '#5B8CFF' },
};
// Shorts safe area (<brand> DESIGN.md: x 96-984, y 220-1580) with the caption band (y 1380-1580) kept for captions.
const SAFE = { x0: 96, y0: 220, x1: 984, y1: 1380, captionBand: [1380, 1580] };
const FONT = { sans: 'Inter', serif: 'Newsreader' };
// Vertical composition zones (screen px, y). Headline on top, the action in the middle, the ticked baseline or a
// supporting row in the lower third, then the caption band and the platform UI. Every frame fills the first three.
const ZONES = { headline: [220, 560], action: [560, 1130], lower: [1130, 1380], captions: [1380, 1580], ui: [1580, 1920] };

let cv = null, g = null, C = PALETTES.light;
const LW = 7;

const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lerp = (a, b, t) => a + (b - a) * t;
const seg = (t, a, b) => clamp((t - a) / (b - a)), ss = t => { t = clamp(t); return t * t * (3 - 2 * t); };
const bell = (t, a, b) => { const u = seg(t, a, b); return Math.sin(Math.PI * u) ** 2; };
// eases with no overshoot: cubic out for entrances, cubic in-out for moves
const eo = x => { x = clamp(x); return 1 - Math.pow(1 - x, 3); };
const eio = x => { x = clamp(x); return x < .5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; };
function mulberry(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
function hex(h) { return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)); }
function mix(a, b, t) { const A = hex(a), B = hex(b); return 'rgb(' + A.map((v, i) => Math.round(lerp(v, B[i], clamp(t)))).join(',') + ')'; }

// one seeded random stream; begin() resets it at the start of every draw so any frame repeats exactly
let SEED = 7, rnd = mulberry(SEED);
const random = () => rnd();

// ---------------- paper: one flat colour, no grain, no vignette ----------------
function paper() { g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = C.paper; g.fillRect(0, 0, W, H); }

// ---------------- skeleton ----------------
// Units: figure height = 1. Angle a has direction (sin a, cos a) with screen y down: 0 points down, +pi/2 right.
const GEO = { thigh: .215, shin: .215, hipH: .42, spine: .285, sh: .065, upper: .18, fore: .155, gap: 0, headR: .112, stance: .09 };
function rest() { return { hx: 0, hy: 0, lean: 0, bend: 0, head: 0, la: -.56, lb: .24, ra: .56, rb: -.24, lfx: 0, lfy: 0, rfx: 0, rfy: 0, hdx: 0, hdy: 0 }; }
const KEYS = Object.keys(rest());
const dirv = a => [Math.sin(a), Math.cos(a)];
function ik(Hp, F, L1, L2, side) {
  let dx = F[0] - Hp[0], dy = F[1] - Hp[1], d = Math.hypot(dx, dy); const m = (L1 + L2) * .9995;
  if (d > m) { F = [Hp[0] + dx / d * m, Hp[1] + dy / d * m]; dx = F[0] - Hp[0]; dy = F[1] - Hp[1]; d = m; }
  const a = (L1 * L1 - L2 * L2 + d * d) / (2 * d), h = Math.sqrt(Math.max(0, L1 * L1 - a * a));
  const px = Hp[0] + a * dx / d, py = Hp[1] + a * dy / d; let nx = -dy / d, ny = dx / d;
  if (nx * side < 0) { nx = -nx; ny = -ny; }
  return [[px + nx * h, py + ny * h], F];
}
// All joints of one figure in pixels. The head sits on the neck; its lag only turns it about the neck.
function joints(f, p) {
  const S = f.S, bx = f.x, gy = f.gy;
  const Hp = [bx + p.hx * S, gy - (GEO.hipH - p.hy) * S];
  const sd = dirv(Math.PI - p.lean);
  const N = [Hp[0] + sd[0] * GEO.spine * S, Hp[1] + sd[1] * GEO.spine * S];
  const mid = [(Hp[0] + N[0]) / 2, (Hp[1] + N[1]) / 2], perp = [-sd[1], sd[0]];
  const Cc = [mid[0] + perp[0] * p.bend * S, mid[1] + perp[1] * p.bend * S];
  const u = 1 - GEO.sh / GEO.spine;
  const Sh = [(1 - u) * (1 - u) * Hp[0] + 2 * (1 - u) * u * Cc[0] + u * u * N[0], (1 - u) * (1 - u) * Hp[1] + 2 * (1 - u) * u * Cc[1] + u * u * N[1]];
  const lag = clamp(p.hdx / GEO.headR * .9, -.35, .35);
  const hd = dirv(Math.PI - (p.lean + p.head + lag)), hr = GEO.headR * S;
  const Hd = [N[0] + hd[0] * hr, N[1] + hd[1] * hr];
  const arm = (a, b) => { const e = dirv(a), E = [Sh[0] + e[0] * GEO.upper * S, Sh[1] + e[1] * GEO.upper * S]; const w = dirv(a + b); return [E, [E[0] + w[0] * GEO.fore * S, E[1] + w[1] * GEO.fore * S]]; };
  const st = GEO.stance;
  const footL = [bx + (-st + p.lfx) * S, gy - p.lfy * S], footR = [bx + (st + p.rfx) * S, gy - p.rfy * S];
  return { Hp, N, Cc, Sh, Hd, aL: arm(p.la, p.lb), aR: arm(p.ra, p.rb),
    lL: ik(Hp, footL, GEO.thigh * S, GEO.shin * S, -1), lR: ik(Hp, footR, GEO.thigh * S, GEO.shin * S, 1) };
}

// ---------------- the even-hose figure ----------------
// Each limb is one quadratic curve with its joint as the control point (k = .8): it bends toward the joint without a
// corner. One line weight for the whole body, round caps.
const HOSE = { w: 8, head: 7.5, k: .8 };
function ctrl(A, B, E, k) { const m = [(A[0] + E[0]) / 2, (A[1] + E[1]) / 2]; return [B[0] + (B[0] - m[0]) * k, B[1] + (B[1] - m[1]) * k]; }
const qpt = (A, Q, E, t) => { const s = 1 - t; return [s * s * A[0] + 2 * s * t * Q[0] + t * t * E[0], s * s * A[1] + 2 * s * t * Q[1] + t * t * E[1]]; };
// elbow of a two-bone arm, bent toward `down` (the figure's feet side)
function elbowD(Sh, Hn, L1, L2, down) {
  let dx = Hn[0] - Sh[0], dy = Hn[1] - Sh[1], d = Math.hypot(dx, dy) || 1e-6;
  if (d >= L1 + L2) return [Sh[0] + dx * L1 / (L1 + L2), Sh[1] + dy * L1 / (L1 + L2)];
  const a = (L1 * L1 - L2 * L2 + d * d) / (2 * d), h = Math.sqrt(Math.max(0, L1 * L1 - a * a));
  let nx = -dy / d, ny = dx / d; if (nx * down[0] + ny * down[1] < 0) { nx = -nx; ny = -ny; }
  return [Sh[0] + a * dx / d + nx * h, Sh[1] + a * dy / d + ny * h];
}
const lineScale = S => clamp(Math.sqrt(S / 380), .6, 1.15);
// f: {x, gy, S, col, fill, headCol, noL, noR, reachL, reachR}. headCol colours the head ring; a protagonist gets
// fill and headCol both set to the accent (a solid accent head). reachL / reachR: a world point the hand goes to (two-bone IK,
// elbow down), used when a hand holds a prop. Returns the joints.
function figure(f, p) {
  const S = f.S, j = joints(f, p), col = f.col || C.ink, fill = f.fill || C.paper;
  const sc = lineScale(S), w = Math.max(3, HOSE.w * sc), hw = Math.max(3, HOSE.head * sc);
  for (const [key, side] of [['reachL', 'aL'], ['reachR', 'aR']]) {
    if (!f[key]) continue;
    const E = elbowD(j.Sh, f[key], GEO.upper * S, GEO.fore * S, [0, 1]);
    j[side] = [E, f[key]];
  }
  g.save(); g.strokeStyle = col; g.fillStyle = col; g.lineCap = 'round'; g.lineJoin = 'round';
  g.lineWidth = w; g.beginPath();
  for (const [K, F] of [j.lL, j.lR]) { const Q = ctrl(j.Hp, K, F, HOSE.k); g.moveTo(j.Hp[0], j.Hp[1]); g.quadraticCurveTo(Q[0], Q[1], F[0], F[1]); }
  g.moveTo(j.Hp[0], j.Hp[1]); g.quadraticCurveTo(j.Cc[0], j.Cc[1], j.N[0], j.N[1]);
  [j.aL, j.aR].forEach(([El, Hn], ai) => { if (ai === 0 && f.noL || ai === 1 && f.noR) return; const Q = ctrl(j.Sh, El, Hn, HOSE.k); g.moveTo(j.Sh[0], j.Sh[1]); g.quadraticCurveTo(Q[0], Q[1], Hn[0], Hn[1]); });
  g.stroke();
  g.beginPath(); g.arc(j.Hd[0], j.Hd[1], GEO.headR * S, 0, Math.PI * 2); g.fillStyle = fill; g.fill();
  g.strokeStyle = f.headCol || col;
  g.lineWidth = hw; g.beginPath(); g.arc(j.Hd[0], j.Hd[1], GEO.headR * S, 0, Math.PI * 2); g.stroke();
  g.restore();
  j.lw = w;
  return j;
}

// ---------------- springs ----------------
// One spring per pose parameter, every one critically damped (zeta = 1): a pose arrives without overshoot. The
// differing speeds (hip fast, forearm slower, head loosest) still give overlap: forearms arrive late, never past.
const SPR = { hx: 20, hy: 24, lean: 13, bend: 12, head: 9, la: 13, ra: 13, lb: 9.5, rb: 9.5, lfx: 30, lfy: 30, rfx: 30, rfy: 30 };
const HEADSPR = 16;
// Integrate n figures at a fixed step from a pre-roll t0 and record at 240 Hz, so render(t) only reads a table and
// any seek order gives the same pose.
function simulate(n, target, t0, t1) {
  const dt = 1 / 1200, every = 5, out = [];
  const st = []; for (let i = 0; i < n; i++) { const p = target(i, t0), v = {}; for (const k in p) v[k] = 0; st.push({ p: { ...p }, v, hp: null, hv: [0, 0] }); }
  const rigidHead = p => { const hy = GEO.hipH - p.hy, s = GEO.spine, r = GEO.headR;
    return [p.hx + Math.sin(p.lean) * s + Math.sin(p.lean + p.head) * r, hy + Math.cos(p.lean) * s + Math.cos(p.lean + p.head) * r]; };
  const steps = Math.round((t1 - t0) / dt);
  for (let step = 0; step <= steps; step++) {
    const t = t0 + step * dt;
    if (step % every === 0) out.push(st.map(s => ({ ...s.p })));
    for (let i = 0; i < n; i++) {
      const s = st[i], tg = target(i, t);
      for (const k in SPR) { const w = SPR[k]; const a = w * w * (tg[k] - s.p[k]) - 2 * w * s.v[k]; s.v[k] += a * dt; s.p[k] += s.v[k] * dt; }
      const R = rigidHead(s.p); if (!s.hp) s.hp = [...R];
      for (let q = 0; q < 2; q++) { const a = HEADSPR * HEADSPR * (R[q] - s.hp[q]) - 2 * HEADSPR * s.hv[q]; s.hv[q] += a * dt; s.hp[q] += s.hv[q] * dt; }
      s.p.hdx = clamp(s.hp[0] - R[0], -.03, .03); s.p.hdy = clamp(s.hp[1] - R[1], -.03, .03);
    }
  }
  return { t0, rate: 240, frames: out, at(t) {
    const f = (t - this.t0) * this.rate, i = clamp(Math.floor(f), 0, this.frames.length - 2), u = clamp(f - i, 0, 1);
    const A = this.frames[i], B = this.frames[i + 1];
    return A.map((p, k) => { const q = {}; for (const key of KEYS) q[key] = lerp(p[key], B[k][key], u); return q; });
  } };
}
// growth from the ground: a critically damped step 0 -> 1 (replaces the original's 20 % overshoot pop)
function grow(tau, w = 14) { if (tau <= 0) return 0; return 1 - (1 + w * tau) * Math.exp(-w * tau); }
// breathing and sway with a phase per figure, so a group never moves in unison
function idle(seed, t) {
  const p = rest(), ph = seed * 1.93 + .4;
  p.hx += .004 * Math.sin(t * 1.25 + ph); p.lean += .012 * Math.sin(t * 1.05 + ph * 1.3);
  p.hy += .004 * (.5 + .5 * Math.sin(t * 2.1 + ph)); p.la -= .03 * Math.sin(t * 1.5 + ph); p.ra += .03 * Math.sin(t * 1.5 + ph + .7);
  p.head += .05 * Math.sin(t * .7 + ph * 2.1);
  return p;
}

// ---------------- curves ----------------
function quadPts(A, Q, E, n = 16) { const o = []; for (let i = 0; i <= n; i++) o.push(qpt(A, Q, E, i / n)); return o; }
function polyLen(P) { let L = 0; for (let i = 1; i < P.length; i++) L += Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]); return L; }
function strokePoly(P, upto, from = 0) {
  g.beginPath(); let L = 0, started = false;
  for (let i = 1; i < P.length; i++) {
    const s = Math.hypot(P[i][0] - P[i - 1][0], P[i][1] - P[i - 1][1]);
    const a = L, b = L + s; L = b;
    if (b < from) continue;
    const u0 = clamp((from - a) / (s || 1)), u1 = clamp((upto - a) / (s || 1));
    const p0 = [lerp(P[i - 1][0], P[i][0], u0), lerp(P[i - 1][1], P[i][1], u0)], p1 = [lerp(P[i - 1][0], P[i][0], u1), lerp(P[i - 1][1], P[i][1], u1)];
    if (!started) { g.moveTo(p0[0], p0[1]); started = true; }
    g.lineTo(p1[0], p1[1]);
    if (b >= upto) break;
  }
  g.stroke();
}

// ---------------- type ----------------
// Every text box is measured in screen pixels after the camera; a box outside the safe area is recorded in
// SE.violations (and console.error), so a page that puts words under the platform UI fails its own check.
let boxes = [], violations = [];
function text(s, x, y, { size = 40, w = 600, col = null, font = FONT.sans, align = 'left', track = 0, a = 1, italic = false } = {}) {
  if (a <= 0) return null;
  g.save(); g.globalAlpha = clamp(a); g.font = `${italic ? 'italic ' : ''}${w} ${size}px ${font}`; g.fillStyle = col || C.ink;
  g.textAlign = align; g.textBaseline = 'alphabetic'; g.letterSpacing = track + 'px'; g.fillText(s, x, y);
  const m = g.measureText(s), x0 = align === 'left' ? x : align === 'right' ? x - m.width : x - m.width / 2;
  const T = g.getTransform(), map = (px, py) => [T.a * px + T.c * py + T.e, T.b * px + T.d * py + T.f];
  const p0 = map(x0, y - size * .78), p1 = map(x0 + m.width, y + size * .24);
  const box = { text: s, x0: Math.min(p0[0], p1[0]), y0: Math.min(p0[1], p1[1]), x1: Math.max(p0[0], p1[0]), y1: Math.max(p0[1], p1[1]) };
  boxes.push(box);
  if (a > .05 && (box.x0 < SAFE.x0 || box.x1 > SAFE.x1 || box.y0 < SAFE.y0 || box.y1 > SAFE.y1)) {
    violations.push(box); console.error('stick-explainer: text outside the safe area', JSON.stringify(box));
  }
  g.restore();
  return box;
}
function textWidth(s, { size = 40, w = 600, font = FONT.sans, track = 0, italic = false } = {}) {
  g.save(); g.font = `${italic ? 'italic ' : ''}${w} ${size}px ${font}`; g.letterSpacing = track + 'px';
  const m = g.measureText(s).width; g.restore(); return m;
}

// ---------------- headline ----------------
// The bold line at the top of every frame, drawn in screen space (the camera never moves it). lines: strings in
// which one *word* between asterisks is the key word. Inter 800, all ink: the type is never the accent (Sid's rule,
// never blue type). The key word is marked by an ink underline under it: one smooth curve with a slight sag, in the
// people's line weight, below the descenders. o.ul (0 to 1) draws it on from left to right (default 1, fully drawn).
// Each line is one text box, so it is measured against the safe area like any other words. Returns the bottom y.
function headline(lines, o = {}) {
  const size = o.size || 96, x = o.x ?? SAFE.x0 + 4, lh = size * (o.leading || 1.08), w = o.w || 800, track = o.track ?? -1;
  let y = o.y ?? (ZONES.headline[0] + size * .9);
  const a = o.a ?? 1, ul = clamp(o.ul ?? 1);
  g.save(); g.setTransform(1, 0, 0, 1, 0, 0);
  for (const line of lines) {
    const parts = line.split('*');                     // odd parts are the key word
    let cx = x;
    parts.forEach((s, i) => {
      if (!s) return;
      const sw = textWidth(s, { size, w, track });
      g.save(); g.globalAlpha = clamp(a); g.font = `${w} ${size}px ${FONT.sans}`; g.letterSpacing = track + 'px';
      g.fillStyle = C.ink; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillText(s, cx, y); g.restore();
      if (i % 2 && ul > 0) {                           // the underline: ink, one curve, drawn on with ul
        const x0 = cx + size * .02, x1 = cx + sw - size * .06, uy = y + size * .17, sag = size * .035;
        const P = quadPts([x0, uy], [(x0 + x1) / 2, uy + sag * 2], [x1, uy - sag * .3], 24);
        g.save(); g.globalAlpha = clamp(a); g.strokeStyle = C.ink; g.lineCap = 'round'; g.lineWidth = o.ulw || Math.max(5, size * .075);
        strokePoly(P, ul * polyLen(P)); g.restore();
      }
      cx += sw;
    });
    const plain = parts.join(''), box = { text: plain, x0: x, y0: y - size * .78, x1: cx, y1: y + size * .24 };
    boxes.push(box);
    if (a > .05 && (box.x0 < SAFE.x0 || box.x1 > SAFE.x1 || box.y0 < SAFE.y0 || box.y1 > SAFE.y1)) {
      violations.push(box); console.error('stick-explainer: headline outside the safe area', JSON.stringify(box));
    }
    y += lh;
  }
  g.restore();
  return y - lh + size * .24;
}

// init(canvas, {palette, seed}); frame(t, draw) resets the random stream, the text record and the transform, paints
// the paper and calls draw(t). window.canvasReady resolves after the fonts load.
function init(canvas, o = {}) {
  cv = canvas; cv.width = W; cv.height = H; g = cv.getContext('2d');
  C = { ...(PALETTES[o.palette || 'light']), ...(o.colors || {}) }; SEED = o.seed ?? 7;
  SE.C = C;
  return g;
}
function begin() { rnd = mulberry(SEED); boxes = []; violations = []; g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; paper(); }
function frame(t, draw) { begin(); draw(t); SE.textBoxes = boxes; SE.violations = violations; g.setTransform(1, 0, 0, 1, 0, 0); }
function fontsReady(list) {
  const want = list || [`800 40px ${FONT.sans}`, `700 40px ${FONT.sans}`, `600 40px ${FONT.sans}`, `500 40px ${FONT.sans}`, `500 40px ${FONT.serif}`, `italic 500 40px ${FONT.serif}`];
  return Promise.all(want.map(f => document.fonts.load(f))).then(() => document.fonts.ready);
}

const SE = window.SE = {
  W, H, SAFE, ZONES, FONT, PALETTES, LW, GEO, HOSE, C,
  clamp, lerp, seg, ss, bell, eo, eio, mix, mulberry, random, dirv,
  rest, joints, ctrl, qpt, elbowD, figure, lineScale, simulate, grow, idle,
  quadPts, polyLen, strokePoly, text, textWidth, headline, init, begin, frame, fontsReady,
  get g() { return g; },
  textBoxes: [], violations: [],
};
})();
