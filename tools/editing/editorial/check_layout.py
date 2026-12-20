#!/usr/bin/env python3
"""Measure the built composition frame by frame and fail on text that collides or covers a page's text (free, local).

    check_layout.py <VID>/assets/motion/<short>/scenes.json --build <VID>/assets/motion/<short>/build [--step 0.2] [--gap 24]

Opens build/index.html in headless Chrome (puppeteer-core from the HyperFrames npx cache, system Chrome), seeks the GSAP
timeline every --step seconds and measures every visible text block (titles, subs, source lines, kickers, rows, chips,
the page source band, the cta pill, the caption) by its real rendered text bounds. Two rules, each reported once per
scene with when it starts and how long it lasts:

  crowded       two blocks overlap (error) or sit closer than --gap px one above the other (error); Sid 2026-10-13:
                "2% of the price" crowded the source line under the hook's rows
  misaligned    a rows-form card whose name or score is off the card's centre line, or whose name does not start where
                the padding (and logo) ends; Sid 2026-10-22: "This never lines up properly... The text is not centered"
  covers_page   on a page-zoom, an overlay (chip, kicker, cta, the source band's edge) half-covers a line of the page's
                own text; Sid 2026-10-13: the floating source label covered page text. Page lines come from Apple Vision
                OCR of the capture (find_text_boxes.py --all-lines, cached in build/.layout-cache/). Captions sit on a
                dark pill over pages by design and are counted, not failed.

Blocks still fading in or out (opacity under 0.6) are skipped, and an issue must hold for two samples in a row, so a
transition seam does not fail. Writes <build>/layout-check.json; exits 1 on any error. Run after --check, before render.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse, glob, json, os, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
def _find_chrome() -> str:
    """The headless shell hyperframes renders with, else desktop Chrome: the order of lib/motion/probe.py chromes(),
    so the checks see what the render sees. On 2026-11-11 desktop Chrome was first missing, then crashed at launch
    under puppeteer ("Failed to get the path for 1001") while the shell kept working."""
    shells = [s for base in ("~/.cache/hyperframes/chrome", "~/.hyperframes/chrome", "~/.cache/puppeteer")
              for s in glob.glob(os.path.expanduser(base + "/chrome-headless-shell/*/*/chrome-headless-shell"))]
    shells = sorted((s for s in shells if os.access(s, os.X_OK)), key=os.path.getmtime, reverse=True)
    return shells[0] if shells else "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


CHROME = os.environ.get("MOTION_PROBE_CHROME") or _find_chrome()

JS = r"""
const puppeteer = require('puppeteer-core');
const cfg = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));
(async () => {
  const browser = await puppeteer.launch({ executablePath: cfg.chrome, headless: 'new', args: ['--allow-file-access-from-files', '--hide-scrollbars'] });
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.goto('file://' + cfg.index, { waitUntil: 'load' });
  await page.waitForFunction(() => !!(window.__timelines && window.__timelines.main), { timeout: 15000, polling: 200 });
  await page.evaluate(() => document.fonts.ready);
  const frames = [];
  for (const t of cfg.times) {
    frames.push(await page.evaluate((t, sels) => {
      window.__timelines.main.seek(t, false);
      const live = (el) => {  // inside every ancestor clip's time window, displayed, and mostly opaque
        let op = 1;
        for (let e = el; e && e !== document.body; e = e.parentElement) {
          const st = e.dataset && e.dataset.start;
          if (st !== undefined && !(t >= +st && t < +st + +e.dataset.duration)) return 0;
          const cs = getComputedStyle(e);
          if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
          op *= +cs.opacity;
        }
        return op;
      };
      const textRect = (el) => {  // the union of the text's line boxes, not the (often full-width) container
        const r = document.createRange(); r.selectNodeContents(el);
        const rs = [...r.getClientRects()].filter(q => q.width > 1 && q.height > 1);
        if (!rs.length) return null;
        return [Math.min(...rs.map(q => q.left)), Math.min(...rs.map(q => q.top)), Math.max(...rs.map(q => q.right)), Math.max(...rs.map(q => q.bottom))];
      };
      const out = { t, blocks: [], imgs: [] };
      for (const [kind, sel, boxed] of sels) {
        for (const el of document.querySelectorAll(sel)) {
          const op = live(el);
          if (op < 0.6) continue;
          const b = el.getBoundingClientRect();
          const r = boxed ? [b.left, b.top, b.right, b.bottom] : textRect(el);
          if (!r || r[3] < 0 || r[1] > 1920) continue;
          const scene = el.closest('.scene');
          out.blocks.push({ kind, id: el.id || sel, scene: scene ? scene.id : 'captions', r: r.map(Math.round), band: kind === 'source band' ? [b.left, b.top, b.right, b.bottom].map(Math.round) : null });
        }
      }
      // shapes the layout must not distort (Duet Short 2026-10-21: a flex row squeezed the cta's round icon into an oval)
      out.shapes = [];
      for (const el of document.querySelectorAll('.ico')) {
        if (live(el) < 0.6) continue;
        const b = el.getBoundingClientRect(); const sc = el.closest('.scene');
        out.shapes.push({ kind: 'round icon', id: (el.closest('[id]') || {}).id || 'ico', scene: sc ? sc.id : 'captions', w: b.width, h: b.height });
      }
      for (const img of document.querySelectorAll('.scene img')) {
        if (img.closest('.rig') || live(img) < 0.6 || !img.naturalWidth) continue;
        if (['contain', 'cover', 'scale-down'].includes(getComputedStyle(img).objectFit)) continue;  // these keep the image's own shape
        const b = img.getBoundingClientRect(); const sc = img.closest('.scene');
        out.shapes.push({ kind: 'logo', id: img.getAttribute('src'), scene: sc ? sc.id : 'captions', w: b.width, h: b.height, nw: img.naturalWidth, nh: img.naturalHeight });
      }
      for (const el of document.querySelectorAll('.pcta, .chip, .card')) {
        if (live(el) < 0.6) continue;
        const sc = el.closest('.scene');
        if (el.scrollWidth > el.clientWidth + 2) out.shapes.push({ kind: 'spill', id: el.id || el.className, scene: sc ? sc.id : 'captions', w: el.scrollWidth, h: el.clientWidth });
      }
      // rows-form cards: name and score centred on the card, apart, and the name starting where the card's padding
      // (and the logo, when there is one) ends (Sid 2026-10-22, ai-security-race v1: "This never lines up properly")
      for (const row of document.querySelectorAll('.row')) {
        if (live(row) < 0.6) continue;
        const nm = row.querySelector('.nm'), sc = row.querySelector('.sc'), lg = row.querySelector('img');
        if (!nm || !sc) continue;
        const b = row.getBoundingClientRect(), n = textRect(nm), s = textRect(sc);
        if (!n || !s) continue;
        const k = b.width / row.offsetWidth || 1;  // the card may be mid-scale (focus, entry); compare in card units
        const scn = row.closest('.scene');
        out.shapes.push({ kind: 'row', id: row.id, scene: scn ? scn.id : 'captions', logo: !!lg,
          mid: (b.top + b.bottom) / 2, nmid: (n[1] + n[3]) / 2, smid: (s[1] + s[3]) / 2, gap: (s[0] - n[2]) / k, inset: (n[0] - b.left) / k, k });
      }
      for (const img of document.querySelectorAll('.rig img')) {
        if (live(img) < 0.6) continue;
        const b = img.getBoundingClientRect();
        out.imgs.push({ scene: img.closest('.scene').id, src: img.getAttribute('src'), r: [b.left, b.top, b.width, b.height] });
      }
      return out;
    }, t, cfg.selectors));
  }
  console.log(JSON.stringify(frames));
  await browser.close();
})().catch(e => { console.error(e); process.exit(2); });
"""

# [kind, selector, measure the element box (true) or its text (false)]
SELECTORS = [
    ["title", ".title", False], ["sub", ".sub", False], ["source line", ".srcline", False], ["kicker", ".rkick", False],
    ["row", ".row", True], ["page chip", ".pchip", True], ["chip", ".chip", True], ["source band", ".zband", True], ["source label", ".zsrc", True],
    ["cta", ".pcta", True], ["caption", "#cap .c", True], ["kick", ".kick", False], ["versus source", ".vsrc", False],
    ["credit", ".credit", False], ["date", ".hp .date", False], ["tag", ".hp .tag", True], ["headline", ".hp .h", False],
    ["bar row", ".brow", False], ["card", ".card", True], ["presenter tag", ".ptag", True],
    # picture forms (ed_forms.py, 2026-10-22)
    ["stat", ".pf-stat", True], ["pin", ".pf-pin", True], ["counter", ".pf-cnt", False], ["counter label", ".pf-cntlab", False],
    ["step", ".pf-step", True], ["icon label", ".pf-iglab", False], ["logo tile", ".pf-lt", True], ["squeeze ends", ".pf-squ .ends", False],
    ["squeeze words", ".pf-squ .big", False], ["lane", ".pf-lane .nm", False], ["finish", ".pf-finlab", True], ["check item", ".pf-ck", True],
]
PAIR_GAP = {frozenset({"title", "sub"}): 6}  # a header's title and its sub are one unit by design
OVERLAYS = {"page chip", "kicker", "cta", "chip", "source label"}  # source label: builds before 2026-10-13  # a half-covered page line under these is an error


def puppeteer_dir():
    hits = sorted(glob.glob(os.path.expanduser("~/.npm/_npx/*/node_modules/puppeteer-core")), key=os.path.getmtime)
    if not hits:
        sys.exit("puppeteer-core not found in the npx cache; run `npx --yes hyperframes@0.8.124 check` once to install it")
    return str(Path(hits[-1]).parent)


def page_lines(build, src, cache):
    img = (build / src).resolve()
    key = cache / (img.name + ".lines.json")
    if key.exists() and json.loads(key.read_text()).get("mtime") == img.stat().st_mtime:
        return json.loads(key.read_text())["lines"]
    py = next((str(p / ".venv/bin/python") for p in HERE.parents if (p / ".venv/bin/python").exists()), sys.executable)
    r = subprocess.run([py, str(HERE / "find_text_boxes.py"), str(img), "--all-lines"], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"OCR failed on {img}: {r.stderr[-400:]}")
    payload = json.loads(r.stdout)
    if payload.get("status") == "skipped_platform_unsupported":
        return []
    lines = payload["lines"]
    key.write_text(json.dumps({"mtime": img.stat().st_mtime, "lines": lines}))
    return lines


def inter(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes", type=Path); ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--step", type=float, default=0.2); ap.add_argument("--gap", type=float, default=24)
    a = ap.parse_args()
    cfg = json.loads(a.scenes.read_text()); total = float(cfg["total_s"])
    build = a.build.resolve(); cache = build / ".layout-cache"; cache.mkdir(exist_ok=True)
    times = [round(i * a.step, 3) for i in range(int(total / a.step))]
    with tempfile.TemporaryDirectory() as td:
        js, conf = Path(td) / "probe.js", Path(td) / "cfg.json"
        js.write_text(JS)
        conf.write_text(json.dumps({"chrome": CHROME, "index": str(build / "index.html"), "times": times, "selectors": SELECTORS}))
        r = subprocess.run(["node", str(js), str(conf)], capture_output=True, text=True, env={**os.environ, "NODE_PATH": puppeteer_dir()})
    if r.returncode:
        sys.exit(f"browser probe failed: {r.stderr[-800:]}")
    frames = json.loads(r.stdout)
    lines_for = {}
    hits = {}  # (rule, scene, a, b) -> [times]

    def hit(rule, scene, x, y, t, detail):
        hits.setdefault((rule, scene, x, y), {"times": [], "detail": detail})["times"].append(t)

    for f in frames:
        bs, t = f["blocks"], f["t"]
        for i, p in enumerate(bs):
            for q in bs[i + 1:]:
                if p["id"] == q["id"]:
                    continue
                if p["scene"] != q["scene"] and "captions" not in (p["scene"], q["scene"]):
                    continue  # two scenes overlap only during a cut
                ov = inter(p["r"], q["r"])
                hx = min(p["r"][2], q["r"][2]) - max(p["r"][0], q["r"][0])
                gap = max(q["r"][1] - p["r"][3], p["r"][1] - q["r"][3])
                need = PAIR_GAP.get(frozenset({p["kind"], q["kind"]}), a.gap)
                if ov > 0 or (hx > 0 and gap < need):
                    hit("crowded", p["scene"] if p["scene"] != "captions" else q["scene"], f'{p["kind"]} {p["id"]}', f'{q["kind"]} {q["id"]}', t,
                        "overlap" if ov > 0 else f"{gap:.0f} px apart (min {need:g})")
        for sh in f.get("shapes", []):
            w, h = sh.get("w", 0), sh.get("h", 0)
            if sh["kind"] == "round icon" and min(w, h) > 0 and abs(w - h) > 2:
                hit("squished", sh["scene"], "round icon", sh["id"], t, f"{w:.0f}x{h:.0f}, should be square")
            elif sh["kind"] == "logo" and min(w, h, sh["nw"], sh["nh"]) > 0 and abs((w / h) / (sh["nw"] / sh["nh"]) - 1) > 0.04:
                hit("squished", sh["scene"], "logo", sh["id"], t, f"shown {w:.0f}x{h:.0f}, file {sh['nw']}x{sh['nh']}")
            elif sh["kind"] == "row":
                want = 5 + 44 + (80 + 28 if sh["logo"] else 0)  # border + padding (+ logo + gap)
                off_n, off_s = abs(sh["nmid"] - sh["mid"]) / sh["k"], abs(sh["smid"] - sh["mid"]) / sh["k"]
                if off_n > 8 or off_s > 12:
                    hit("misaligned", sh["scene"], "row", sh["id"], t, f"name {off_n:.0f} px, score {off_s:.0f} px off the card's centre line")
                if sh["gap"] < 24:
                    hit("crowded", sh["scene"], "row name", sh["id"], t, f"name and score {sh['gap']:.0f} px apart (min 24)")
                if abs(sh["inset"] - want) > 6:
                    hit("misaligned", sh["scene"], "row name", sh["id"], t, f"name starts {sh['inset']:.0f} px in, should be {want}")
            elif sh["kind"] == "spill":
                hit("spills", sh["scene"], "box", sh["id"], t, f"content {w:.0f} px in a {h:.0f} px box")
        for im in f["imgs"]:
            if im["src"] not in lines_for:
                lines_for[im["src"]] = page_lines(build, im["src"], cache)
            x0, y0, w, _ = im["r"]; k = w / 1080
            for ln in lines_for[im["src"]]:
                lx, ly, lw, lh = ln["rect"]
                L = [x0 + lx * k, y0 + ly * k, x0 + (lx + lw) * k, y0 + (ly + lh) * k]
                if L[3] < 0 or L[1] > 1920:
                    continue
                area = (L[2] - L[0]) * (L[3] - L[1])
                for b in bs:
                    if b["scene"] not in (im["scene"], "captions"):
                        continue
                    cov = inter(L, b["r"]) / max(1, area)
                    if b["kind"] == "source band":
                        # the band is solid to y 276 then fades out by 380, so page lines scroll under it like a header;
                        # only a line sliced by the solid part's edge (it starts above 276 and still shows below 380) fails
                        solid = b["r"][1] + (b["r"][3] - b["r"][1]) * 276 / 380
                        if L[1] < solid < L[3] and L[3] > b["r"][3]:
                            hit("covers_page", im["scene"], "source band edge", ln["text"][:40], t, "line sliced by the band")
                    elif b["kind"] in OVERLAYS and cov > 0.12:
                        hit("covers_page", im["scene"], f'{b["kind"]} {b["id"]}', ln["text"][:40], t, f"covers {cov:.0%} of the line")
                    elif b["kind"] == "caption" and cov > 0.12:
                        hit("caption_on_page", im["scene"], "caption", ln["text"][:40], t, "info")

    step = a.step; issues = []
    for (rule, scene, x, y), v in hits.items():
        ts = sorted(v["times"]); runs, cur = [], [ts[0]]
        for u in ts[1:]:
            if u - cur[-1] <= step * 1.5:
                cur.append(u)
            else:
                runs.append(cur); cur = [u]
        runs.append(cur)
        held = [r for r in runs if len(r) >= 2]
        if held:
            issues.append({"rule": rule, "scene": scene, "a": x, "b": y, "detail": v["detail"], "from_s": held[0][0],
                           "held_s": round(sum(r[-1] - r[0] + step for r in held), 2),
                           "level": "info" if rule == "caption_on_page" else "error"})
    issues.sort(key=lambda i: (i["level"] != "error", i["from_s"]))
    errs = [i for i in issues if i["level"] == "error"]
    (build / "layout-check.json").write_text(json.dumps({"samples": len(frames), "step_s": step, "errors": len(errs), "issues": issues}, indent=1))
    for i in errs:
        print(f'FAIL {i["rule"]:12s} {i["scene"]:5s} at {i["from_s"]:6.2f}s for {i["held_s"]:5.2f}s  {i["a"]}  x  {i["b"]}  ({i["detail"]})')
    info = len(issues) - len(errs)
    print(f'{"PASS" if not errs else "FAIL"}: {len(frames)} frames, {len(errs)} errors, {info} caption-over-page notes -> {build / "layout-check.json"}')
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
