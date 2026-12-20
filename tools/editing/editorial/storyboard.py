#!/usr/bin/env python3
"""Storyboard a talking-head build before rendering: one true still per effect at rest, for Sid's notes.

    storyboard.py <scenes.json> --build <build dir> [--out <dir>] [--page]

For each effect in each talking-head scene, at its settle time (its word time or cue + 0.7 s), headless Chrome seeks
the built page and screenshots two transparent layers: the behind-the-head effects, then the front effects with the
captions. Each is composited in the real order over real frames: the take, the behind layer, the presenter cut-out
(decoded with its alpha), the front layer. That is what the render will show at that moment, in about a second a
still, with no HyperFrames render. Punch-ins are not applied to stills.

Writes <out>/NN-<kind>.jpg, <out>/storyboard.jpg (a contact sheet) and storyboard.json (time, kind, caption). With
--page, also <out>/storyboard.html on the review page kit (images inlined), ready to publish as an artifact so Sid
can comment per board before the full render. (Justyn's Reel Kit pattern: nothing renders until the storyboard is
approved, 2026-10-18 study.)
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
from tools.shared.paths import engine_root
from tools.shared import venv  # noqa: E402

venv.reexec_in_analysis_venv("PIL")
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from tools.editing.editorial.check_layout import CHROME, puppeteer_dir  # noqa: E402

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
  await page.addStyleTag({ content: 'html, body { background: transparent !important; } video { visibility: hidden !important; }' });
  for (const shot of cfg.shots) {
    for (const layer of ['behind', 'front']) {
      await page.evaluate((t, sid, layer) => {
        window.__timelines.main.seek(t, false);
        const show = layer === 'behind' ? [sid + '-bh'] : [sid + '-fr', 'capwrap'];
        for (const el of document.querySelectorAll('#root > *')) {
          el.style.visibility = show.includes(el.id) ? '' : 'hidden';
        }
      }, shot.t, shot.sid, layer);
      await page.screenshot({ path: shot[layer], omitBackground: true });
    }
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def last_cue(e):
    """The latest cue time anywhere in an effect (its own and its cards', files', rows' or items' "...at" fields)."""
    best = float(e.get("at", 0))
    for k, v in e.items():
        if k.endswith("at") and isinstance(v, (int, float)):
            best = max(best, float(v))
        elif isinstance(v, list):
            best = max([best] + [last_cue(x) for x in v if isinstance(x, dict)])
    return best


def frame(src, t, alpha=False):
    cmd = ["ffmpeg", "-v", "error"] + (["-c:v", "libvpx-vp9"] if alpha else []) + ["-ss", f"{max(0, t):.3f}", "-i", str(src),
           "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"]
    return Image.open(io.BytesIO(subprocess.run(cmd, capture_output=True, check=True).stdout)).convert("RGBA")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenes", type=Path)
    ap.add_argument("--build", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--page", action="store_true")
    a = ap.parse_args()
    cfg = json.loads(a.scenes.read_text())
    out = a.out or a.build.parent / "storyboard"
    out.mkdir(parents=True, exist_ok=True)
    caps = cfg.get("captions", [])
    shots, meta = [], []
    for si, s in enumerate(cfg["scenes"]):
        if s.get("form") != "talking-head":
            continue
        sid = f"s{si + 1}"
        for i, e in enumerate(s.get("effects", [])):
            # at rest = after the last piece lands (cards, files, rows and items carry their own cue times)
            nxt = next((float(x["at"]) for x in s["effects"][i + 1:] if x["kind"] != "index-panel"), s["end"])
            end = min(float(e.get("out", nxt - 0.05)), s["end"] - 0.05)
            t = min(max(float(e.get("word_at", e["at"])) + 0.7, last_cue(e) + 0.45), end - 0.12)
            line = next((c[1] for c in reversed(caps) if float(c[0]) <= t and c[1]), "")
            n = len(shots)
            shots.append({"t": t, "sid": sid, "behind": str((out / f".{n}-b.png").resolve()), "front": str((out / f".{n}-f.png").resolve())})
            meta.append({"n": n, "t": round(t, 2), "kind": e["kind"], "caption": line, "scene": s, "file": f"{n:02d}-{e['kind']}.jpg"})
    if not shots:
        sys.exit("no talking-head effects to storyboard")
    with tempfile.TemporaryDirectory() as tmp:
        js, conf = Path(tmp) / "sb.js", Path(tmp) / "sb.json"
        js.write_text(JS)
        conf.write_text(json.dumps({"chrome": CHROME, "index": str((a.build / "index.html").resolve()), "shots": shots}))
        r = subprocess.run(["node", str(js), str(conf)], capture_output=True, text=True, env={**os.environ, "NODE_PATH": puppeteer_dir()})
        if r.returncode:
            sys.exit(r.stderr[-2000:])
    stills = []
    for shot, m in zip(shots, meta):
        s = m.pop("scene")
        local = shot["t"] - s["start"]
        img = frame(a.build / s["video"]["src"], local).resize((1080, 1920))
        img.alpha_composite(Image.open(shot["behind"]).convert("RGBA"))
        if s.get("cutout"):
            img.alpha_composite(frame(a.build / s["cutout"]["src"], local, alpha=True).resize((1080, 1920)))
        img.alpha_composite(Image.open(shot["front"]).convert("RGBA"))
        img = img.convert("RGB").resize((540, 960))
        img.save(out / m["file"], quality=86)
        stills.append(img)
        for f in (shot["behind"], shot["front"]):
            Path(f).unlink(missing_ok=True)
    cols, w, h = 5, 270, 480
    sheet = Image.new("RGB", (cols * w, -(-len(stills) // cols) * (h + 28)), "black")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 17)
    except OSError:
        font = ImageFont.load_default()
    for k, (im, m) in enumerate(zip(stills, meta)):
        x, y = (k % cols) * w, (k // cols) * (h + 28)
        sheet.paste(im.resize((w, h)), (x, y + 28))
        d.text((x + 6, y + 5), f"{k + 1:02d} {m['kind']} {m['t']:.1f}s", fill="white", font=font)
    sheet.save(out / "storyboard.jpg", quality=85)
    (out / "storyboard.json").write_text(json.dumps(meta, indent=1))
    if a.page:
        cards = "".join(
            f'<figure class="card"><img alt="board {m["n"] + 1}" src="data:image/jpeg;base64,{base64.b64encode((out / m["file"]).read_bytes()).decode()}" />'
            f'<figcaption><b>{m["n"] + 1:02d} · {m["kind"]}</b> at {m["t"]:.1f} s<br/><span>“{m["caption"]}”</span></figcaption></figure>'
            for m in meta)
        page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1" />'
                f'<title>Storyboard</title><style>/* @kit */\n.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 16px; }}\n'
                f'.card img {{ width: 100%; height: auto; display: block; border-radius: 10px; }}\n.card figcaption {{ margin-top: 8px; font-size: 14px; line-height: 1.4; }}\n</style></head>'
                f'<body><main class="page"><h1>Storyboard</h1><p>One still per effect at rest. Comment on a board before the full render.</p>'
                f'<section class="grid">{cards}</section></main></body></html>')
        src = out / "storyboard.src.html"
        src.write_text(page)
        subprocess.run([sys.executable, "-m", "tools.review.review_page", "build", str(src), "--out", str(out / "storyboard.html")], check=True, env={**os.environ, "PYTHONPATH": str(engine_root())})
    print(json.dumps({"boards": len(stills), "sheet": str(out / "storyboard.jpg"), "page": str(out / "storyboard.html") if a.page else None}))


if __name__ == "__main__":
    main()
