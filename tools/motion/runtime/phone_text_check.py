#!/usr/bin/env python3
"""Does every on-screen copy string read on a phone? OCR at phone width, hold time and WCAG contrast, per string.

    phone_text_check.py <spec.json> [--render path.mp4] [--every 0.25] [--out report.json] [--no-dom] [--fast]
    phone_text_check.py --self-test

Sid, 2026-11-14: "make sure if we show text on screen it is proeprlyshown and it is clear for the user"
(collage-recipe.md, "Text on screen reads at first glance"). Only the spec's `copy[]` strings are checked; real-page
body text is texture and exempt.

For each copy string:
- When it is on screen. The build's text boxes come from the probe's DOM pass (lib/motion/probe.py measure() on
  <spec dir>/build/index.html: every data-role element's text, opacity and glyph ink box at each sample time). Without
  a build, or with --no-dom, the frames alone are searched.
- Reads at phone width. The render is sampled every --every seconds; each frame is downscaled to 390 px wide (a phone
  at arm's length) and read with Apple Vision OCR, the same local call as research-creator-content's
  edit_forensics.py vision_text (accurate level, no language correction; --fast uses the fast level, a stricter
  reader). A string reads in a frame when a run of OCR words matches it with a ratio of at least 0.85 (case and
  punctuation ignored). With DOM boxes the words must sit inside the element's box, so the same word in a page's body
  text does not count.
- Held long enough. The longest unbroken run of reading frames must last 1.0 s plus 0.3 s a word.
- Contrast. In the full-resolution frames of that run, the glyph box is split into ink and local background (Otsu on
  WCAG relative luminance). Ink is the cluster's median; background is the background cluster's percentile nearest the
  ink (20th or 80th), so grain, dust and tape texture that drift toward the ink count against it. The worst frame
  (flicker included) must reach 4.5:1, or 3:1 when the glyph height is 60 px or more.

PASS needs all three. Writes JSON (default <spec dir>/checks/phone-text-<time>.json) and prints a short table. Exit 1
on any FAIL, 2 on a usage or tool error. numpy, Pillow and pyobjc (Vision) live in the workspace .venv.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared import vision


import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from difflib import SequenceMatcher
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(engine_root()))
    if sys.platform == "darwin":
        try:
            from tools.shared.venv import reexec_in_workspace_venv
            reexec_in_workspace_venv("Vision")
        except (FileNotFoundError, OSError):
            pass

import numpy as np
from PIL import Image

PHONE_W = 390
MATCH = 0.85
HOLD_BASE, HOLD_PER_WORD = 1.0, 0.3
CONTRAST_SMALL, CONTRAST_LARGE, LARGE_PX = 4.5, 3.0, 60
DOM_VIS = 0.6


# ---------------------------------------------------------------- text helpers

def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z]+", " ", s.lower())).strip()


def words(s: str) -> int:
    return max(1, len(norm(s).split()))


def ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, norm(a), norm(b)).ratio()


# ---------------------------------------------------------------- OCR (Apple Vision, local)

def _vision_boxes(result: vision.VisionResult) -> list[dict]:
    return [
        {
            "text": item["text"],
            "conf": round(float(item["confidence"]), 2),
            "x": item["x"],
            "y": item["y"],
            "w": item["w"],
            "h": item["h"],
        }
        for item in result.items
    ]


def vision_text(path, accurate=True):
    """Text boxes in an image, normalised 0-1 with a top-left origin, via tools.shared.vision."""
    res = vision.ocr_text_boxes(Path(path), accurate=accurate)
    if res.status == "skipped_platform_unsupported":
        return None
    if res.status != "ok":
        raise RuntimeError(res.reason or f"OCR failed on {path}")
    return _vision_boxes(res)


def find_string(target, boxes, region=None):
    """Best (ratio, box_px_norm) for target among runs of OCR words in reading order. region: normalised
    [x0, y0, x1, y1]; only boxes whose centre is inside it count."""
    if region:
        x0, y0, x1, y1 = region
        boxes = [b for b in boxes if x0 <= b["x"] + b["w"] / 2 <= x1 and y0 <= b["y"] + b["h"] / 2 <= y1]
    if not boxes:
        return 0.0, None
    # reading order: group boxes into lines by vertical centre (boxes in one paragraph differ in height, so
    # round(y / h) put wrapped lines out of order; board v3, 2026-11-14), then left to right within a line
    lines = []
    for b in sorted(boxes, key=lambda b: b["y"] + b["h"] / 2):
        c = b["y"] + b["h"] / 2
        if lines and abs(c - lines[-1][0]) < 0.5 * min(b["h"], lines[-1][1]):
            lines[-1][2].append(b)
        else:
            lines.append([c, b["h"], [b]])
    boxes = [b for _, _, L in lines for b in sorted(L, key=lambda b: b["x"])]
    toks = []  # (word, box index)
    for i, b in enumerate(boxes):
        toks += [(w, i) for w in norm(b["text"]).split()]
    n = len(norm(target).split())
    best = (0.0, None)
    for size in {max(1, n - 1), n, n + 1}:
        for s in range(0, max(1, len(toks) - size + 1)):
            win = toks[s:s + size]
            if not win:
                continue
            r = ratio(target, " ".join(w for w, _ in win))
            if r > best[0]:
                idx = {i for _, i in win}
                bx = [boxes[i] for i in idx]
                box = [min(b["x"] for b in bx), min(b["y"] for b in bx),
                       max(b["x"] + b["w"] for b in bx), max(b["y"] + b["h"] for b in bx)]
                best = (r, box)
    return best


# ---------------------------------------------------------------- contrast (WCAG)

def rel_lum(rgb):
    c = rgb.astype(np.float64) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]


def otsu(v):
    hist, edges = np.histogram(v, bins=128, range=(float(v.min()), float(v.max()) + 1e-9))
    p = hist / max(1, hist.sum())
    mids = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(p)
    m0 = np.cumsum(p * mids)
    mt = m0[-1]
    w1 = 1 - w0
    with np.errstate(divide="ignore", invalid="ignore"):
        var = (mt * w0 - m0) ** 2 / (w0 * w1)
    var[~np.isfinite(var)] = 0
    return mids[int(np.argmax(var))]


def contrast_in(frame, box):
    """WCAG contrast of the text ink against its local background inside box [x0, y0, x1, y1] (pixels)."""
    H, W = frame.shape[:2]
    x0, y0, x1, y1 = box
    pad = 0.15 * (y1 - y0)
    x0, y0 = max(0, int(x0 - pad)), max(0, int(y0 - pad))
    x1, y1 = min(W, int(x1 + pad)), min(H, int(y1 + pad))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    L = rel_lum(frame[y0:y1, x0:x1, :3]).ravel()
    if L.max() - L.min() < 1e-4:
        return {"ratio": 1.0, "ink": float(L.mean()), "bg": float(L.mean())}
    th = otsu(L)
    lo, hi = L[L <= th], L[L > th]
    if not len(lo) or not len(hi):
        return {"ratio": 1.0, "ink": float(L.mean()), "bg": float(L.mean())}
    dark_ink = len(lo) <= len(hi)  # ink is the smaller cluster
    ink, bg = (lo, hi) if dark_ink else (hi, lo)
    li = float(np.median(ink))
    lb = float(np.percentile(bg, 20 if dark_ink else 80))  # the background's pixels nearest the ink
    hi_l, lo_l = max(li, lb), min(li, lb)
    return {"ratio": round((hi_l + 0.05) / (lo_l + 0.05), 2), "ink": round(li, 4), "bg": round(lb, 4),
            "ink_is": "dark" if dark_ink else "light"}


# ---------------------------------------------------------------- inputs

def find_render(spec_path: Path, spec: dict):
    d = spec_path.parent
    for q in ("delivery", "looks", "draft"):
        cands = [d / r["path"] for r in (spec.get("outputs") or {}).get("renders") or []
                 if r.get("quality") == q and (d / r["path"]).exists()]
        if not cands:
            cands = sorted((d / "renders").glob(f"*{q}*.mp4"), key=lambda p: p.stat().st_mtime)
        if cands:
            return cands[-1]
    return None


def video_info(path: Path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", str(path)],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    s = j["streams"][0]
    return int(s["width"]), int(s["height"]), float(j["format"]["duration"])


def extract_frames(video: Path, every: float, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf", f"fps=1/{every}",
                    "-start_number", "0", str(out / "f%05d.png")], check=True)
    return sorted(out.glob("f*.png"))


def dom_tracks(build: Path, W, H, every):
    """{element index: {"text", "role", "id", "samples": [(t, op, box, ink_px)]}} from the probe's DOM pass."""
    from tools.motion.runtime import probe as P
    raw = P.measure(build, W, H, every, [], [], [])
    tracks = {}
    for s in raw.get("samples") or []:
        for m in s.get("roles") or []:
            if not m.get("text"):
                continue
            tr = tracks.setdefault(m["i"], {"text": m["text"], "role": m.get("role"), "id": m.get("id"), "samples": []})
            tr["samples"].append((s["t"], m.get("op", 0), P.text_box(m), m.get("ink")))
    return tracks


# ---------------------------------------------------------------- the check

def check(spec_path: Path, render=None, every=0.25, use_dom=True, accurate=True, out=None, quiet=False):
    spec_path = Path(spec_path).resolve()
    spec = json.loads(spec_path.read_text())
    copy = [c for c in spec.get("copy") or [] if (c.get("text") or "").strip()]
    # text-regions.json beside the spec: {"<copy text>": {"region": [x0, y0, x1, y1] (0-1 of the frame), "window": [t0, t1]}}
    # for printed lines inside a page image, which have no DOM element of their own
    rp = spec_path.parent / "text-regions.json"
    regions = json.loads(rp.read_text()) if rp.is_file() else {}
    render = Path(render).resolve() if render else find_render(spec_path, spec)
    if not render or not render.exists():
        raise SystemExit(f"no render found for {spec_path} (pass --render)")
    W, H, dur = video_info(render)
    cw = (spec.get("canvas") or {}).get("w") or W
    ch = (spec.get("canvas") or {}).get("h") or H
    sx, sy = W / cw, H / ch  # canvas px -> render px

    tracks, dom_note = {}, "no build/index.html: frames searched without DOM boxes"
    build = spec_path.parent / "build"
    if use_dom and (build / "index.html").exists():
        try:
            tracks = dom_tracks(build, cw, ch, every)
            dom_note = f"DOM text boxes from probe.measure on {build}"
        except Exception as e:  # noqa: BLE001 - fall back to frames alone
            dom_note = f"probe DOM pass failed ({str(e)[:160]}); frames searched without DOM boxes"
    elif not use_dom:
        dom_note = "--no-dom: frames searched without DOM boxes"

    def dom_for(text):
        best = None
        for tr in tracks.values():
            r = ratio(text, tr["text"])
            if r >= MATCH and (not best or r > best[0]):
                best = (r, tr)
        return best[1] if best else None

    def dom_at(tr, t):
        if not tr:
            return None
        s = min(tr["samples"], key=lambda x: abs(x[0] - t))
        return s if abs(s[0] - t) <= every * 0.6 else None

    with tempfile.TemporaryDirectory() as td:
        frames = extract_frames(render, every, Path(td) / "full")
        times = [round(i * every, 3) for i in range(len(frames))]
        ocr = []
        skipped_reason = None
        for f in frames:
            im = Image.open(f).convert("RGB")
            small = im.resize((PHONE_W, round(im.height * PHONE_W / im.width)), Image.LANCZOS)
            sp = f.with_name(f.stem + "-phone.png")
            small.save(sp)
            res = vision.ocr_text_boxes(sp, accurate=accurate)
            if res.status == "skipped_platform_unsupported":
                skipped_reason = res.reason
                break
            if res.status != "ok":
                raise RuntimeError(res.reason or f"OCR failed on {sp}")
            ocr.append(_vision_boxes(res))

        if skipped_reason is not None:
            report = {
                "schema": "phone-text-check.v1",
                "spec": str(spec_path),
                "render": str(render),
                "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "every_s": every,
                "phone_w": PHONE_W,
                "ocr": "skipped_platform_unsupported",
                "status": "skipped_platform_unsupported",
                "skipped": True,
                "reason": skipped_reason,
                "timing": dom_note,
                "passed": False,
                "strings": [],
            }
            if out is None:
                out = spec_path.parent / "checks" / f"phone-text-{time.strftime('%Y%m%dT%H%M%S')}.json"
            if out:
                Path(out).parent.mkdir(parents=True, exist_ok=True)
                Path(out).write_text(json.dumps(report, indent=1))
                report["out"] = str(out)
            if not quiet:
                print(f"phone_text_check: SKIPPED ({skipped_reason})")
            return report

        results = []
        for c in copy:
            text = c["text"]
            tr = dom_for(text)
            need = round(HOLD_BASE + HOLD_PER_WORD * words(text), 2)
            reads = []  # (frame index, ratio, box px in render)
            best_seen = 0.0
            fixed = regions.get(text)  # printed lines (text in a page image) have no DOM element
            for k, t in enumerate(times):
                region, dbox, ink = None, None, None
                if tr is None and fixed:
                    w0, w1 = fixed.get("window", [0, 1e9])
                    if not (w0 <= t <= w1):
                        continue
                    region = fixed["region"]
                d = dom_at(tr, t)
                if tr is not None:
                    if not d or d[1] < DOM_VIS:
                        continue
                    b = d[2]
                    dbox = [b[0] * sx, b[1] * sy, b[2] * sx, b[3] * sy]
                    ink = d[3]
                    gx, gy = 0.4 * (b[3] - b[1]), 0.6 * (b[3] - b[1])
                    region = [(b[0] - gx) / cw, (b[1] - gy) / ch, (b[2] + gx) / cw, (b[3] + gy) / ch]
                r, box = find_string(text, ocr[k], region)
                best_seen = max(best_seen, r)
                if r >= MATCH:
                    obox = [box[0] * W, box[1] * H, box[2] * W, box[3] * H]
                    reads.append((k, r, dbox or obox, ink))
            # longest unbroken run of reading frames
            runs, cur = [], []
            for x in reads:
                if cur and x[0] != cur[-1][0] + 1:
                    runs.append(cur)
                    cur = []
                cur.append(x)
            if cur:
                runs.append(cur)
            run = max(runs, key=len) if runs else []
            held = round(min(len(run) * every, dur - times[run[0][0]]) if run else 0.0, 2)
            first = times[reads[0][0]] if reads else None
            # contrast over the held run, full resolution, worst frame
            cons, glyph = [], []
            for k, _r, box, ink in run:
                fr = np.asarray(Image.open(frames[k]).convert("RGB"))
                cr = contrast_in(fr, box)
                if cr:
                    cons.append(cr["ratio"])
                glyph.append(ink * sy if ink else box[3] - box[1])
            gh = round(float(np.median(glyph)), 1) if glyph else None
            floor = CONTRAST_LARGE if gh and gh >= LARGE_PX else CONTRAST_SMALL
            cmin = round(min(cons), 2) if cons else None
            cmed = round(float(np.median(cons)), 2) if cons else None
            why = []
            if not reads:
                why.append(f"never reads at {PHONE_W} px (best OCR match {best_seen:.2f} < {MATCH})")
            else:
                if held < need:
                    why.append(f"readable {held:.2f} s < {need:.2f} s")
                if cmin is not None and cmin < floor:
                    why.append(f"contrast {cmin}:1 < {floor}:1 (glyph {gh} px)")
            results.append({"role": c.get("role"), "text": text, "dom": (tr or {}).get("id") or (tr and tr.get("role")),
                            "first_read_s": first, "readable_s": held, "need_s": need,
                            "best_match": round(best_seen, 2), "glyph_px": gh,
                            "contrast_min": cmin, "contrast_median": cmed, "contrast_floor": floor,
                            "pass": not why, "why": why})

    report = {"schema": "phone-text-check.v1", "spec": str(spec_path), "render": str(render),
              "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "every_s": every, "phone_w": PHONE_W,
              "ocr": "Apple Vision " + ("accurate" if accurate else "fast"), "status": "ok", "skipped": False,
              "timing": dom_note, "passed": all(r["pass"] for r in results), "strings": results}
    if out is None:
        out = spec_path.parent / "checks" / f"phone-text-{time.strftime('%Y%m%dT%H%M%S')}.json"
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(report, indent=1))
        report["out"] = str(out)
    if not quiet:
        print_table(report)
    return report


def print_table(rep):
    print(f"phone_text_check: {Path(rep['render']).name}  ({rep['ocr']}, {rep['phone_w']} px, every {rep['every_s']} s)")
    print(f"  timing: {rep['timing']}")
    print(f"  {'':4} {'string':42} {'first':>6} {'held':>6} {'need':>5} {'glyph':>6} {'contrast':>9}")
    for r in rep["strings"]:
        first = f"{r['first_read_s']:.2f}" if r["first_read_s"] is not None else "-"
        con = f"{r['contrast_min']}:1" if r["contrast_min"] is not None else "-"
        gl = f"{r['glyph_px']:.0f}" if r["glyph_px"] else "-"
        print(f"  {'PASS' if r['pass'] else 'FAIL':4} {r['text'][:42]:42} {first:>6} {r['readable_s']:>6.2f} "
              f"{r['need_s']:>5.2f} {gl:>6} {con:>9}")
        for w in r["why"]:
            print(f"       - {w}")
    print(f"  {'PASSED' if rep['passed'] else 'FAILED'}" + (f"  -> {rep['out']}" if rep.get("out") else ""))


# ---------------------------------------------------------------- self-test

def self_test():
    from PIL import ImageDraw, ImageFont
    font_path = Path(__file__).resolve().parent / "fonts" / "AtkinsonHyperlegible-Bold.ttf"
    rng = np.random.default_rng(7)
    W, H, fps, dur = 1080, 1920, 10, 4.0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        fdir = td / "src"
        fdir.mkdir()
        big = ImageFont.truetype(str(font_path), 120)
        tiny = ImageFont.truetype(str(font_path), 20)
        for i in range(int(dur * fps)):
            t = i / fps
            base = np.full((H, W, 3), 214, np.float32) + rng.normal(0, 6, (H, W, 1))  # grey paper with grain
            im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
            d = ImageDraw.Draw(im)
            d.text((120, 500), "READ THIS", font=big, fill=(20, 20, 20))       # big, dark: reads
            d.text((120, 1100), "faint small note here", font=tiny, fill=(196, 196, 196))  # tiny, low contrast
            d.text((120, 1400), "GREY ON GREY", font=big, fill=(150, 150, 150))  # reads, contrast about 2:1
            if 1.0 <= t < 1.5:
                d.text((120, 800), "BLINK", font=big, fill=(20, 20, 20))       # reads, but only 0.5 s
            im.save(fdir / f"{i:04d}.png")
        mp4 = td / "renders" / "selftest--delivery.mp4"
        mp4.parent.mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(fdir / "%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(mp4)], check=True)
        spec = {"id": "selftest", "canvas": {"w": W, "h": H, "fps": fps},
                "copy": [{"role": "label", "text": "READ THIS"},
                         {"role": "caption", "text": "faint small note here"},
                         {"role": "label", "text": "BLINK"},
                         {"role": "label", "text": "GREY ON GREY"}]}
        sp = td / "spec.json"
        sp.write_text(json.dumps(spec))
        rep = check(sp, render=mp4, every=0.25, out=td / "report.json")
        got = {r["text"]: r["pass"] for r in rep["strings"]}
        want = {"READ THIS": True, "faint small note here": False, "BLINK": False, "GREY ON GREY": False}
        ok = got == want
        print(f"self-test {'PASS' if ok else 'FAIL'}: got {got}, want {want}")
        return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--render", help="mp4 to check (default: the spec's newest delivery, else looks, else draft render)")
    ap.add_argument("--every", type=float, default=0.25, help="sample step in seconds (default 0.25)")
    ap.add_argument("--out", help="report path (default <spec dir>/checks/phone-text-<time>.json)")
    ap.add_argument("--no-dom", action="store_true", help="skip the probe's DOM boxes; search whole frames")
    ap.add_argument("--fast", action="store_true", help="Vision fast level (a stricter reader)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.spec:
        ap.error("spec.json is required")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print(f"{tool} not found", file=sys.stderr)
            return 2
    rep = check(Path(a.spec), a.render, a.every, not a.no_dom, not a.fast, a.out)
    if rep.get("status") == "skipped_platform_unsupported":
        return 0
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
