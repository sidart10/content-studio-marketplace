// Sketchnote 9x16 v1 kit (Sid's bake-off pick 2026-10-12; approved on the voice-clone Short v4, "I absolutely love it").
// Promoted from VID-2026-10-voice-clone-test/assets/motion/v4/_kit. Grammar: design-explainer-motion/references/sketchnote-9x16-v1.md.
// Paper, ink, stamps, tape labels, pen-drawn paths and waveforms. Objects are generated cut-outs copied into assets/obj/.
// Each page owns its copy of this file (new_short_page.py), so changing the plugin kit never alters an approved page.
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const CSS = `
  @font-face { font-family: "Architects Daughter"; src: url("assets/vendor/ArchitectsDaughter.woff2") format("woff2"); font-display: block; }
  * { margin: 0; padding: 0; box-sizing: border-box; }
  :root { --paper:#fbf8f1; --dot:#cfc8ba; --ink:#1d1b18; --red:#b42318; --green:#1a7f37; --mint:#dcfce7; --lime:#d9f99d; --pencil:#8f887c; }
  html, body { overflow: hidden; background: var(--paper); }
  #root { position: relative; overflow: hidden; background: var(--paper); }
  #page { position: absolute; inset: 0; overflow: hidden; }
  #cam { position: absolute; left: 0; top: 0; transform-origin: 0 0; font-family: "Architects Daughter", cursive; color: var(--ink); text-transform: uppercase; }
  #sheet { position: absolute; left: -400px; top: -400px; width: 1880px; height: 2720px; background-color: var(--paper);
    background-image: radial-gradient(var(--dot) 1.7px, transparent 1.9px); background-size: 32px 32px; background-position: 8px 8px; }
  .obj { position: absolute; transform-origin: 50% 50%; display: block; }
  .mul { mix-blend-mode: multiply; }
  .lbl { position: absolute; white-space: nowrap; letter-spacing: 4px; line-height: 1; transform-origin: 0 50%; }
  .hl { background: linear-gradient(transparent 16%, var(--lime) 16%, var(--lime) 90%, transparent 90%); padding: 0 12px; }
  .hlbar { position: absolute; background: var(--lime); transform-origin: 0 50%; z-index: 0; }
  .stamp2 { position: absolute; padding: 0.02em 0.28em 0.06em; border-style: solid; border-radius: 0.14em; white-space: nowrap;
    font-family: "Architects Daughter", cursive; font-weight: 700; letter-spacing: 0.08em; line-height: 1; mix-blend-mode: multiply; filter: url(#rough); }
  .stamp2.red { color: var(--red); border-color: var(--red); background: rgba(253,226,228,0.55); }
  .stamp2.green { color: var(--green); border-color: var(--green); background: rgba(220,252,231,0.6); }
  .stamp2.amber { color: #a15c07; border-color: #a15c07; background: rgba(254,243,199,0.65); }
  .stamp2.grey { color: #4a463f; border-color: #4a463f; background: rgba(240,238,232,0.94); mix-blend-mode: normal; }
  .strip { position: absolute; display: flex; align-items: center; justify-content: center; white-space: nowrap; letter-spacing: 0.03em;
    border: 3px solid var(--ink); border-radius: 4px; line-height: 1; font-family: "Architects Daughter", cursive; color: var(--ink); }
  html[data-resolution="landscape"] #sheet { left: -400px; top: -400px; width: 2720px; height: 1880px; }
  #pencil { position: absolute; left: 0; top: 0; width: 120px; height: 120px; z-index: 80; opacity: 0; transform-origin: 5px 115px; pointer-events: none; }
  .wr { display: inline-block; }
  svg.ink { position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none; z-index: 60; }
  svg.ink path { fill: none; stroke-linecap: round; stroke-linejoin: round; }
  `;
  document.head.insertAdjacentHTML("beforeend", "<style>" + CSS + "</style>");
  document.body.insertAdjacentHTML("afterbegin", `<svg width="0" height="0" style="position:absolute"><defs>
    <filter id="rough"><feTurbulence type="fractalNoise" baseFrequency="0.05" numOctaves="2" seed="7"/><feDisplacementMap in="SourceGraphic" scale="3"/></filter>
    <filter id="wobble"><feTurbulence type="fractalNoise" baseFrequency="0.03" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="2.4"/></filter></defs></svg>`);

  const $ = (id) => document.getElementById(id);
  const add = (h, parent = "items") => $(parent).insertAdjacentHTML("beforeend", h);
  // camera transform that puts sheet point (cx,cy) at frame point (fx,fy) at scale s
  const camAt = (s, cx, cy, fx = 540, fy = 960) => ({ scale: s, x: fx - s * cx, y: fy - s * cy });
  // generated object; multiply-blended on paper unless o.blend === false (use opaque when it overlaps other objects)
  const obj = (id, src, o) => add(`<img class="obj${o.blend === false ? "" : " mul"}" id="${id}" src="assets/${src}" alt=""
      style="left:${o.x}px;top:${o.y}px;width:${o.w}px;transform:rotate(${o.rot || 0}deg);z-index:${o.z || 2};${o.op != null ? "opacity:" + o.op + ";" : ""}">`);
  // hand lettering, uppercase Architects Daughter; o.fs >= 64 for anything that must read on a phone
  const lbl = (id, text, o) => (o.color === "var(--pencil)" && (o.color = "#8f887c"), add(`<div class="lbl" id="${id}" style="left:${o.x}px;top:${o.y}px;font-size:${o.fs}px;color:${o.color || "var(--ink)"};z-index:${o.z || 20};${o.ls != null ? "letter-spacing:" + o.ls + "px;" : ""}${o.op != null ? "opacity:" + o.op + ";" : ""}${o.rot ? "transform:rotate(" + o.rot + "deg);" : ""}">${o.hl ? `<span class="hl">${text}</span>` : text}</div>`));
  // rubber stamp centred on (x,y); position it with xPercent/yPercent in setStamp. kind: red (fail, no), green (pass), amber (close, almost), grey (meh)
  const stamp = (id, text, o) => add(`<div class="stamp2 ${o.kind || "red"}" id="${id}" style="left:${o.x}px;top:${o.y}px;font-size:${o.fs}px;border-width:${o.bw || Math.max(6, Math.round(o.fs * 0.1))}px;z-index:${o.z || 70};opacity:0">${text}</div>`);
  // paper tape label with an ink outline (used where an object has no label window big enough for 64 px lettering)
  const strip = (id, text, o) => add(`<div class="strip" id="${id}" style="left:${o.x}px;top:${o.y}px;width:${o.w}px;height:${o.h}px;font-size:${o.fs}px;background:${o.bg || "#ffffff"};transform:rotate(${o.rot || 0}deg);z-index:${o.z || 30}">${text}</div>`);
  // pen path with pathLength=1 so a 0->1 dash offset draws it on
  const ink = (id, d, o = {}) => {
    const p = document.createElementNS(NS, "path");
    p.id = id; p.setAttribute("d", d); p.setAttribute("pathLength", "1");
    Object.assign(p.style, { stroke: o.color || "var(--ink)", strokeWidth: (o.w || 10) + "px", strokeDasharray: "1", strokeDashoffset: o.shown ? "0" : "1", opacity: o.shown ? 1 : 0 });
    if (o.filter) p.setAttribute("filter", "url(#" + o.filter + ")");
    if (o.dots) { p.style.strokeDasharray = o.dots; p.style.strokeDashoffset = "0"; p.style.opacity = 1; p.removeAttribute("pathLength"); }
    $(o.svg || "ink").appendChild(p);
    return p;
  };
  // waveform as a pen zigzag through amplitudes (0..1); seeded jitter keeps it hand-drawn
  const wave = (x0, x1, cy, A, amps) => {
    const n = amps.length, step = (x1 - x0) / (n - 1);
    let d = `M${x0.toFixed(1)} ${cy}`;
    for (let i = 0; i < n; i++) {
      const s = i % 2 ? 1 : -1, y = cy + s * Math.max(0.04, amps[i]) * A;
      d += ` L${(x0 + i * step).toFixed(1)} ${y.toFixed(1)}`;
    }
    return d + ` L${x1.toFixed(1)} ${cy}`;
  };
  let seed = 11;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const ampsSmooth = (n, base = 0.55, jitter = 0.35) => Array.from({ length: n }, (_, i) => base + jitter * Math.sin(i * 0.45) * Math.cos(i * 0.17) + 0.15 * (rnd() - 0.5));
  // timeline helpers (easing family from the bake-off: expo.out slams, power3.out punches/pushes, power2.out pen strokes)
  const draw = (tl, sel, t, dur = 0.24, ease = "power2.out") => { tl.set(sel, { opacity: 1 }, t); tl.to(sel, { strokeDashoffset: 0, duration: dur, ease }, t); };
  const slam = (tl, sel, t, from = 1.6, dur = 0.12) => { tl.set(sel, { opacity: 1, scale: from }, t); tl.to(sel, { scale: 1, duration: dur, ease: "expo.out" }, t); };
  const setStamp = (tl, sel, rot = -9) => tl.set(sel, { xPercent: -50, yPercent: -50, rotation: rot, opacity: 0 }, 0);
  const rise = (tl, sel, t, dur = 0.22) => tl.to(sel, { opacity: 1, y: 0, duration: dur, ease: "expo.out" }, t);
  const punch = (tl, sel, t, from = 0.3, dur = 0.34) => { tl.set(sel, { opacity: 1, scale: from }, t); tl.to(sel, { scale: 1, duration: dur, ease: "expo.out" }, t); };
  const hit = (tl, sel, t, px = 7) => tl.fromTo(sel, { y: 0 }, { y: px, duration: 0.05, ease: "power2.out", yoyo: true, repeat: 1, immediateRender: false }, t + 0.06);
  // pencil ghost -> ink: an element sketched faintly from frame 0 that inks in on its word
  const inkIn = (tl, sel, t, dur = 0.16) => { tl.to(sel, { opacity: 1, filter: "grayscale(0)", duration: dur, ease: "power2.out" }, t); };
  // draw several pen paths in order, gap seconds apart (a sketch built stroke by stroke)
  const drawSeq = (tl, sels, t, gap = 0.12, dur = 0.22) => sels.forEach((s, i) => draw(tl, s, t + i * gap, dur));
  // the hand pencil used by write(); added once per page, hidden until it writes
  const PENCIL = '<svg id="pencil" viewBox="0 0 150 150"><g transform="rotate(-45 75 75)"><rect x="62" y="-20" width="26" height="130" rx="4" fill="#fde68a" stroke="#1d1b18" stroke-width="5"/><rect x="62" y="-20" width="26" height="22" rx="4" fill="#fecaca" stroke="#1d1b18" stroke-width="5"/><path d="M62 110 L75 146 L88 110 Z" fill="#f5deb3" stroke="#1d1b18" stroke-width="5" stroke-linejoin="round"/><path d="M71 134 L75 146 L79 134 Z" fill="#1d1b18"/></g></svg>';
  const pencil = () => { if (!$("pencil")) $("items").insertAdjacentHTML("beforeend", PENCIL); };
  // handwrite a label: the pencil glides along its baseline while a clip reveals the letters left to right.
  // dur defaults to about 0.045 s per character (clamped 0.35-1.6 s). The label must already exist (lbl/strip/note).
  // A plain label with <br> line breaks is written line by line: dur is split across the lines by character count and
  // the pencil follows each line's own baseline (labels with markup such as .hl spans keep the one-clip reveal).
  // options default to window.SK_WRITE_DEFAULT (new pages set stroke handwriting there); {mode:"clip"} forces the reveal.
  const write = (tl, sel, t, dur, options = window.SK_WRITE_DEFAULT) => {
    const strokes = options?.mode === "strokes" && window.SK_WRITE_STROKES;
    if (!strokes) pencil();
    const el = document.querySelector(sel);
    const d = dur || Math.min(1.6, Math.max(0.35, (el.textContent || "").length * 0.045));
    if (strokes) {
      if (strokes(tl, el, t, d, options, PENCIL)) return;
      pencil();
    }
    const kids = Array.from(el.children);
    if (!el.dataset.wl && kids.length && kids.every((k) => k.tagName === "BR")) {
      el.innerHTML = el.innerHTML.split(/<br\s*\/?>/i).map((s) => `<span class="wl" style="display:block;width:fit-content">${s}</span>`).join("");
      el.dataset.wl = "1";
    }
    const lines = Array.from(el.querySelectorAll(":scope > .wl"));
    if (lines.length > 1) {
      const n = lines.map((l) => Math.max(1, l.textContent.trim().length)), tot = n.reduce((a, b) => a + b, 0);
      tl.set(el, { opacity: 1 }, 0);
      let tt = t;
      lines.forEach((ln, i) => {
        const di = d * n[i] / tot, x = el.offsetLeft + ln.offsetLeft, y = el.offsetTop + ln.offsetTop, w = ln.offsetWidth, h = ln.offsetHeight;
        tl.set(ln, { clipPath: "inset(0 100% 0 0)" }, 0);
        tl.set("#pencil", { opacity: 1, x: x - 5, y: y + h * 0.8 - 115, rotation: 0 }, tt);
        tl.to("#pencil", { x: x + w - 5, duration: di, ease: "none" }, tt);
        tl.to("#pencil", { rotation: 5, duration: di / 4, yoyo: true, repeat: 3, ease: "sine.inOut" }, tt);
        tl.to(ln, { clipPath: "inset(0 0% 0 0)", duration: di, ease: "none" }, tt);
        tt += di;
      });
      tl.set("#pencil", { opacity: 0 }, t + d + 0.05);
      return;
    }
    const r = { x: el.offsetLeft, y: el.offsetTop, w: el.offsetWidth, h: el.offsetHeight };
    tl.set(el, { opacity: 1, clipPath: "inset(0 100% 0 0)" }, 0);
    tl.set("#pencil", { opacity: 1, x: r.x - 5, y: r.y + r.h * 0.8 - 115 }, t);
    tl.to("#pencil", { x: r.x + r.w - 5, duration: d, ease: "none" }, t);
    tl.to("#pencil", { rotation: 5, duration: d / 6, yoyo: true, repeat: 5, ease: "sine.inOut" }, t);
    tl.to(el, { clipPath: "inset(0 0% 0 0)", duration: d, ease: "none" }, t);
    tl.set("#pencil", { opacity: 0 }, t + d + 0.05);
  };
  // pencil ghost: the element sits faint and grey from frame 0, then inks to full colour on its word
  const ghost = (tl, sel, t, dur = 0.18) => { tl.set(sel, { opacity: 0.28, filter: "grayscale(1)" }, 0); inkIn(tl, sel, t, dur); };
  window.SK = { NS, $, add, camAt, obj, lbl, stamp, strip, ink, wave, rnd, ampsSmooth, draw, drawSeq, write, ghost, pencil, slam, setStamp, rise, punch, hit, inkIn };
})();
