// Measure the composited viewport, including CSS, layered canvases and WebGL.
// One software browser takes every screenshot sequentially at device scale one.
const puppeteer = require("puppeteer-core");
const { pathToFileURL } = require("node:url");
const path = require("node:path");
const fs = require("node:fs");
const { createHash } = require("node:crypto");
const sharp = require("sharp"); // Image decoder bundled with the pinned HyperFrames CLI.

async function measure(browser, build) {
  const url = pathToFileURL(path.join(build, "index.html")).href;
  const spec = JSON.parse(fs.readFileSync(path.join(build, "spec.resolved.json"), "utf8"));
  const { w: width, h: height, fps } = spec.canvas;
  const errors = [];
  async function open() {
    const page = await browser.newPage();
    page.on("pageerror", error => errors.push(error.message));
    await page.setViewport({ width, height, deviceScaleFactor: 1 });
    await page.goto(url);
    await page.evaluate(async () => {
      const frame = document.querySelector("#stage > iframe#canvas-engine");
      if (!frame || document.querySelectorAll("iframe").length !== 1 ||
          !window.__hf?.buildReady?.[frame.id]) throw new Error("Missing generated canvas host");
      await window.__hf.buildReady[frame.id];
      if (!frame.src.startsWith(new URL("assets/engine/", location.href).href) ||
          !frame.contentDocument.querySelector("canvas")) throw new Error("Missing local engine canvas");
    });
    return page;
  }

  async function pixels(page, frame) {
    await page.evaluate(t => { window.__timelines.main.seek(t, true); }, frame / fps);
    const png = await page.screenshot({ type: "png", omitBackground: true });
    const rgba = await sharp(png).ensureAlpha().raw().toBuffer();
    return createHash("sha256").update(rgba).digest("hex");
  }
  const page = await open();
  const duration = await page.$eval('[data-composition-id="main"]', root => Number(root.dataset.duration));
  const count = Math.ceil(duration * fps - 1e-8);
  if (!Number.isSafeInteger(count) || count < 1) throw new Error("Invalid canvas frame count");
  const samples = [...new Set([0, 1, Math.floor(count / 3), Math.floor(count / 2), count - 2, count - 1])]
    .filter(i => i >= 0 && i < count).sort((a, b) => a - b);
  const reference = new Map();
  const mismatches = [], frozen = [];
  let previous, start = 0, changes = 0;
  function endHold(end) {
    if ((end - start) / fps > 1) frozen.push({ startFrame: start, endFrameExclusive: end });
  }
  for (let i = 0; i < count; i++) {
    const hash = await pixels(page, i);
    if (samples.includes(i)) reference.set(i, hash);
    if (i && previous !== hash) {
      endHold(i);
      start = i;
      changes++;
    }
    previous = hash;
  }
  endHold(count);
  for (const i of [...samples].reverse()) {
    if (await pixels(page, i) !== reference.get(i)) mismatches.push({ frame: i, order: "backward" });
  }
  await page.close();
  for (const i of samples) {
    const fresh = await open();
    if (await pixels(fresh, i) !== reference.get(i)) mismatches.push({ frame: i, order: "fresh" });
    await fresh.close();
  }
  if (errors.length) throw new Error(errors[0]);
  return { frames: count, fps, samples, mismatches, changes, frozen };
}

(async () => {
  const [executablePath, build] = process.argv.slice(2);
  const browser = await puppeteer.launch({ executablePath, headless: true,
    args: ["--allow-file-access-from-files", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  try { console.log(JSON.stringify(await measure(browser, build))); }
  finally { await browser.close(); }
})().catch(error => { console.error(error.message); process.exitCode = 1; });
