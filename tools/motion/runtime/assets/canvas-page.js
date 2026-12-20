// Host a same-origin render(seconds) page in a root composition. Pass a fresh,
// sized iframe with an id and no src. For async setup, ready(page) must return
// the engine's initialization promise (including its image and font loads).
//
// Reading contract: the probe (tools/motion/runtime/probe.js) cannot see words
// drawn into a canvas. An engine page that prints words should also define
//   window.TEXTS = t => [{text, x, y, w, h, id?, role?}, ...]
// listing the words visible at time t, boxes in the engine page's CSS pixels
// (the frame's, since the iframe fills it). The probe calls it after each
// frame seek and holds every word to the same reading-time and in-frame rules
// as DOM text. A page with neither TEXTS nor DOM text is reported as reading
// "not_checked", never as a pass. TEXTS must be a pure function of t, like
// render(t); id keeps one word's runs together when its text changes.
window.mountCanvasPage = function (tl, frame, src, ready) {
  const root = frame.closest("[data-composition-id]");
  const duration = Number(root.dataset.duration);
  const fps = Number(root.dataset.fps || 30);
  let seconds = 0;
  let page;
  let painted;

  function draw(t) {
    // GSAP rounds times. Restore integer frame boundaries for engines which
    // use floor(t * fps), while preserving intentional subframe seeks.
    const boundary = Math.round(t * fps) / fps;
    seconds = Math.abs(t - boundary) <= 0.000001 ? boundary : t;
    if (page && painted !== seconds) {
      page.render(seconds);
      painted = seconds;
    }
  }

  const loaded = new Promise((resolve) => {
    frame.addEventListener("load", resolve, { once: true });
    frame.src = src;
  });
  const initialized = loaded.then(async () => {
    const engine = frame.contentWindow;
    if (ready) await ready(engine);
    await engine.document.fonts.ready;
    if (typeof engine.render !== "function" || engine.READY === false) {
      throw new Error("Canvas page must finish initialization before render(t): " + src);
    }
    page = engine;
    draw(seconds);
  });
  window.__hf = window.__hf || {};
  window.__hf.buildReady = window.__hf.buildReady || {};
  window.__hf.buildReady[frame.id] = initialized;

  // Tween a property setter so plain GSAP seek(t), which suppresses event
  // callbacks by default, also paints. The runtime event supplies exact time.
  const clock = { get time() { return seconds; }, set time(t) { draw(t); } };
  tl.fromTo(clock, {time: 0}, {time: duration, duration, ease: "none"}, 0);
  window.addEventListener("hf-seek", event => draw(event.detail.time));
  return initialized;
};
