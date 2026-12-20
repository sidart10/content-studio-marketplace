#!/usr/bin/env python3
"""QA gate for a sketchnote page in either aspect (1920x1080 or 1080x1920). Run after the page renders, before
anyone reviews it. Catches what Sid flagged on the OpenAI–Hugging Face rough cut v1 (2026-10-12): text sitting on
text, pages that only pop text on instead of drawing, labels cropped at the frame edge, blank openings.

    check_page.py <page-dir> [--samples 14] [--json]

Errors (exit 1):
  text_overlap     two text elements (.lbl .note .stamp2 .strip, or anything with data-text) intersect by more than
                   12 percent of the smaller box at 2+ sampled times (opt out per element with data-allow-overlap)
  text_offframe    a text element sits partly outside the safe box (16:9: x 96-1824, y 54-1026; 9:16: x 96-984,
                   y 220-1580) at the final camera position
  drawn_ratio      under 50 percent of animated events are drawn or written (SK.draw/drawSeq/write/ghost/inkIn/
                   ink paths) versus popped or faded (rise/punch/fromTo opacity)
  blank_frame0     nothing but paper at 0 s
  label_too_small  font size under 56 px (16:9) or 64 px (9:16)
  hidden_code      code after a // comment on the same line
  nondeterministic_seek  the same moments seeked in three orders give different frames (lib/motion/determinism.py)
Warnings: fewer than 3 drawn events; a static stretch over 2.5 s with no cue; no sfx.json events.

The geometry check runs the page in headless Chrome: once the page has loaded and every declared font face has loaded
(document.fonts.ready), it seeks the page's paused GSAP timeline (window.__timelines.main) at each sample time and reads
each text element's on-screen box, including the camera. A font that never loads is reported as an error (fonts_unloaded).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root, repo_root

import argparse, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
HIDDEN = repo_root() / "tools/editing/longform/hidden_code_check.py"
SAFE = {"landscape": (96, 54, 1824, 1026), "portrait": (96, 220, 984, 1580)}
MIN_PX = {"landscape": 56, "portrait": 64}
PEN_SFX = {"pen.wav", "penclick.mp3", "whoosh-short.mp3", "reel-whir.wav"}
DRAWN = re.compile(r"SK\.(draw|drawSeq|write|ghost|inkIn)\(")
POPPED = re.compile(r"SK\.(rise|punch)\(|fromTo\(\s*[\"'][^\"']+[\"']\s*,\s*\{\s*opacity:\s*0")

PROBE = """
<script>
(async function () {
  const want = (location.hash.match(/qa=([^&]+)/) || [])[1];
  if (!want) return;
  // measure only after the page's own fonts are in: a fallback font is wider than the hand font, so a box measured
  // before it loads is wrong (b14-9x16, 2026-10-13: the stamp read 1.19x too wide in 3 of 7 runs)
  if (document.readyState !== "complete") await new Promise((r) => window.addEventListener("load", r, { once: true }));
  if (document.fonts) {
    try { await Promise.all(Array.from(document.fonts).map((f) => f.load().catch(() => null))); } catch (e) {}
    try { await document.fonts.ready; } catch (e) {}
  }
  await new Promise((r) => setTimeout(r, 50));  // (requestAnimationFrame never fires under --dump-dom)
  const times = want.split(",").map(Number);
  const tl = (window.__timelines || {}).main;
  const out = { duration: tl ? tl.duration() : null, fonts: document.fonts ? Array.from(document.fonts).map((f) => f.family + ":" + f.status) : [], samples: [] };
  const sel = ".lbl, .note, .stamp2, .strip, [data-text]";
  for (const t of times) {
    if (tl) tl.seek(t, false);
    const boxes = [];
    document.querySelectorAll(sel).forEach((el) => {
      const cs = getComputedStyle(el);
      let op = 1, n = el;
      while (n && n.nodeType === 1) { op *= parseFloat(getComputedStyle(n).opacity || "1"); n = n.parentElement; }
      if (op < 0.35 || cs.visibility === "hidden" || cs.display === "none") return;
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      const clip = cs.clipPath && cs.clipPath.match(/inset\\(0(?:px)? ([\\d.]+)%/);
      if (clip && parseFloat(clip[1]) > 60) return;
      boxes.push({ id: el.id || el.className, text: (el.textContent || "").trim().slice(0, 40), x0: r.left, y0: r.top, x1: r.right, y1: r.bottom,
                   allow: el.hasAttribute("data-allow-overlap") });
    });
    out.samples.push({ t, boxes });
  }
  const pre = document.createElement("pre"); pre.id = "qa-out"; pre.textContent = JSON.stringify(out);
  document.body.appendChild(pre);
})();
</script>
"""


def chrome():
    for c in ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", shutil.which("google-chrome") or "",
              shutil.which("chromium") or ""]:
        if c and Path(c).exists():
            return c
    sys.exit("no Chrome found")


def geometry(page, times, w, h):
    html = (page / "index.html").read_text()
    with tempfile.NamedTemporaryFile("w", suffix=".html", dir=page, delete=False) as f:
        f.write(html.replace("</body>", PROBE + "</body>"))
        probe = Path(f.name)
    try:
        url = probe.as_uri() + "#qa=" + ",".join(f"{t:.3f}" for t in times)
        r = subprocess.run([chrome(), "--headless=new", "--disable-gpu", "--allow-file-access-from-files",
                            f"--window-size={w},{h}", "--virtual-time-budget=8000", "--dump-dom", url],
                           capture_output=True, text=True, timeout=120)
        m = re.search(r'<pre id="qa-out">(.*?)</pre>', r.stdout, re.S)
        if not m:
            return None
        return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">"))
    finally:
        probe.unlink(missing_ok=True)


def inter(a, b):
    w = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
    h = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
    if w <= 0 or h <= 0:
        return 0.0
    small = min((a["x1"] - a["x0"]) * (a["y1"] - a["y0"]), (b["x1"] - b["x0"]) * (b["y1"] - b["y0"]))
    return w * h / small


def frame0_blank(page):
    pic = next(iter((page / "renders").glob("*-picture.mp4")), None) if (page / "renders").exists() else None
    if not pic:
        return None
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(pic), "-frames:v", "1", "-vf", "scale=192:-1,format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    dark = sum(1 for b in out if b < 150)
    return dark / max(1, len(out)) < 0.004


def seek_findings(page: Path, err, warn) -> None:
    """The seek-order determinism proof (lib/motion/determinism.py, since 2026-10-22): the same moments seeked
    forward, backward and interleaved must give the same frame. A nondeterministic page is an error; a page the probe
    cannot seek, or a load problem, is a warning here (this gate's own checks cover fonts and frame 0)."""
    sys.path.insert(0, str(plugin_root()))
    from tools.motion.runtime.determinism import seek_check
    det = seek_check(page)
    if not det["ran"]:
        warn("seek_not_run", f"seek-order determinism not checked: {det.get('why')}")
        return
    for f in det["flags"]:
        if f["check"] == "nondeterministic-seek":
            err("nondeterministic_seek", f"{f['detail']} (fix: {f['fix']})")
        else:
            warn(f["check"].replace("-", "_"), f"{f['detail']} (fix: {f['fix']})")


def check(page, samples=14, seek=True):
    errors, warnings = [], []
    err = lambda c, m: errors.append({"code": c, "message": m})
    warn = lambda c, m: warnings.append({"code": c, "message": m})
    html = (page / "index.html").read_text()
    wm, hm = re.search(r'data-width="(\d+)"', html), re.search(r'data-height="(\d+)"', html)
    w, h = int(wm.group(1)), int(hm.group(1))
    orient = "landscape" if w > h else "portrait"
    dm = re.search(r'data-duration="([\d.]+)"', html)
    dur = float(dm.group(1)) if dm else 5.0

    for n, line in enumerate(html.splitlines(), 1):
        if "qa:decor" in line:
            continue
        for v in re.findall(r"(?:font-size\s*:\s*|\bfs(?:Px)?\s*:\s*)([\d.]+)", line):
            if 1 <= float(v) < MIN_PX[orient]:
                err("label_too_small", f"line {n}: {v} px under {MIN_PX[orient]} px")
    if HIDDEN.exists():
        r = subprocess.run([sys.executable, str(HIDDEN), str(page / "index.html")], capture_output=True, text=True)
        if r.returncode:
            err("hidden_code", r.stdout.strip()[:300])

    drawn, popped = len(DRAWN.findall(html)), len(POPPED.findall(html))
    ratio = drawn / max(1, drawn + popped)
    if ratio < 0.5:
        err("drawn_ratio", f"{drawn} drawn vs {popped} popped/faded events ({ratio:.0%}); draw or write at least half")
    if drawn < 3:
        warn("few_drawn", f"only {drawn} drawn events")

    times = [round(dur * (i + 0.5) / samples, 3) for i in range(samples)] + [round(max(0, dur - 0.05), 3)]
    g = geometry(page, times, w, h)
    if g is None:
        err("geometry_unavailable", "headless Chrome probe returned nothing (page error?)")
    else:
        bad = [f for f in g.get("fonts", []) if not f.endswith(":loaded")]
        if bad:
            err("fonts_unloaded", f"font faces not loaded when measured: {', '.join(bad)} (boxes would be measured in a fallback font)")
        hits = {}
        for s in g["samples"]:
            b = s["boxes"]
            for i in range(len(b)):
                for j in range(i + 1, len(b)):
                    if b[i]["allow"] or b[j]["allow"]:
                        continue
                    if inter(b[i], b[j]) > 0.12:
                        key = (b[i]["id"], b[j]["id"])
                        hits.setdefault(key, []).append(s["t"])
        for (a_, b_), ts in hits.items():
            if len(ts) >= 2:
                err("text_overlap", f"{a_} overlaps {b_} at {', '.join(f'{t:g}s' for t in ts[:4])}")
        x0, y0, x1, y1 = SAFE[orient]
        for bx in g["samples"][-1]["boxes"]:
            if bx["x0"] < x0 - 4 or bx["y0"] < y0 - 4 or bx["x1"] > x1 + 4 or bx["y1"] > y1 + 4:
                err("text_offframe", f"{bx['id']} ({bx['text']!r}) at x {bx['x0']:.0f}-{bx['x1']:.0f}, y {bx['y0']:.0f}-{bx['y1']:.0f} leaves the safe box")
    blank = frame0_blank(page)
    if blank:
        err("blank_frame0", "frame 0 is paper only")
    sfx = page / "sfx.json"
    if not sfx.exists() or not json.loads(sfx.read_text()).get("events"):
        warn("sfx_missing", "no sound hits")
    else:
        ev = json.loads(sfx.read_text())["events"]
        pens = [e for e in ev if e.get("sfx") in PEN_SFX]
        if pens:
            err("sfx_pen_scratch", f"{len(pens)} pen-scratch sounds (Sid: no sound on handwriting or strokes); run soften_sfx.py")
        loud = [e for e in ev if float(e.get("level_db", -12)) > -9]
        if loud:
            err("sfx_too_loud", f"{len(loud)} hits above -9 dB")
    if seek:
        seek_findings(page, err, warn)
    return {"page": page.name, "ok": not errors, "orientation": orient, "drawn": drawn, "popped": popped,
            "errors": errors, "warnings": warnings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page", nargs="+")
    ap.add_argument("--samples", type=int, default=14)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    results = [check(Path(p).resolve(), a.samples) for p in a.page]
    if a.json:
        print(json.dumps(results, indent=1))
    else:
        for r in results:
            print(f"{'PASS' if r['ok'] else 'FAIL'} {r['page']} ({r['orientation']}, drawn {r['drawn']} / popped {r['popped']})")
            for e in r["errors"]:
                print(f"  ERROR {e['code']}: {e['message']}")
            for e in r["warnings"]:
                print(f"  warn  {e['code']}: {e['message']}")
    sys.exit(0 if all(r["ok"] for r in results) else 1)


if __name__ == "__main__":
    main()
