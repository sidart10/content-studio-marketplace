// Opt-in handwriting for sk.js. Glyph outlines and ordered pen paths are compiled from the kit font.
(function () {
  const NS = "http://www.w3.org/2000/svg";
  let nextMask = 0;
  const svg = (parent, tag, attrs) => {
    const node = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
    parent.append(node);
    return node;
  };

  function makeLine(container, text, letters, font, size, spacing, pencilHTML) {
    const line = document.createElement("span");
    const anchor = document.createElement("span");
    anchor.style.cssText = "display:inline-block;position:relative;width:0;height:0;vertical-align:baseline";
    anchor.setAttribute("aria-hidden", "true");
    const source = document.createElement("span");
    source.textContent = text;
    source.style.color = "transparent";
    line.append(anchor, source);
    container.append(line);
    const {em, space, glyphs} = font;
    const overlay = svg(anchor, "svg", {viewBox: `0 0 ${em} ${em}`});
    overlay.style.cssText = "position:absolute;top:0;left:0;width:1em;height:1em;overflow:visible;pointer-events:none";
    const defs = svg(overlay, "defs", {});
    const art = svg(overlay, "g", {"data-sk-line": ""});
    const strokes = [];
    let x = 0;
    for (const char of letters) {
      if (char === " ") {
        x += space + spacing;
        continue;
      }
      const data = glyphs[char];
      const id = "sk-handwriting-mask-" + nextMask++;
      const mask = svg(defs, "mask", {id, maskUnits: "userSpaceOnUse", x: -em, y: -2 * em, width: 3 * em, height: 4 * em});
      const glyph = svg(art, "path", {d: data.outline, fill: "currentColor", transform: `translate(${x} 0)`, mask: `url(#${id})`});
      const paths = data.strokes.map((d) => {
        const path = svg(mask, "path", {d, pathLength: 1, fill: "none", stroke: "white",
          "stroke-width": em * 0.134, "stroke-linecap": "round", "stroke-linejoin": "round"});
        Object.assign(path.style, {strokeDasharray: "1", strokeDashoffset: "1", opacity: "0"});
        const length = path.getTotalLength();
        return {path, length, x, weight: Math.max(length, em * 0.044)};
      });
      paths.at(-1).finish = (complete) => glyph.setAttribute("mask", complete ? "none" : `url(#${id})`);
      strokes.push(...paths);
      x += data.advance + spacing;
    }
    art.insertAdjacentHTML("beforeend", pencilHTML);
    const pen = art.lastElementChild;
    pen.removeAttribute("id");
    pen.classList.add("sk-stroke-pencil");
    const width = Math.min(106, size * 1.12) * em / size;
    pen.setAttribute("width", width);
    pen.setAttribute("height", width);
    const park = () => {
      pen.setAttribute("x", 0);
      pen.setAttribute("y", 0);
      pen.style.opacity = "0";
    };
    park();
    const tip = width * (75 + 71 / Math.SQRT2) / 150;
    const pose = (x, y) => {
      pen.setAttribute("x", x - tip);
      pen.setAttribute("y", y - tip);
      pen.style.opacity = "1";
    };
    return {art, park, pose, strokes};
  }

  function point(stroke, ratio) {
    const p = stroke.path.getPointAtLength(stroke.length * ratio);
    return {x: stroke.x + p.x, y: p.y};
  }

  function setStroke(stroke, ratio) {
    stroke.path.style.strokeDashoffset = String(1 - ratio);
    stroke.path.style.opacity = ratio > 0 ? "1" : "0";
    stroke.finish?.(ratio === 1);
  }

  function schedule(lines, em) {
    const strokes = lines.flatMap((line) => line.strokes.map((stroke) => ({...stroke, line})));
    let length = 0;
    for (const [index, stroke] of strokes.entries()) {
      const prev = strokes[index - 1];
      if (prev) {
        stroke.from = point(prev, 1);
        stroke.to = point(stroke, 0);
        const distance = prev.line === stroke.line
          ? Math.hypot(stroke.to.x - stroke.from.x, stroke.to.y - stroke.from.y)
          : em;
        length += Math.min(em * 0.19, em * 0.035 + distance * 0.24);
      }
      stroke.start = length;
      length += stroke.weight;
      stroke.end = length;
    }
    return (progress) => {
      const time = progress * length;
      for (const line of lines) line.park();
      for (const [index, stroke] of strokes.entries()) {
        const ratio = Math.max(0, Math.min(1, (time - stroke.start) / stroke.weight));
        // Avoid a floating-point sliver at the cue, including the mask on the last glyph.
        setStroke(stroke, time >= stroke.end ? 1 : ratio);
        if (progress <= 0 || progress >= 1) continue;
        if (time >= stroke.start && time < stroke.end) {
          const p = point(stroke, ratio);
          stroke.line.pose(p.x, p.y);
        } else {
          const prev = strokes[index - 1];
          if (prev?.line !== stroke.line || time < prev.end || time >= stroke.start) continue;
          const u = (time - prev.end) / (stroke.start - prev.end);
          stroke.line.pose(stroke.from.x + (stroke.to.x - stroke.from.x) * u,
            stroke.from.y + (stroke.to.y - stroke.from.y) * u - Math.sin(Math.PI * u) * em * 0.055);
        }
      }
    };
  }

  function wobble(tl, el, lines, start, end, {seed = 11, fps = 30}, unitsPerPixel) {
    const duration = Number(el.closest("[data-composition-id]")?.dataset.duration);
    const hold = Math.max(end, Number.isFinite(duration) ? duration : end) - start;
    const shift = (pair, line, axis) => {
      const input = (seed | 0) + Math.imul(pair + 1, 0x9e3779b9) + 97 * line + axis;
      const mixed = Math.imul(input ^ (input >>> 16), 0x45d9f3b);
      return ((mixed >>> 0) / 4294967296 - 0.5) * unitsPerPixel;
    };
    const clock = {get elapsed() { return 0; }, set elapsed(elapsed) {
      const pair = Math.floor(((start + elapsed) * fps + 0.0001) / 2);
      lines.forEach(({art}, i) => art.setAttribute("transform", `translate(${shift(pair, i, 0)} ${shift(pair, i, 1)})`));
    }};
    clock.elapsed = 0;
    tl.fromTo(clock, {elapsed: 0}, {elapsed: hold, duration: hold, ease: "none", immediateRender: false}, start);
  }

  window.SK_WRITE_STROKES = (tl, el, start, duration, options, pencilHTML) => {
    const font = window.SK_HANDWRITING;
    const hasHighlight = el.children.length === 1 && el.firstElementChild.matches(".hl") &&
      Array.from(el.childNodes).every((node) => node.nodeType !== Node.TEXT_NODE || !node.textContent.trim());
    const highlight = hasHighlight ? el.firstElementChild : null;
    const container = highlight || el;
    const style = getComputedStyle(container);
    if (!font || !style.fontFamily.includes("Architects Daughter") || style.fontWeight !== "400" ||
        Array.from(container.children).some((node) => node.tagName !== "BR")) return false;
    const source = [""];
    for (const node of container.childNodes) {
      if (node.nodeName === "BR") source.push("");
      else if (node.nodeType === Node.TEXT_NODE) source[source.length - 1] += node.textContent;
    }
    const text = source.map((line) => line.trim().replace(/\s+/g, " "));
    const letters = text.map((line) => Array.from(style.textTransform === "uppercase" ? line.toUpperCase() : line));
    if (!letters.some((line) => line.length) ||
        letters.some((line) => line.some((char) => char !== " " && !font.glyphs[char]))) return false;

    const size = parseFloat(style.fontSize);
    const spacing = (parseFloat(style.letterSpacing) || 0) * font.em / size;
    container.replaceChildren();
    const lines = text.map((line, i) => {
      if (i) container.append(document.createElement("br"));
      return makeLine(container, line, letters[i], font, size, spacing, pencilHTML);
    });
    const render = schedule(lines, font.em);
    // A tweened setter also runs when the host seeks with callbacks suppressed.
    const clock = {get progress() { return 0; }, set progress(value) { render(value); }};
    el.style.opacity = "0";
    tl.set(el, {opacity: 0}, 0);
    tl.set(el, {opacity: 1}, start);
    tl.fromTo(clock, {progress: 0}, {progress: 1, duration, ease: "none", immediateRender: false}, start);
    if (options.wobble) wobble(tl, el, lines, start, start + duration, options, font.em / size);
    return true;
  };
})();
