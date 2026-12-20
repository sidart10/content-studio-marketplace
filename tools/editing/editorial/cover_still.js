// One caption-free still of a built talking-head Short at time t, videos seeked to that frame (Short cover source).
// Usage: NODE_PATH=<puppeteer_dir from check_layout> node cover_still.js <index.html> <t> <out.png> <chrome>
const puppeteer = require('puppeteer-core');
const [index, t, out, chrome] = process.argv.slice(2);
(async () => {
  const browser = await puppeteer.launch({ executablePath: chrome, headless: 'new', args: ['--allow-file-access-from-files', '--hide-scrollbars', '--autoplay-policy=no-user-gesture-required'] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.goto('file://' + index, { waitUntil: 'load' });
  await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main), { timeout: 15000, polling: 200 });
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(async (t) => {
    window.__timelines.main.seek(t, false);
    const cw = document.getElementById('capwrap'); if (cw) cw.style.visibility = 'hidden';
    const vids = [...document.querySelectorAll('video')];
    await Promise.all(vids.map(v => new Promise(res => {
      const start = parseFloat(v.dataset.start || v.getAttribute('data-start') || '0');
      const off = parseFloat(v.getAttribute('data-media-start') || v.dataset.mediaStart || '0');
      const local = Math.max(0, t - start + off);
      v.pause(); v.muted = true;
      if (Math.abs(v.currentTime - local) < 0.02) return res();
      v.addEventListener('seeked', () => res(), { once: true });
      v.currentTime = local; setTimeout(res, 4000);
    })));
  }, parseFloat(t));
  await new Promise(r => setTimeout(r, 800));
  await page.screenshot({ path: out });
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
