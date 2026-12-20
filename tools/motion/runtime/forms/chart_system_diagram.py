"""System diagram (chart / system-diagram): a whole explanation told as one living diagram.

One continuous world, a camera that moves over it, a few shapes that each mean one thing, one accent colour that
carries state, and almost no words. Technique studied from a Dwarkesh Patel reel (analysis only:
workspace/4-Resources/research/creator-studies/2026-11-references/DdZ5L2sAu85/recipe.md); practice board
workspace/4-Resources/research/motion-system/samples/2026-11-13-system-diagram/ (Sid, 2026-11-13: "awesome i like
this"). The layout, the colours and the icons are ours.

The scene is data. World units are pixels at zoom 1; the origin is the middle of the world; y grows downward.

form_params:
  look:   "sf-night" | "sf-paper" | "sf-slate"   (a styleframe row's id wins; default sf-night)
  world:
    nodes:  [{"id": "model", "at": [0, -600], "icon": "model", "r": 46, "label": "", "on": false}]
            icon: model | user | data | web | doc | tool | none
    boxes:  [{"id": "window", "at": [0, 60], "size": [600, 920]}]            a container, at = its centre
    fields: [{"id": "tokens", "box": "window", "n": 900, "level": 0.2, "from": "bottom", "seed": 7}]
            the stuff inside a box (dots; rows of dashes on paper), shown up to `level` (0 to 1)
    items:  [{"id": "m1", "at": [-120, 300]}]                                a small square: a message, an agent, a job
    links:  [{"id": "l1", "from": "model", "to": "m1", "route": "straight"}]  route: straight | elbow
  events: [{"t": 1.2, "target": "m1", "do": "appear", "dur": 0.5, "from": "model"}, ...]
            appear / vanish      any element (an element with an appear event starts hidden; `from` = it travels in
                                 from that element)
            draw / undraw        a link (a link with a draw event starts undrawn)
            on / off             the accent state: what is active, attended, compromised
            hollow / solid       an item: emptied, forgotten, dead
            fill                 a field, {"to": 0.8}
            move                 a node or item, {"to": [x, y]}
            pulse                a link: one dot runs along it over `dur`
  camera: [{"t": 0, "at": [0, -430], "zoom": 1.7}, {"t": 6, "at": [0, -60], "zoom": 1.15}, ...]
            eased from key to key, with a slow breath so it never stops

Every frame is a pure function of time: renderAt(t) redraws the canvas from nothing; the only random source is the
seeded generator that places field particles. Labels are drawn on the canvas, so list each one in the card's copy[].
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


import json

LOOKS = {
    "sf-night": {"bg": ["radial", "#17181C", "#08090B"], "ink": [255, 255, 255], "token": [205, 212, 228],
                 "accent": [91, 140, 255], "cut": "#0E0F12", "grid": 0.045, "vignette": 0.5, "tilt": 0, "field": "dots", "link_a": 0.26},
    "sf-paper": {"bg": ["flat", "#FAFAF8", "#FAFAF8"], "ink": [25, 23, 20], "token": [25, 23, 20],
                 "accent": [91, 140, 255], "cut": "#FAFAF8", "grid": 0.05, "vignette": 0, "tilt": 0, "field": "rows", "link_a": 0.2},
    "sf-slate": {"bg": ["linear", "#3C414B", "#2A2E36"], "ink": [255, 255, 255], "token": [226, 231, 240],
                 "accent": [122, 164, 255], "cut": "#333842", "grid": 0.07, "vignette": 0.34, "tilt": 0.82, "field": "dots", "link_a": 0.3},
}
DOES = {"appear", "vanish", "draw", "undraw", "on", "off", "hollow", "solid", "fill", "move", "pulse"}
ICONS = {"model", "user", "data", "web", "doc", "tool", "none"}


def check_scene(params: dict) -> dict:
    """Return the scene with defaults filled, or raise ValueError naming what is wrong."""
    w = params.get("world") or {}
    bad, ids, kind = [], {}, {}
    for k in ("nodes", "boxes", "fields", "items", "links"):
        for e in w.get(k) or []:
            i = e.get("id")
            if not i or i in ids:
                bad.append(f"world.{k}: every element needs its own id ({i!r})")
            ids[i], kind[i] = e, k
    for n in w.get("nodes") or []:
        if n.get("icon", "model") not in ICONS:
            bad.append(f"node {n.get('id')}: icon {n.get('icon')!r} is not one of {sorted(ICONS)}")
    for f in w.get("fields") or []:
        if kind.get(f.get("box")) != "boxes":
            bad.append(f"field {f.get('id')}: box {f.get('box')!r} is not a box")
    for ln in w.get("links") or []:
        for end in ("from", "to"):
            if kind.get(ln.get(end)) not in ("nodes", "boxes", "items"):
                bad.append(f"link {ln.get('id')}: {end} {ln.get(end)!r} is not a node, box or item")
    for ev in params.get("events") or []:
        if ev.get("do") not in DOES:
            bad.append(f"event at {ev.get('t')}: do {ev.get('do')!r} is not one of {sorted(DOES)}")
        if ev.get("target") not in ids:
            bad.append(f"event at {ev.get('t')}: target {ev.get('target')!r} is not in the world")
        elif ev.get("do") in ("draw", "undraw", "pulse") and kind[ev["target"]] != "links":
            bad.append(f"event at {ev.get('t')}: {ev['do']} needs a link, {ev['target']} is in {kind[ev['target']]}")
        elif ev.get("do") == "fill" and kind[ev["target"]] != "fields":
            bad.append(f"event at {ev.get('t')}: fill needs a field")
        if ev.get("from") and ev["from"] not in ids:
            bad.append(f"event at {ev.get('t')}: from {ev['from']!r} is not in the world")
    cam = params.get("camera") or []
    if not cam:
        bad.append("camera: give at least one key {t, at, zoom}")
    if not ids:
        bad.append("world: empty (see lib/motion/forms/chart_system_diagram.py for the scene format)")
    if bad:
        raise ValueError("system-diagram: " + "; ".join(bad))
    return {"world": {k: w.get(k) or [] for k in ("nodes", "boxes", "fields", "items", "links")},
            "events": sorted(params.get("events") or [], key=lambda e: e.get("t", 0)),
            "camera": sorted(cam, key=lambda c: c.get("t", 0))}


def labels(params: dict) -> list:
    """Every on-screen string the scene draws (for the card's copy[])."""
    w = params.get("world") or {}
    return [e["label"] for k in ("nodes", "boxes", "items") for e in w.get(k) or [] if e.get("label")]


ENGINE = r"""
const SC = __SCENE__, LK = __LOOK__, W = __W__, H = __H__, END = T + TAIL;
const cv = document.getElementById("sd"), g = cv.getContext("2d");
const CX = W / 2, CY = W < H ? H * 0.47 : H / 2, F = 2400;
const col = (c, a) => "rgba(" + c[0] + "," + c[1] + "," + c[2] + "," + a + ")";
const mix = (a, b, u) => [0, 1, 2].map(i => Math.round(a[i] + (b[i] - a[i]) * u));
const cl = x => Math.max(0, Math.min(1, x)), sm = x => { x = cl(x); return x * x * (3 - 2 * x); };
const eo = x => 1 - Math.pow(1 - cl(x), 4), lerp = (a, b, u) => a + (b - a) * u;
function rng(seed) { let a = seed >>> 0; return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const EL = {}, KIND = {};
for (const k of ["nodes", "boxes", "fields", "items", "links"]) for (const e of SC.world[k]) { EL[e.id] = e; KIND[e.id] = k; }
const EV = {}; for (const e of SC.events) (EV[e.target] = EV[e.target] || []).push(e);
const CH = { appear: ["vis", 1], vanish: ["vis", 0], draw: ["drw", 1], undraw: ["drw", 0], on: ["act", 1], off: ["act", 0],
  hollow: ["hol", 1], solid: ["hol", 0] };
const has = (id, d) => (EV[id] || []).some(e => e.do === d);
// one channel of one element at time t: each event eases from where the channel was to its target
function chan(id, name, init, t) { let v = init; for (const e of EV[id] || []) { const c = CH[e.do]; let to;
    if (c && c[0] === name) to = c[1]; else if (e.do === "fill" && name === "lvl") to = e.to; else continue;
    if (t <= e.t) break; const d = e.dur == null ? (name === "lvl" ? 1.2 : 0.5) : e.dur;
    v = lerp(v, to, name === "vis" || name === "drw" ? eo((t - e.t) / d) : sm((t - e.t) / d)); } return v; }
function pos(id, t) { const e = EL[id]; let p = (e.at || [0, 0]).slice();
  for (const ev of EV[id] || []) { if (t <= ev.t) break; const d = ev.dur == null ? 0.6 : ev.dur;
    if (ev.do === "move") p = [lerp(p[0], ev.to[0], eo((t - ev.t) / d)), lerp(p[1], ev.to[1], eo((t - ev.t) / d))];
    else if (ev.do === "appear" && ev.from) { const q = pos(ev.from, t), u = eo((t - ev.t) / d); p = [lerp(q[0], p[0], u), lerp(q[1], p[1], u)]; } }
  return p; }
const vis = (id, t) => chan(id, "vis", has(id, "appear") ? 0 : 1, t);
const act = (id, t) => chan(id, "act", EL[id].on ? 1 : 0, t);
// field particles, placed once from a seed
for (const f of SC.world.fields) { const R = rng(f.seed == null ? 7 : f.seed), n = f.n || 600; f._p = [];
  for (let i = 0; i < n; i++) f._p.push({ x: R(), y: R(), r: 1.8 + R() * R() * 6, a: .35 + R() * .6 });
  f._rows = []; const b = EL[f.box], rows = Math.max(4, Math.round(b.size[1] / 26));
  for (let r = 0; r < rows; r++) { const row = [], end = .5 + R() * .5; let x = 0; const gap = (r % 4 === 3);
    while (!gap && x < end) { const w = .03 + R() * .1; row.push([x, Math.min(w, end - x)]); x += w + .02; } f._rows.push(row); } }
function camAt(t) { const K = SC.camera; let a = K[0], b = K[K.length - 1];
  for (let i = 0; i < K.length - 1; i++) if (t >= K[i].t && t <= K[i + 1].t) { a = K[i]; b = K[i + 1]; break; }
  if (t <= K[0].t) b = a; if (t >= K[K.length - 1].t) a = b; const u = a === b ? 0 : sm((t - a.t) / (b.t - a.t));
  return { x: lerp(a.at[0], b.at[0], u) + 6 * Math.sin(t * .5), y: lerp(a.at[1], b.at[1], u) + 5 * Math.sin(t * .37 + 1),
    z: lerp(a.zoom, b.zoom, u) * (1 + .012 * Math.sin(t * .8)) }; }
let C, ct, st;
function P(x, y) { const dx = (x - C.x) * C.z, dy = (y - C.y) * C.z; if (!LK.tilt) return [CX + dx, CY + dy, C.z];
  const s = F / (F - dy * st); return [CX + dx * s, CY + dy * ct * s, C.z * s]; }
function seg(a, b) { const p = P(a[0], a[1]), q = P(b[0], b[1]); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); }
function poly(pts, upto) { // draw a polyline up to a fraction of its length
  let L = 0; const d = []; for (let i = 1; i < pts.length; i++) { d.push(Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); L += d[i - 1]; }
  let left = L * upto; g.beginPath(); for (let i = 1; i < pts.length && left > 0; i++) { const u = Math.min(1, left / d[i - 1]);
    seg(pts[i - 1], [lerp(pts[i - 1][0], pts[i][0], u), lerp(pts[i - 1][1], pts[i][1], u)]); left -= d[i - 1]; } g.stroke(); return L; }
function along(pts, u) { let L = 0; const d = []; for (let i = 1; i < pts.length; i++) { d.push(Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])); L += d[i - 1]; }
  let left = L * u; for (let i = 1; i < pts.length; i++) { if (left <= d[i - 1] || i === pts.length - 1) { const k = d[i - 1] ? cl(left / d[i - 1]) : 0;
    return [lerp(pts[i - 1][0], pts[i][0], k), lerp(pts[i - 1][1], pts[i][1], k)]; } left -= d[i - 1]; } return pts[0]; }
function edge(id, toward, t) { // where a link meets an element
  const k = KIND[id], e = EL[id], c = k === "boxes" ? e.at : pos(id, t), dx = toward[0] - c[0], dy = toward[1] - c[1], L = Math.hypot(dx, dy) || 1;
  if (k === "nodes") { const r = (e.r || 46) + 4; return [c[0] + dx / L * r, c[1] + dy / L * r]; }
  if (k === "boxes") { const hw = e.size[0] / 2, hh = e.size[1] / 2, s = Math.min(hw / Math.abs(dx || 1e-9), hh / Math.abs(dy || 1e-9)); return [c[0] + dx * s, c[1] + dy * s]; }
  return c; }
function linkPts(l, t) { const ca = KIND[l.from] === "boxes" ? EL[l.from].at : pos(l.from, t), cb = KIND[l.to] === "boxes" ? EL[l.to].at : pos(l.to, t);
  if (l.route === "elbow") { const a = edge(l.from, [ca[0], cb[1]], t), b = edge(l.to, [ca[0], cb[1]], t); return [a, [ca[0], cb[1]], b]; }
  return [edge(l.from, cb, t), edge(l.to, ca, t)]; }
function icon(kind, x, y, r, c, lw) { g.strokeStyle = c; g.fillStyle = c; g.lineWidth = lw; g.lineCap = "round"; g.lineJoin = "round"; const k = r * .46; g.beginPath();
  if (kind === "model") { const n = r * .13; g.moveTo(x, y - k); g.quadraticCurveTo(x + n, y - n, x + k, y); g.quadraticCurveTo(x + n, y + n, x, y + k);
    g.quadraticCurveTo(x - n, y + n, x - k, y); g.quadraticCurveTo(x - n, y - n, x, y - k); g.fill(); }
  else if (kind === "user") { g.arc(x, y - k * .42, k * .42, 0, 7); g.moveTo(x - k * .85, y + k * .9); g.quadraticCurveTo(x, y - k * .25, x + k * .85, y + k * .9); g.stroke(); }
  else if (kind === "data") { g.ellipse(x, y - k * .6, k * .8, k * .3, 0, 0, 7); g.moveTo(x - k * .8, y - k * .6); g.lineTo(x - k * .8, y + k * .6);
    g.ellipse(x, y + k * .6, k * .8, k * .3, 0, Math.PI, 0, true); g.lineTo(x + k * .8, y - k * .6); g.moveTo(x - k * .8, y); g.ellipse(x, y, k * .8, k * .3, 0, Math.PI, 0, true); g.stroke(); }
  else if (kind === "web") { g.arc(x, y, k, 0, 7); g.moveTo(x - k, y); g.lineTo(x + k, y); g.moveTo(x + k * .45, y); g.ellipse(x, y, k * .45, k, 0, 0, 7); g.stroke(); }
  else if (kind === "doc") { g.moveTo(x - k * .65, y - k); g.lineTo(x + k * .25, y - k); g.lineTo(x + k * .65, y - k * .6); g.lineTo(x + k * .65, y + k); g.lineTo(x - k * .65, y + k); g.closePath();
    g.moveTo(x - k * .3, y - k * .1); g.lineTo(x + k * .3, y - k * .1); g.moveTo(x - k * .3, y + k * .4); g.lineTo(x + k * .3, y + k * .4); g.stroke(); }
  else if (kind === "tool") { g.arc(x, y, k * .5, 0, 7); for (let i = 0; i < 6; i++) { const a = i * Math.PI / 3; g.moveTo(x + Math.cos(a) * k * .72, y + Math.sin(a) * k * .72); g.lineTo(x + Math.cos(a) * k, y + Math.sin(a) * k); } g.stroke(); } }
function label(text, x, y, s, a) { if (!text) return; g.font = "600 " + Math.round(Math.max(26, 30 * Math.min(1.25, s))) + "px Inter"; g.textAlign = "center"; g.textBaseline = "top"; g.fillStyle = col(LK.ink, .82 * a); g.fillText(text, x, y); }

function renderAt(t) { t = Math.max(0, Math.min(END, t)); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = 1; g.clearRect(0, 0, W, H);
  C = camAt(t); ct = Math.cos(LK.tilt); st = Math.sin(LK.tilt);
  if (LK.bg[0] === "flat") g.fillStyle = LK.bg[1]; else { const b = LK.bg[0] === "radial" ? g.createRadialGradient(CX, CY, 80, CX, CY, Math.max(W, H) * .68) : g.createLinearGradient(0, 0, 0, H);
    b.addColorStop(0, LK.bg[1]); b.addColorStop(1, LK.bg[2]); g.fillStyle = b; } g.fillRect(0, 0, W, H);
  // ground grid, in the world so the camera moves over it
  const span = Math.max(W, H) / C.z * (LK.tilt ? 1.6 : .75), gs = 120; g.lineWidth = 1; g.strokeStyle = col(LK.ink, LK.grid); g.beginPath();
  for (let x = Math.floor((C.x - span) / gs) * gs; x <= C.x + span; x += gs) seg([x, C.y - span], [x, C.y + span]);
  for (let y = Math.floor((C.y - span) / gs) * gs; y <= C.y + span; y += gs) seg([C.x - span, y], [C.x + span, y]); g.stroke();
  // fields
  for (const f of SC.world.fields) { const b = EL[f.box], v = vis(f.id, t) * vis(b.id, t); if (v <= 0) continue; const lvl = chan(f.id, "lvl", f.level || 0, t), a = act(f.id, t);
    const c = mix(LK.token, LK.accent, a * .85), x0 = b.at[0] - b.size[0] / 2, y0 = b.at[1] - b.size[1] / 2, top = f.from === "top", pad = 16;
    if (LK.field === "rows") { const n = f._rows.length, rh = (b.size[1] - 2 * pad) / n; f._rows.forEach((row, r) => { const fr = top ? r / n : 1 - (r + 1) / n; const show = sm((lvl - fr) * n); if (show <= 0) return;
        const y = y0 + pad + (r + .5) * rh; g.strokeStyle = col(c, .78 * v * show); g.lineWidth = Math.min(6, rh * .28) * P(b.at[0], y)[2]; g.lineCap = "butt"; g.beginPath();
        row.forEach(d => seg([x0 + pad + 10 + d[0] * (b.size[0] - 2 * pad - 20), y], [x0 + pad + 10 + (d[0] + d[1] * show) * (b.size[0] - 2 * pad - 20), y])); g.stroke(); }); }
    else f._p.forEach(k => { const fr = top ? k.y : 1 - k.y, show = sm((lvl - fr) * 14 + .5); if (show <= 0) return; const p = P(x0 + pad + k.x * (b.size[0] - 2 * pad), y0 + pad + k.y * (b.size[1] - 2 * pad));
        g.fillStyle = col(c, k.a * v * show); g.beginPath(); g.arc(p[0], p[1], k.r * p[2], 0, 7); g.fill(); }); }
  // links, then the dots that run along them
  for (const l of SC.world.links) { const v = vis(l.id, t) * Math.min(vis(l.from, t), vis(l.to, t)), d = chan(l.id, "drw", has(l.id, "draw") ? 0 : 1, t); if (v <= 0 || d <= 0) continue;
    const a = act(l.id, t), pts = linkPts(l, t), z = P(pts[0][0], pts[0][1])[2]; g.strokeStyle = col(mix(LK.ink, LK.accent, a), (LK.link_a + (1 - LK.link_a) * a) * v); g.lineWidth = lerp(1.6, 3, a) * z; g.lineCap = "round"; poly(pts, d);
    for (const e of EV[l.id] || []) if (e.do === "pulse") { const u = (t - e.t) / (e.dur || 0.9); if (u <= 0 || u >= 1) continue; const q = along(pts, sm(u)), p = P(q[0], q[1]);
      g.fillStyle = col(LK.accent, 1); g.beginPath(); g.arc(p[0], p[1], 7 * p[2], 0, 7); g.fill(); g.fillStyle = col(LK.accent, .22); g.beginPath(); g.arc(p[0], p[1], 16 * p[2], 0, 7); g.fill(); } }
  // boxes
  for (const b of SC.world.boxes) { const v = vis(b.id, t); if (v <= 0) continue; const a = act(b.id, t), hw = b.size[0] / 2, hh = b.size[1] / 2, x = b.at[0], y = b.at[1];
    g.strokeStyle = col(mix(LK.ink, LK.accent, a), v); g.lineWidth = lerp(2.4, 4, a) * P(x, y)[2]; g.lineJoin = "round"; g.beginPath();
    seg([x - hw, y - hh], [x + hw, y - hh]); seg([x + hw, y - hh], [x + hw, y + hh]); seg([x + hw, y + hh], [x - hw, y + hh]); seg([x - hw, y + hh], [x - hw, y - hh]); g.stroke();
    const p = P(x, y + hh + 18); label(b.label, p[0], p[1], p[2], v); }
  // items
  for (const it of SC.world.items) { const v = vis(it.id, t); if (v <= 0) continue; const a = act(it.id, t), h = chan(it.id, "hol", it.hollow ? 1 : 0, t), q = pos(it.id, t), p = P(q[0], q[1]);
    const s = (it.size || 22) * p[2] * (.55 + .45 * v), c = mix(LK.ink, LK.accent, a); g.globalAlpha = v * (1 - .45 * h);
    if (h > .5) { g.fillStyle = LK.cut; g.fillRect(p[0] - s / 2, p[1] - s / 2, s, s); g.strokeStyle = col(c, .85); g.lineWidth = 2 * p[2]; g.strokeRect(p[0] - s / 2, p[1] - s / 2, s, s); }
    else { g.fillStyle = col(c, 1); g.fillRect(p[0] - s / 2, p[1] - s / 2, s, s); } g.globalAlpha = 1; label(it.label, p[0], p[1] + s / 2 + 12, p[2], v); }
  // nodes
  for (const n of SC.world.nodes) { const v = vis(n.id, t); if (v <= 0) continue; const a = act(n.id, t), q = pos(n.id, t), p = P(q[0], q[1]), r = (n.r || 46) * p[2] * (.6 + .4 * v), c = col(mix(LK.ink, LK.accent, a), v);
    g.globalAlpha = v; g.fillStyle = LK.cut; g.beginPath(); g.arc(p[0], p[1], r, 0, 7); g.fill(); g.globalAlpha = 1;
    if (a > 0) { g.strokeStyle = col(LK.accent, .22 * a * v); g.lineWidth = 12 * p[2]; g.beginPath(); g.arc(p[0], p[1], r + 8 * p[2], 0, 7); g.stroke(); }
    g.strokeStyle = c; g.lineWidth = 2.6 * p[2]; g.beginPath(); g.arc(p[0], p[1], r, 0, 7); g.stroke(); icon(n.icon || "model", p[0], p[1], r, c, 2.4 * p[2]); label(n.label, p[0], p[1] + r + 14, p[2], v); }
  if (LK.vignette) { const vg = g.createRadialGradient(CX, CY, Math.min(W, H) * .5, CX, CY, Math.max(W, H) * .64); vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, "rgba(0,0,0," + LK.vignette + ")"); g.fillStyle = vg; g.fillRect(0, 0, W, H); }
}
let NOW = 0; const draw = t => { NOW = t; renderAt(t); };
const clock = { t: 0 }; tl.to(clock, { t: END, duration: END, ease: "none", onUpdate: () => draw(clock.t) }, 0);
window.addEventListener("hf-seek", e => draw(e.detail.time - HEAD)); draw(0);
if (document.fonts && document.fonts.load) document.fonts.load('600 30px "Inter"').then(() => renderAt(NOW));
"""


def from_spec(spec, params, ctx):
    look = ctx.get("variant") if ctx.get("variant") in LOOKS else params.get("look") or "sf-night"
    if look not in LOOKS:
        raise ValueError(f"system-diagram: look {look!r} is not one of {sorted(LOOKS)}")
    scene = check_scene(params)
    w, h = spec["canvas"]["w"], spec["canvas"]["h"]
    script = (ENGINE.replace("__SCENE__", json.dumps(scene)).replace("__LOOK__", json.dumps(LOOKS[look]))
              .replace("__W__", str(w)).replace("__H__", str(h)))
    body = f'<canvas id="sd" width="{w}" height="{h}" data-role="base"></canvas>'
    return body, script, "#sd { position: absolute; left: 0; top: 0; }", ("Inter",), {}


if __name__ == "__main__":  # python3 chart_system_diagram.py --self-test
    ok = {"world": {"nodes": [{"id": "a", "at": [0, 0]}], "boxes": [{"id": "b", "at": [0, 300], "size": [200, 200]}],
                    "fields": [{"id": "f", "box": "b"}], "items": [{"id": "i", "at": [0, 300], "label": "job"}],
                    "links": [{"id": "l", "from": "a", "to": "i"}]},
          "events": [{"t": 1, "target": "l", "do": "draw"}, {"t": 0.5, "target": "f", "do": "fill", "to": 1}],
          "camera": [{"t": 0, "at": [0, 150], "zoom": 1}]}
    assert [e["t"] for e in check_scene(ok)["events"]] == [0.5, 1] and labels(ok) == ["job"]
    body, script, css, fonts, assets = from_spec({"canvas": {"w": 1080, "h": 1920}}, ok, {"variant": "sf-paper"})
    assert "__SCENE__" not in script and '"rows"' in script and "Math.random" not in script and "Date.now" not in script
    for broken in ({**ok, "camera": []}, {**ok, "events": [{"t": 0, "target": "a", "do": "draw"}]},
                   {**ok, "events": [{"t": 0, "target": "nope", "do": "on"}]}):
        try:
            check_scene(broken)
            raise SystemExit("self-test: a broken scene passed")
        except ValueError:
            pass
    print("chart_system_diagram self-test: pass")
