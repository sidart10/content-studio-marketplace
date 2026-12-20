#!/usr/bin/env node
/* One headless-Chrome seek pass over a HyperFrames project. Measures only; every judgement lives in probe.py.

    node probe.js CONFIG.json        (probe.py writes CONFIG and sets NODE_PATH so puppeteer-core resolves)

CONFIG: {index, width, height, step, extra_times[], roles[], track[] (CSS selectors), scopes[] ("@root" or selectors),
         chromes: [{path, headless}], seam?: {L, fps}}   chromes are tried in order until one starts; seam (a loop)
         adds element states at 0, 1 frame, L - 1 frame and L for the loop seam check.

Loads index.html, waits for window.__timelines.main and for every declared font face, then seeks the paused timeline
the way the HyperFrames runtime does (land, step 0.001 s beside and back) every `step` seconds, at every tween start and end (read from the GSAP timeline), at extra_times and at the last frame.
At each sample it records:
  roles   every [data-role] element in CONFIG.roles: effective opacity (ancestor opacity x clip windows), element box
          (b), union of its text line boxes (r), the same trimmed to the glyphs' ink (k), rendered font px and glyph
          ink height (font metrics x on-screen scale),
          text-shadow / -webkit-text-stroke / drop-shadow halos with their colours, the number in its text
  track   the same for every element matched by an assertion selector (boxes even while invisible)
  lines   every [data-geometry] SVG path: points along its drawn part (draw-on dashoffset), stroke width, on screen
  sig     a hash of everything visible under each scope (boxes, opacity, transforms, colours, SVG geometry, text),
          so equal hashes mean nothing on screen changed: sig for the scope's first match, sigs one per match
Then one screenshot of frame 0 (transparent background) is scored for content against its modal colour.
Prints one JSON object on stdout.
*/
'use strict';
const fs = require('fs');

let puppeteer;
try {
  puppeteer = require('puppeteer-core');
} catch (e) {
  console.error('puppeteer-core not found on NODE_PATH (probe.py sets it from the npx or global hyperframes install)');
  process.exit(3);
}

const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));

// Runs inside the page. Serialised by puppeteer, so it must not touch anything outside its own scope.
function install(opts) {
  const ROLES = new Set(opts.roles);
  const root = document.querySelector('[data-composition-id="main"]') || document.querySelector('[data-composition-id]') || document.body;
  const tl = window.__timelines.main;
  let next = 0;
  const pid = (el) => { if (el.__mp === undefined) el.__mp = next++; return el.__mp; };
  const r1 = (v) => Math.round(v * 10) / 10;

  // a clip is on screen only inside its data-start/data-duration window; the root composition spans the whole piece
  const outsideWindow = (e, t) => {
    if (e === root || !e.dataset || e.dataset.start === undefined || e.dataset.duration === undefined) return false;
    const st = +e.dataset.start, du = +e.dataset.duration;
    return !(t >= st - 1e-6 && t < st + du - 1e-6);
  };
  function live(el, t) {
    let op = 1;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      if (outsideWindow(e, t)) return 0;
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
      op *= parseFloat(cs.opacity || '1');
      if (op <= 0) return 0;
    }
    return op;
  }
  // the visible window a clipping container (overflow other than visible) leaves its descendants, stopping at the
  // composition root, so the frame-edge checks still see text the camera carries off the canvas. Text a container
  // cuts away is not on screen: the Agent Atlas (2026-10-21) clips its map below a header strip, and labels under the
  // strip were reported as overlapping it although nothing of them could be seen.
  function clipOf(el) {
    let c = null;
    for (let e = el.parentElement; e && e !== root && e !== document.body && e !== document.documentElement; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
      const r = e.getBoundingClientRect();
      c = c ? [Math.max(c[0], r.left), Math.max(c[1], r.top), Math.min(c[2], r.right), Math.min(c[3], r.bottom)]
            : [r.left, r.top, r.right, r.bottom];
    }
    return c;
  }
  const cut = (q, c) => (c ? [Math.max(q[0], c[0]), Math.max(q[1], c[1]), Math.min(q[2], c[2]), Math.min(q[3], c[3])] : q);
  const empty = (q) => q[2] - q[0] <= 0.5 || q[3] - q[1] <= 0.5;
  // the union of the text's line boxes, not the (often full-width) container
  function textRect(el) {
    try {
      const rg = document.createRange();
      rg.selectNodeContents(el);
      const rs = [...rg.getClientRects()].filter((q) => q.width > 1 && q.height > 1);
      if (!rs.length) return null;
      return [Math.min(...rs.map((q) => q.left)), Math.min(...rs.map((q) => q.top)),
              Math.max(...rs.map((q) => q.right)), Math.max(...rs.map((q) => q.bottom))];
    } catch (e) {
      return null;
    }
  }
  const ctx = document.createElement('canvas').getContext('2d');
  // glyph metrics of the run at the computed font: ink = tallest ascender to lowest descender; the font box is what
  // Chrome's line boxes span, so (font box - ink) is how far a text rect overhangs the visible glyphs
  function metrics(cs, text) {
    ctx.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const m = ctx.measureText(text);
    return { aA: m.actualBoundingBoxAscent || 0, aD: m.actualBoundingBoxDescent || 0,
             fA: m.fontBoundingBoxAscent || 0, fD: m.fontBoundingBoxDescent || 0 };
  }
  function scaleOf(el, b) {  // on-screen scale from ancestor transforms (camera zooms, scale tweens)
    if (el instanceof HTMLElement && el.offsetWidth > 0) return b.width / el.offsetWidth;
    if (el.getScreenCTM) { const m = el.getScreenCTM(); if (m) return Math.hypot(m.a, m.b); }
    return 1;
  }
  function colours(v) {
    const out = [];
    const re = /rgba?\(([^)]+)\)/g;
    let m;
    while ((m = re.exec(v))) {
      const n = m[1].split(/[\s,/]+/).filter(Boolean).map(parseFloat);
      out.push({ rgb: n.slice(0, 3), a: n.length > 3 ? n[3] : 1 });
    }
    return out;
  }
  function halo(el) {  // every shadow or stroke drawn around the glyphs of el or its descendants
    const found = new Map();
    const add = (kind, value) => {
      const cs = colours(value);
      const seen = cs.filter((c) => c.a >= 0.05);
      if (cs.length && !seen.length) return;  // fully transparent: draws nothing
      const light = seen.some((c) => c.a >= 0.15 && (0.2126 * c.rgb[0] + 0.7152 * c.rgb[1] + 0.0722 * c.rgb[2]) / 255 > 0.6);
      found.set(kind + value, { kind, value: value.slice(0, 120), light });
    };
    const visit = (e) => {
      const cs = getComputedStyle(e);
      if (cs.textShadow && cs.textShadow !== 'none') add('text-shadow', cs.textShadow);
      const sw = parseFloat(cs.getPropertyValue('-webkit-text-stroke-width') || '0');
      if (sw > 0) add('text-stroke', `${sw}px ${cs.getPropertyValue('-webkit-text-stroke-color')}`);
      if (cs.filter && cs.filter.includes('drop-shadow')) add('drop-shadow', cs.filter);
      if ((e.tagName === 'text' || e.tagName === 'tspan') && cs.stroke && cs.stroke !== 'none' && parseFloat(cs.strokeWidth) > 0) add('svg-stroke', `${cs.stroke} ${cs.strokeWidth}`);
    };
    visit(el);
    el.querySelectorAll('*').forEach(visit);
    return [...found.values()];
  }
  function num(text) {
    const m = (text || '').replace(/(\d),(?=\d{3})/g, '$1').match(/-?\d+(?:\.\d+)?/);
    return m ? parseFloat(m[0]) : null;
  }
  function measure(el, t) {
    let op = live(el, t);
    const bb = el.getBoundingClientRect(), clip = clipOf(el);
    const bc = cut([bb.left, bb.top, bb.right, bb.bottom], clip);
    if (clip && empty(bc)) op = 0;   // wholly cut away by its container: not on screen
    const b = { left: bc[0], top: bc[1], right: bc[2], bottom: bc[3] };
    const o = { i: pid(el), op: Math.round(op * 1000) / 1000, b: [r1(b.left), r1(b.top), r1(b.right), r1(b.bottom)] };
    if (el.dataset && el.dataset.role) o.role = el.dataset.role;
    if (el.id) o.id = el.id;
    const text = (el.textContent || '').replace(/\s+/g, ' ').trim();
    if (text) o.text = text.slice(0, 48);
    const n = num(text);
    if (n !== null) o.num = n;
    if (op >= 0.01 && text) {
      const cs = getComputedStyle(el);
      const s = scaleOf(el, bb);
      const g = metrics(cs, text);
      let tr = textRect(el);
      if (tr && clip) { tr = cut(tr, clip); if (empty(tr)) { tr = null; o.op = 0; } }
      if (tr) {
        o.r = tr.map(r1);
        // ink box: the line-box union trimmed to the glyphs' real top (first line) and bottom (last line)
        const top = tr[1] + Math.max(0, g.fA - g.aA) * s, bot = tr[3] - Math.max(0, g.fD - g.aD) * s;
        if (bot > top) o.k = [tr[0], top, tr[2], bot].map(r1);
      }
      o.fpx = r1(parseFloat(cs.fontSize) * s);
      o.ink = r1((g.aA + g.aD) * s);
      // a role element whose visible text runs differ in size (a 150 px numeral and a 72 px line inside one title row
      // that is itself 16 px): its smallest visible run is its size for the minimum, its tallest glyphs for the maximum
      const runs = new Map();
      const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let n = tw.nextNode(); n; n = tw.nextNode()) {
        const p = n.parentElement, txt = (n.textContent || '').trim();
        if (!p || !txt || live(p, t) < 0.01) continue;
        runs.set(p, (runs.get(p) || '') + txt);
      }
      if (runs.size > 1 || (runs.size === 1 && !runs.has(el))) {
        let lo = Infinity, hi = 0;
        runs.forEach((txt, p) => {
          const pc = getComputedStyle(p), pg = metrics(pc, txt);
          lo = Math.min(lo, parseFloat(pc.fontSize) * s);
          hi = Math.max(hi, (pg.aA + pg.aD) * s);
        });
        o.fpx = r1(lo);
        o.ink = r1(hi);
      }
      const h = halo(el);
      if (h.length) o.halo = h;
    }
    return o;
  }
  function signature(scope, t) {
    if (live(scope, t) < 0.01) return 'hidden';
    let h = 5381;
    const push = (s) => { for (let k = 0; k < s.length; k++) h = ((h << 5) + h + s.charCodeAt(k)) | 0; };
    const walk = (e) => {
      if (outsideWindow(e, t)) return;
      const cs = getComputedStyle(e);
      if (cs.display === 'none' || cs.visibility === 'hidden') return;
      const op = parseFloat(cs.opacity || '1');
      if (op < 0.01) return;
      const r = e.getBoundingClientRect();
      push(`${e.tagName}|${Math.round(r.left * 2)},${Math.round(r.top * 2)},${Math.round(r.width * 2)},${Math.round(r.height * 2)}|` +
           `${Math.round(op * 100)}|${cs.transform}|${cs.filter}|${cs.color}|${cs.backgroundColor}|${cs.backgroundPosition}|${cs.clipPath}`);
      if (e instanceof SVGElement) {
        push(`${cs.strokeDashoffset}|${cs.fill}|${cs.stroke}`);
        for (const a of ['d', 'cx', 'cy', 'x', 'y', 'r', 'width', 'height', 'points', 'transform']) push(e.getAttribute(a) || '');
      }
      for (const c of e.childNodes) {
        if (c.nodeType === 3) push(c.nodeValue);
        else if (c.nodeType === 1) walk(c);
      }
    };
    walk(scope);
    return (h >>> 0).toString(16);
  }
  // seek the way HyperFrames' runtime does (hyperframe-runtime.js, gsap adapter): land on t with events on (onUpdate
  // drivers such as cameras and counters run), then step 0.001 s beside t and back with events off. A bare seek to 0 on
  // a fresh page skips tl.set(..., 0); the renderer's step applies it, so frame 0 here matches the render.
  const EPS = 0.001;
  const seek = (t) => {
    tl.pause();
    tl.totalTime(t, false);
    tl.totalTime(t >= EPS ? t - EPS : t + EPS, true);
    tl.totalTime(t, true);
  };
  const toGlobal = (a, t) => { for (let p = a.parent; p && p !== tl; p = p.parent) t = p.startTime() + t / (p.timeScale() || 1); return t; };

  function readingAt(t) {
    const frame = [0, 0, opts.width, opts.height];
    const out = [];
    for (const el of root.querySelectorAll('[data-role]')) {
      if (live(el, t) < 0.6) continue;
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      let text = '', visible = false, full = true;
      for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        const p = n.parentElement;
        if (p.closest('[data-role]') !== el || p.closest('script, style') || live(p, t) < 0.6) continue;
        text += n.nodeValue;
        if (!n.nodeValue.trim()) continue;
        const range = document.createRange();
        range.selectNodeContents(n);
        // clipOf starts at its argument's parent. Walk from the text node to include its own wrapper.
        const clip = cut(frame, clipOf(n));
        for (const r of range.getClientRects()) {
          const box = [r.left, r.top, r.right, r.bottom];
          if (empty(box)) continue;
          const shown = cut(box, clip);
          visible ||= !empty(shown);
          full &&= shown.every((v, i) => Math.abs(v - box[i]) <= 0.1);
        }
      }
      text = text.replace(/\s+/g, ' ').trim();
      if (visible && text) out.push({i: pid(el), id: el.id, role: el.dataset.role, text, full});
    }
    return out;
  }

  // A canvas-form host (assets/canvas-page.js) draws its words into a <canvas>, so the DOM walk above finds none. Its
  // engine page may list them: window.TEXTS(t) -> [{text, x, y, w, h, id?, role?}], the words visible at t in the
  // engine page's own CSS pixels. They are mapped into the frame through the iframe's box and read with the same rule.
  function canvasEngine() {
    const frame = root.querySelector('iframe#canvas-engine');
    if (!frame) return null;
    const win = frame.contentWindow;
    return { frame, win, texts: win && typeof win.TEXTS === 'function' ? win.TEXTS : null };
  }
  function canvasReadingAt(engine, t) {
    if (live(engine.frame, t) < 0.6) return [];
    const items = engine.texts.call(engine.win, t);
    if (!Array.isArray(items)) throw new Error(`canvas TEXTS(${t}) must return an array`);
    const fb = engine.frame.getBoundingClientRect();
    const sx = fb.width / (engine.win.innerWidth || fb.width), sy = fb.height / (engine.win.innerHeight || fb.height);
    const frame = cut([0, 0, opts.width, opts.height], clipOf(engine.frame));
    const out = [];
    for (const it of items) {
      const nums = [it && it.x, it && it.y, it && it.w, it && it.h];
      if (!it || typeof it.text !== 'string' || !nums.every(Number.isFinite)) {
        throw new Error(`canvas TEXTS(${t}) item must be {text, x, y, w, h}: ${JSON.stringify(it).slice(0, 120)}`);
      }
      const text = it.text.replace(/\s+/g, ' ').trim();
      const box = [fb.left + it.x * sx, fb.top + it.y * sy, fb.left + (it.x + it.w) * sx, fb.top + (it.y + it.h) * sy];
      if (!text || empty(box)) continue;
      const shown = cut(box, frame);
      if (empty(shown)) continue;
      const id = it.id === undefined || it.id === null ? text : String(it.id);
      out.push({i: 'canvas:' + id, id, role: it.role || 'canvas', text, full: shown.every((v, k) => Math.abs(v - box[k]) <= 0.1)});
    }
    return out;
  }

  window.__mprobe = {
    meta() {
      const ds = root.dataset || {};
      const duration = ds.duration ? +ds.duration : tl.duration();
      const fps = ds.fps ? +ds.fps : 30;
      const b = [];
      for (const a of tl.getChildren(true, true, true)) {
        const s = toGlobal(a, a.startTime());
        const e = toGlobal(a, a.endTime ? a.endTime() : a.startTime() + a.totalDuration());
        for (const v of [s, e]) if (Number.isFinite(v)) b.push(Math.round(v * 1000) / 1000);
      }
      const visual_hits = Object.entries(tl.labels).flatMap(([label, t]) => {
        if (!label.startsWith('sfx-hit:')) return [];
        const [, id, sfx] = /^sfx-hit:([^:]+):(.+)$/.exec(label) || [];
        return [{ id, sfx, t }];
      });
      return { duration, fps, visual_hits, timeline_s: tl.duration(), boundaries: [...new Set(b)].sort((x, y) => x - y),
               role_elements: root.querySelectorAll('[data-role]').length };
    },
    seek(t) { seek(t); },
    // First continuous readable run for each element and text value. MIT reference: lemo-opuscar core/render/readcheck.mjs.
    // Returns {source, entries}: source "dom", "canvas" (the engine's TEXTS(t), with any DOM text) or "not_checked" (a
    // canvas-form host with neither: its printed words cannot be read, so the seeks are skipped and the caller is told).
    // Called repeatedly, `frames` seeks per call, until done: one call over every frame of a software-WebGL engine page
    // runs past the browser protocol's per-call limit. The runs live in the page between calls, so the result is the
    // same as one pass.
    reading(duration, fps, frames) {
      let R = this._reading;
      if (!R) {
        const domText = !!root.querySelector('[data-role]');
        const engine = canvasEngine();
        if (engine && !domText && !engine.texts) return { done: true, source: 'not_checked', entries: [] };
        R = this._reading = { engine: engine && engine.texts ? engine : null, i: 0, seen: new Map(), active: new Map(), previous: new Map() };
      }
      const { engine, seen } = R;
      for (let n = 0; n < frames && R.i / fps < duration - 1e-9; n++, R.i++) {
        const i = R.i, at = i / fps;
        seek(at);
        const next = new Map();
        const current = new Map();
        for (const m of engine ? readingAt(at).concat(canvasReadingAt(engine, at)) : readingAt(at)) {
          const key = JSON.stringify([m.i, m.text]);
          if (!seen.has(key)) seen.set(key, {...m, at, hold: 0});
          const run = seen.get(key);
          const before = R.previous.get(m.i);
          // A type-on prefix or a rapidly changing counter value is part of the reveal.
          // Any clipped value still gets reported, even if another value takes its place.
          if (before && before !== run && m.full && before.full && before.hold < 0.3 &&
              at - before.at <= before.hold + 1e-6 &&
              (m.text.startsWith(before.text) || (m.role === 'number' && num(m.text) !== null && num(before.text) !== null))) {
            before.reveal = true;
          }
          current.set(m.i, run);
          if (m.full && (R.active.has(key) || run.at === at)) {
            run.hold = Math.min((i + 1) / fps, duration) - run.at;
            next.set(key, run);
          }
        }
        R.active = next;
        R.previous = current;
      }
      if (R.i / fps < duration - 1e-9) return { done: false };
      this._reading = null;
      return { done: true, source: engine ? 'canvas' : 'dom', entries: [...seen.values()] };
    },
    // loop seam (a spec with `loop`): every visible element's numeric state at time t, judged visible at wt (so a clip
    // whose window ends exactly at L still counts at t = L). Numbers, not a hash: sin(2*pi) leaves float noise that a
    // hash would call a change. lib/motion/seam.py compare_states judges them.
    state(t, wt) {
      seek(t);
      const out = {};
      const r2 = (v) => Math.round(v * 100) / 100;
      for (const el of root.querySelectorAll('*')) {
        const tag = el.tagName.toLowerCase();
        if (tag === 'script' || tag === 'style') continue;
        const op = live(el, wt);
        if (op <= 0.001) continue;
        const cs = getComputedStyle(el);
        const b = el.getBoundingClientRect();
        let m = [1, 0, 0, 1, 0, 0];
        if (cs.transform && cs.transform !== 'none') {
          try { const d = new DOMMatrix(cs.transform); m = [d.a, d.b, d.c, d.d, d.e, d.f].map((v) => Math.round(v * 10000) / 10000); } catch (e) { /* keep identity */ }
        }
        let text = '';
        for (const n of el.childNodes) if (n.nodeType === 3) text += n.nodeValue;
        let svg = '';
        if (el instanceof SVGElement) {
          svg = ['d', 'cx', 'cy', 'r', 'x', 'y', 'width', 'height', 'points', 'transform'].map((k) => el.getAttribute(k) || '').join('|') +
                `|${cs.strokeDashoffset}|${cs.fill}|${cs.stroke}`;
        }
        let canvas16 = null;
        if (tag === 'canvas') {
          try {
            const k = document.createElement('canvas'); k.width = 16; k.height = 16;
            const g = k.getContext('2d'); g.drawImage(el, 0, 0, 16, 16);
            const d = g.getImageData(0, 0, 16, 16).data; canvas16 = [];
            for (let i = 0; i < d.length; i += 4) canvas16.push(Math.round((d[i] + d[i + 1] + d[i + 2]) / 3));
          } catch (e) { canvas16 = null; }
        }
        const key = el.id ? '#' + el.id : tag + '@' + pid(el);
        out[key] = { rect: [r2(b.left), r2(b.top), r2(b.width), r2(b.height)], op: Math.round(op * 1000) / 1000, m,
                     color: cs.color, bg: cs.backgroundColor, text: text.trim(), svg, canvas16 };
      }
      return out;
    },
    // determinism: seek each time in the order given and fingerprint the whole frame (every element's computed state,
    // plus a 16x16 read of each canvas), so a picture that depends on seek order (an onUpdate counter that adds up,
    // state carried between seeks) shows as different fingerprints for the same t in different orders
    det(times) {
      const out = {};
      for (const t of times) {
        seek(t);
        let fp = signature(root, t);
        for (const c of root.querySelectorAll('canvas')) {
          try {
            const k = document.createElement('canvas'); k.width = 16; k.height = 16;
            const g = k.getContext('2d'); g.drawImage(c, 0, 0, 16, 16);
            let h = 5381; for (const v of g.getImageData(0, 0, 16, 16).data) h = ((h << 5) + h + (v >> 3)) | 0;
            fp += ':' + (h >>> 0).toString(16);
          } catch (e) { fp += ':canvas?'; }
        }
        out[t.toFixed(3)] = fp;
      }
      return out;
    },
    sample(t, track, scopes) {
      seek(t);
      const roles = [];
      for (const el of root.querySelectorAll('[data-role]')) {
        const role = el.dataset.role;
        if (!ROLES.has(role)) continue;
        const m = measure(el, t);
        if (el.hasAttribute('data-allow-overlap')) m.allow = 1;
        if (el.dataset.group) m.group = el.dataset.group;
        m.parent = el.parentElement ? pid(el.parentElement) : -1;
        const anc = [];
        for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) if (p.dataset && p.dataset.role) anc.push(pid(p));
        if (anc.length) m.anc = anc;
        roles.push(m);
      }
      const tr = {};
      for (const sel of track) {
        let els;
        try { els = [...document.querySelectorAll(sel)]; } catch (e) { tr[sel] = null; continue; }
        tr[sel] = els.map((el) => measure(el, t));
      }
      // sig: the scope's first match (static-stretch, finalHoldBreathes); sigs: one hash per match (keepsMoving)
      const sig = {}, sigs = {};
      for (const sel of scopes) {
        let els = [];
        try { els = sel === '@root' ? [root] : [...document.querySelectorAll(sel)]; } catch (e) { els = []; }
        sigs[sel] = els.map((el) => signature(el, t));
        sig[sel] = sigs[sel].length ? sigs[sel][0] : null;
      }
      // drawn lines (route maps, chart lines): elements marked data-geometry, sampled along the part drawn so far
      // (a stroke-dashoffset draw-on), in canvas pixels; probe.py flags text the line runs through
      const lines = [];
      const rb = root.getBoundingClientRect();
      for (const el of root.querySelectorAll('[data-geometry]')) {
        if (!el.getTotalLength || !el.getScreenCTM) continue;
        let op = 1;
        for (let p = el; p && p !== document.documentElement; p = p.parentElement) op *= parseFloat(getComputedStyle(p).opacity || '1');
        if (op < 0.3) continue;
        const len = el.getTotalLength(), cs = getComputedStyle(el), m = el.getScreenCTM();
        let frac = 1;
        const off = parseFloat(cs.strokeDashoffset);
        if (cs.strokeDasharray && cs.strokeDasharray !== 'none' && Number.isFinite(off) && len > 0) frac = Math.max(0, Math.min(1, 1 - off / len));
        if (frac <= 0 || !m) continue;
        const pts = [];
        for (let i = 0; i <= 200; i++) {
          const q = el.getPointAtLength(len * frac * i / 200), sp = new DOMPoint(q.x, q.y).matrixTransform(m);
          pts.push([Math.round(sp.x - rb.left), Math.round(sp.y - rb.top)]);
        }
        lines.push({ id: el.id || el.dataset.geometry, pts, w: (parseFloat(cs.strokeWidth) || 2) * Math.hypot(m.a, m.b) });
      }
      return { t, roles, track: tr, sig, sigs, lines };
    },
    async frame0(b64) {  // share of pixels that differ from the frame's modal colour (transparent counts as a colour)
      const img = new Image();
      img.src = 'data:image/png;base64,' + b64;
      await img.decode();
      const w = 192, h = Math.max(1, Math.round(192 * img.naturalHeight / img.naturalWidth));
      const c = document.createElement('canvas');
      c.width = w; c.height = h;
      const g = c.getContext('2d');
      g.drawImage(img, 0, 0, w, h);
      const d = g.getImageData(0, 0, w, h).data;
      const counts = new Map();
      for (let i = 0; i < d.length; i += 4) {
        const k = ((d[i] >> 4) << 12) | ((d[i + 1] >> 4) << 8) | ((d[i + 2] >> 4) << 4) | (d[i + 3] >> 4);
        counts.set(k, (counts.get(k) || 0) + 1);
      }
      let mk = 0, mc = -1;
      for (const [k, n] of counts) if (n > mc) { mk = k; mc = n; }
      const ref = [((mk >> 12) & 15) * 16 + 8, ((mk >> 8) & 15) * 16 + 8, ((mk >> 4) & 15) * 16 + 8, (mk & 15) * 16 + 8];
      let content = 0, opaque = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i + 3] > 16) opaque++;
        const diff = Math.max(Math.abs(d[i] - ref[0]), Math.abs(d[i + 1] - ref[1]), Math.abs(d[i + 2] - ref[2]), Math.abs(d[i + 3] - ref[3]));
        if (diff > 32) content++;
      }
      const n = w * h;
      return { content_pct: Math.round(10000 * content / n) / 100, opaque_pct: Math.round(10000 * opaque / n) / 100 };
    },
  };
  return true;
}

(async () => {
  let browser = null, used = null;
  const tried = [];
  for (const c of cfg.chromes) {
    try {
      browser = await puppeteer.launch({ executablePath: c.path, headless: c.headless,
        args: ['--allow-file-access-from-files', '--hide-scrollbars', '--force-color-profile=srgb', '--font-render-hinting=none'] });
      used = c.path;
      break;
    } catch (e) {
      tried.push(`${c.path}: ${String(e && e.message || e).split('\n')[0]}`);
    }
  }
  if (!browser) {
    console.error('no Chrome could start:\n' + tried.join('\n'));
    process.exit(2);
  }
  const out = { chrome: used, errors: [], failed: [] };
  try {
    const page = await browser.newPage();
    await page.evaluateOnNewDocument(cfg.watch_webgl);
    page.on('pageerror', (e) => out.errors.push(String(e && e.message || e).slice(0, 300)));
    // Chrome aborts a <video>'s range request when it seeks or swaps buffers (net::ERR_ABORTED on a media request):
    // that is normal playback, not a missing file (ai-security-race build, 2026-10-22). Real misses stay flagged.
    page.on('requestfailed', (r) => {
      const err = (r.failure() && r.failure().errorText) || '';
      if (err === 'net::ERR_ABORTED' && r.resourceType() === 'media') return;
      out.failed.push(r.url().slice(-160));
    });
    await page.setViewport({ width: cfg.width, height: cfg.height, deviceScaleFactor: 1 });
    await page.goto('file://' + cfg.index, { waitUntil: 'load', timeout: 30000 });
    await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main), { timeout: 15000, polling: 100 });
    // a canvas-form host (assets/canvas-page.js) paints only once its engine page has initialised; measure after that,
    // as canvas_check.js and the renderer do (no other build defines __hf.buildReady)
    await page.evaluate(async () => { const r = window.__hf && window.__hf.buildReady; if (r) await Promise.all(Object.values(r)); });
    out.fonts = await page.evaluate(async () => {
      if (!document.fonts) return [];
      await Promise.all([...document.fonts].map((f) => f.load().catch(() => null)));
      await document.fonts.ready;
      return [...document.fonts].map((f) => ({ family: f.family, status: f.status }));
    });
    await page.evaluate(install, { roles: cfg.roles, width: cfg.width, height: cfg.height });
    Object.assign(out, await page.evaluate(() => window.__mprobe.meta()));
    const last = Math.max(0, out.duration - 1 / out.fps);
    const want = [last];
    for (let k = 0; k * cfg.step <= last + 1e-9; k++) want.push(k * cfg.step);
    for (const v of out.boundaries.concat(cfg.extra_times || [])) if (v >= 0) want.push(Math.min(v, last));
    const times = [];
    for (const v of want.map((x) => Math.round(x * 1000) / 1000).sort((a, b) => a - b)) {
      if (!times.length || v - times[times.length - 1] > 0.004) times.push(v);
    }
    out.samples = [];
    for (const t of times) {
      out.samples.push(await page.evaluate((t, tr, sc) => window.__mprobe.sample(t, tr, sc), t, cfg.track, cfg.scopes));
    }
    if (cfg.reading) {
      let r;
      do r = await page.evaluate((d, f) => window.__mprobe.reading(d, f, 30), out.duration, out.fps); while (!r.done);
      out.reading = r.entries;
      out.reading_source = r.source;
    }
    // the same moments seeked forward, backward and interleaved must give the same frame (a seek to t is a pure
    // function of t, the way the renderer and HyperFrames' runtime use it)
    const dt = [...new Set([0, last / 3, last / 2, (2 * last) / 3, last].map((x) => Math.round(x * 1000) / 1000))];
    const orders = { forward: dt, reverse: [...dt].reverse(), interleaved: dt.map((_, i) => dt[(i * 3 + dt.length - 1) % dt.length]) };
    out.determinism = {};
    for (const [name, ts] of Object.entries(orders)) out.determinism[name] = await page.evaluate((ts) => window.__mprobe.det(ts), ts);
    // loop seam: states at 0, 1 and 2 frames, L minus 2 and 1 frames and L (cfg.seam = {L, fps}, a spec with `loop`)
    if (cfg.seam && cfg.seam.L > 0) {
      const L = cfg.seam.L, f = 1 / (cfg.seam.fps || out.fps || 30);
      out.seam = { L, fps: 1 / f };
      for (const [k, t, wt] of [['s0', 0, 0], ['s1', f, f], ['s2', 2 * f, 2 * f], ['sLm2', L - 2 * f, L - 2 * f],
                                ['sLm1', L - f, L - f], ['sL', L, L - 0.5 * f]]) {
        out.seam[k] = await page.evaluate((t, wt) => window.__mprobe.state(t, wt), t, wt);
      }
    }
    await page.evaluate(() => window.__mprobe.seek(0));
    const shot = await page.screenshot({ type: 'png', omitBackground: true, encoding: 'base64' });
    try {
      out.frame0 = await page.evaluate((b) => window.__mprobe.frame0(b), shot);
    } catch (e) {
      out.frame0 = null;
      out.errors.push('frame-0 pixel check: ' + String(e && e.message || e).slice(0, 200));
    }
    out.webgl_losses = await page.evaluate(() => window.__motionWebglLosses);
  } finally {
    await browser.close();
  }
  process.stdout.write(JSON.stringify(out));
})().catch((e) => {
  console.error(String(e && e.stack || e));
  process.exit(2);
});
