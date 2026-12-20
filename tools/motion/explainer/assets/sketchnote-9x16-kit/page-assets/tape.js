// Cassette tape object (the voice Short's recurring character: a tape = a copy of a voice). Needs assets/obj/cassette-cut.png
// (new_short_page.py --objects cassette-cut). From the bake-off tape.js, with the label fix:
// the image's label window is only ~20 % of the tape height, too small for 64 px lettering at grid size, so the label is a
// paper tape strip (ink outline) laid over the window, as tall as the lettering needs and up to 96 % of the tape width.
// cassette-cut.png is 1075x744 with transparent surround and label window (x 8.0-92.0 %, y 12.2-32.5 %).
window.TAPE_AR = 744 / 1075;
window.tapeHTML = function (id, W, o = {}) {
  const H = Math.round(W * window.TAPE_AR);
  const lab = o.labelColor || "#ffffff";
  const fs = o.fsPx || Math.round(W * (o.fs || 0.082));
  const sh = Math.round(fs * 1.22), sw = Math.round(W * (o.stripW || 0.94));
  const stamp = o.stamp
    ? `<div class="stamp ${o.stamp}" id="${id}-st" style="font-size:${Math.round(W * (o.stampFs || 0.17))}px;border-width:${Math.max(6, Math.round(W * 0.016))}px">${o.stampText || (o.stamp === "fail" ? "FAIL" : "PASS")}</div>`
    : "";
  return `<div class="tape" id="${id}" style="width:${W}px;height:${H}px;left:${o.x || 0}px;top:${o.y || 0}px;transform:rotate(${o.rot || 0}deg)">
    <div class="tlab" id="${id}-lab0" style="background:${lab}"></div>
    <img class="timg" src="${window.TAPE_SRC || "assets/obj/cassette-cut.png"}" alt="">
    <div class="ttxt" id="${id}-lab" style="font-size:${fs}px;width:${sw}px;height:${sh}px;left:${(W - sw) / 2}px;top:${Math.round(H * 0.2235 - sh / 2)}px;background:${lab}">
      <span id="${id}-txt">${o.text || ""}</span></div>
    ${stamp}
  </div>`;
};
window.TAPE_CSS = `
  .tape { position:absolute; transform-origin:50% 50%; }
  .tape .tlab { position:absolute; left:8%; top:12.2%; width:84%; height:20.3%; }
  .tape .timg { position:absolute; inset:0; width:100%; height:100%; }
  .tape .ttxt { position:absolute; display:flex; align-items:center; justify-content:center; border:3px solid #1d1b18; border-radius:4px;
    transform:rotate(-1deg); font-family:"Architects Daughter", cursive; text-transform:uppercase; letter-spacing:0.03em; color:#1d1b18; white-space:nowrap; line-height:1; z-index:2; }
  .tape .ttxt span { display:block; transform:translateY(0.06em); }
  .stamp { position:absolute; left:50%; top:66%; transform:translate(-50%,-50%) rotate(-11deg); padding:0.02em 0.28em 0.06em; z-index:3;
    border-style:solid; border-radius:0.14em; font-family:"Architects Daughter", cursive; font-weight:700; letter-spacing:0.08em; line-height:1;
    mix-blend-mode:multiply; filter:url(#rough); white-space:nowrap; }
  .stamp.fail { color:#b42318; border-color:#b42318; background:rgba(253,226,228,0.55); }
  .stamp.pass { color:#1a7f37; border-color:#1a7f37; background:rgba(220,252,231,0.6); }
  .stamp.near { color:#a15c07; border-color:#a15c07; background:rgba(254,243,199,0.65); }
  .stamp.meh { color:#4a463f; border-color:#4a463f; background:rgba(240,238,232,0.94); mix-blend-mode:normal; }
`;
