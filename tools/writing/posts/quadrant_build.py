#!/usr/bin/env python3
"""Build a quadrant-chart post (the 2x2 scatter format) from a researched topic folder, then render it in the house look.
The make-quadrant-chart skill owns the method; this does the mechanical part the same way every time:
rank both measures (so the lines cross at the centre and the four quadrants are equal), pick the items that fit with
clear air (label under its own icon, never moved), write the render spec and a pick report, and render.

  python3 -m tools.writing.posts.quadrant_build <topic dir> [--render] [--palette gold|mono]
  python3 -m tools.writing.posts.quadrant_build --self-test

<topic dir>/topic.json:
  {"title": "How cooked is\\nyour job?", "dek": "{n} US jobs, each ranked among about 780 · pay × ...",
   "handle": "@creator", "byline": "Creator Name",
   "x": {"low": "← Less of the work AI helps with", "high": "More of the work AI helps with →", "invert"?: false},
   "y": {"low": "↓ Lower pay", "high": "↑ Higher pay", "invert"?: false},
   "corners"?: {"tl", "tr", "bl", "br"},         # optional; leave out when they only repeat the axis words
   "wash"?: "right", "icons"?: "split",          # house look: grey icons, the wash side tinted gold; "none" for flags and logos
   "sources": ["Across: ...", "Up: ..."],         # one short line each; joined into the footer
   "alt"?: "...", "page"?: [2048, 1700], "sizes"?: {"icon": 64, "label": 24, "axis": 26, "corner": 22},
   "pick"?: {"target": 40, "cap": 11, "first": 12, "min_gap": 150, "line_clear": 4}}
<topic dir>/items.csv   one row per candidate, MOST RECOGNISABLE FIRST (the order is the pick priority):
  label, icon (an emoji) or image (a logo/face file, path relative to the topic dir), x_value, y_value,
  x_source, y_source (the URL or dataset row each value came from; required), note (optional),
  must (optional "yes": a headline item the post is about, placed before everything else; keep it to a handful)
<topic dir>/population.csv  optional: x_value, y_value for the whole reference set (all 785 jobs, all models on a
  leaderboard). Items are ranked among it; without it, items are ranked among themselves.

Writes quadrant.json (render_explainer spec), picks.csv (every candidate: both ranks, picked or why not) and, with
--render, renders/<palette>/onepager/png/onepager-01.png. Exit 1 on missing sources, values or a failed fit check.
"""
from __future__ import annotations

import csv
import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tools.writing.posts import render_explainer as rx  # noqa: E402
from tools.shared.workspace_layout import creator_profile  # noqa: E402


def _default_handle() -> str:
    profile = creator_profile()
    return str((profile.get("handles") or {}).get("x") or profile.get("handle") or profile.get("brand_name") or "")


def _default_byline() -> str:
    return rx.default_byline()

XD, YD = (-3, 103), (-8, 108)          # rank domains, symmetric about 50 so the cross is the centre
SIZES = {"icon": 64, "label": 24, "axis": 26, "corner": 22}
PICK = {"target": 40, "cap": 11, "first": 12, "min_gap": 150, "line_clear": 4, "pad": 16}


def mid_rank(vals: list[float], v: float) -> float:
    lo = sum(1 for u in vals if u < v)
    eq = sum(1 for u in vals if u == v)
    return 100 * (lo + eq / 2) / len(vals)


def _num(s: str) -> float | None:
    s = (s or "").replace(",", "").replace("$", "").replace("%", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def load(topic_dir: Path) -> tuple[dict, list[dict], list[str]]:
    topic = json.loads((topic_dir / "topic.json").read_text(encoding="utf-8"))
    rows = list(csv.DictReader((topic_dir / "items.csv").open(encoding="utf-8")))
    errs, items = [], []
    for i, r in enumerate(rows, 2):
        lab = (r.get("label") or "").strip()
        x, y = _num(r.get("x_value", "")), _num(r.get("y_value", ""))
        if not lab:
            continue
        if x is None or y is None:
            errs.append(f"items.csv line {i} ({lab}): x_value and y_value must be numbers")
            continue
        if not (r.get("x_source") or "").strip() or not (r.get("y_source") or "").strip():
            errs.append(f"items.csv line {i} ({lab}): every value needs its source (x_source, y_source)")
            continue
        img = (r.get("image") or "").strip()
        if img:
            img = str((topic_dir / img).resolve()) if not Path(img).is_absolute() else img
            if not Path(img).is_file():
                errs.append(f"items.csv line {i} ({lab}): image not found: {img}")
        if not img and not (r.get("icon") or "").strip():
            errs.append(f"items.csv line {i} ({lab}): needs an icon (emoji) or an image")
        items.append({"label": lab, "icon": (r.get("icon") or "").strip(), "image": img, "xv": x, "yv": y,
                      "must": (r.get("must") or "").strip().lower() in ("yes", "y", "1", "true"),
                      "x_source": r["x_source"].strip(), "y_source": r["y_source"].strip(), "note": (r.get("note") or "").strip()})
    icons = [p["icon"] for p in items if p["icon"]]
    dup = sorted({i for i in icons if icons.count(i) > 1})
    if dup:
        errs.append(f"the same icon on two items reads as one thing: {' '.join(dup)}")
    return topic, items, errs


def rank(topic: dict, items: list[dict], topic_dir: Path) -> dict:
    pop = topic_dir / "population.csv"
    if pop.exists():
        prow = list(csv.DictReader(pop.open(encoding="utf-8")))
        xs = [v for v in (_num(r.get("x_value", "")) for r in prow) if v is not None]
        ys = [v for v in (_num(r.get("y_value", "")) for r in prow) if v is not None]
    else:
        xs, ys = [p["xv"] for p in items], [p["yv"] for p in items]
    for p in items:
        p["x"] = round(mid_rank(xs, p["xv"]), 1)
        p["y"] = round(mid_rank(ys, p["yv"]), 1)
        if topic["x"].get("invert"):
            p["x"] = round(100 - p["x"], 1)
        if topic["y"].get("invert"):
            p["y"] = round(100 - p["y"], 1)
    med = lambda v: sorted(v)[len(v) // 2] if len(v) % 2 else sum(sorted(v)[len(v) // 2 - 1:len(v) // 2 + 1]) / 2
    return {"n_x": len(xs), "n_y": len(ys), "median_x": med(xs), "median_y": med(ys), "ranked_among": "population" if pop.exists() else "items"}


def spec_for(topic: dict, points: list[dict]) -> dict:
    sizes = {**SIZES, **(topic.get("sizes") or {})}
    mod = {"type": "quadrant", "carousel": False, "labels": "under", "axis_weight": 500, "label_weight": 400,
           "wash": topic.get("wash", "right"), "icons": topic.get("icons", "split"), "sizes": sizes,
           "x": {"min": XD[0], "max": XD[1], "cross": 50, "low": topic["x"]["low"], "high": topic["x"]["high"]},
           "y": {"min": YD[0], "max": YD[1], "cross": 50, "high": topic["y"]["high"], "low": topic["y"]["low"]},
           "points": [{k: v for k, v in (("label", p["label"]), ("icon", p["icon"]), ("image", p["image"]),
                                          ("x", p["x"]), ("y", p["y"])) if v != ""} for p in points]}
    if topic.get("wrap"):
        mod["wrap"] = topic["wrap"]
    if topic.get("corners"):
        mod["corners"] = topic["corners"]
    n = len(points)
    spec = {"layout": "chart", "page": topic.get("page", [2048, 1700]), "title": topic["title"],
            "dek": topic.get("dek", "").replace("{n}", str(n)), "handle": topic.get("handle") or _default_handle(),
            "byline": topic.get("byline") or _default_byline(), "modules": [mod], "sources": topic.get("sources", [])}
    if topic.get("alt"):
        spec["alt"] = {"onepager": topic["alt"].replace("{n}", str(n))}
    return spec


def pick(topic: dict, items: list[dict]) -> list[dict]:
    """Choose the items whose icon-and-label blocks have clear air: the best-known first, then fill the gaps with the
    candidate that blocks the fewest others, then swap a filler out when that lets two or more in."""
    cfg = {**PICK, **(topic.get("pick") or {})}
    sizes = {**SIZES, **(topic.get("sizes") or {})}
    isz, fs, es, pad = sizes["icon"], sizes["label"], sizes["axis"], cfg["pad"]
    page = rx.onepager(spec_for(topic, []))
    page = page if isinstance(page, str) else "".join(page)
    g = json.loads(html.unescape(re.search(r'data-plot="([^"]+)"', page).group(1)))
    x0, x1, y0, y1, cx, cy = g["x0"], g["x1"], g["y0"], g["y1"], g["ax"], g["ay"]
    sx = lambda v: x0 + isz / 2 + (x1 - x0 - isz) * (v - XD[0]) / (XD[1] - XD[0])
    sy = lambda v: y1 - isz / 2 - (y1 - y0 - isz) * (v - YD[0]) / (YD[1] - YD[0])
    wrap = topic.get("wrap", 14)

    def block(p):
        X, Y = sx(p["x"]), sy(p["y"])
        L = rx._lines(p["label"], wrap)
        w = max(isz, max(len(s) for s in L) * fs * .56)
        return (X - w / 2, Y - isz / 2, X + w / 2, Y + isz / 2 + fs * 1.0 + (len(L) - 1) * fs * 1.12 + fs * .3), X, Y
    lw, rw = len(topic["x"]["low"]) * es * .56, len(topic["x"]["high"]) * es * .56
    reserved = [(x0, cy - 14 - es, x0 + lw, cy - 6), (x1 - rw, cy - 14 - es, x1, cy - 6)]
    quad = lambda p: ("t" if p["y"] > 50 else "b") + ("r" if p["x"] > 50 else "l")
    ok = []
    for p in items:
        p.pop("why", None)
        if abs(p["x"] - 50) < cfg["line_clear"] or abs(p["y"] - 50) < cfg["line_clear"]:
            p["why"] = "sits on a centre line"
            continue
        (l, t, r, b), X, Y = block(p)
        if l < x0 or r > x1 or t < y0 or b > y1:
            p["why"] = "label runs off the plot"
            continue
        if (X < cx and r > cx - 10) or (X > cx and l < cx + 10) or (Y < cy and b > cy - 10) or (Y > cy and t < cy + 10):
            p["why"] = "label crosses a centre line"
            continue
        if any(l < R + pad and r > L - pad and t < B + pad and b > T - pad for L, T, R, B in reserved):
            p["why"] = "under an axis label"
            continue
        p.update(_X=X, _Y=Y, _b=(l, t, r, b))
        ok.append(p)

    def clash(p, s):
        a, b = p["_b"], s["_b"]
        return (math.hypot(s["_X"] - p["_X"], s["_Y"] - p["_Y"]) < cfg["min_gap"]
                or (a[0] < b[2] + pad and a[2] > b[0] - pad and a[1] < b[3] + pad and a[3] > b[1] - pad))
    sel, count = [], {}

    def fits(p):
        return len(sel) < cfg["target"] and count.get(quad(p), 0) < cfg["cap"] and not any(clash(p, s) for s in sel)

    def take(p):
        sel.append(p)
        count[quad(p)] = count.get(quad(p), 0) + 1
    musts = [p for p in ok if p["must"]]
    for p in musts:                                  # the headline items the post is about go in first, whatever the order
        if fits(p):
            take(p)
        else:
            p["why"] = "must-have, but crowds another must-have: " + ", ".join(s["label"] for s in sel if clash(p, s))
    tier = [p for p in ok if not p["must"]]
    for p in tier[:cfg["first"]]:
        if fits(p):
            take(p)
    rest = tier[cfg["first"]:]

    def fill():
        while True:
            free = [p for p in rest if p not in sel and fits(p)]
            if not free:
                return
            take(min(free, key=lambda p: (sum(1 for o in free if o is not p and clash(p, o)), rest.index(p))))
    fill()
    improved = True
    while improved:
        improved = False
        for s_ in [p for p in sel if p in rest]:
            before = list(sel)
            sel.remove(s_)
            count[quad(s_)] -= 1
            fill()
            if len(sel) > len(before):
                improved = True
                break
            sel[:] = before
            count.clear()
            for p in sel:
                count[quad(p)] = count.get(quad(p), 0) + 1
    for p in ok:
        if p not in sel and not p.get("why"):
            near = [s["label"] for s in sel if clash(p, s)]
            p["why"] = ("crowds " + ", ".join(near)) if near else ("target reached" if len(sel) >= cfg["target"] else "quadrant full")
    order = {id(p): i for i, p in enumerate(items)}
    return sorted(sel, key=lambda p: order[id(p)])


def build(topic_dir: Path, render: bool = False, palette: str = "gold") -> dict:
    topic, items, errs = load(topic_dir)
    if errs:
        return {"ok": False, "errors": errs}
    stats = rank(topic, items, topic_dir)
    sel = pick(topic, items)
    spec = spec_for(topic, sel)
    (topic_dir / "quadrant.json").write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    with (topic_dir / "picks.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["label", "x_value", "x_rank", "y_value", "y_rank", "picked", "why_not", "x_source", "y_source"])
        for p in items:
            w.writerow([p["label"], p["xv"], p["x"], p["yv"], p["y"], "yes" if p in sel else "", p.get("why", ""), p["x_source"], p["y_source"]])
    quads = {q: sum(1 for p in sel if (("t" if p["y"] > 50 else "b") + ("r" if p["x"] > 50 else "l")) == q) for q in ("tl", "tr", "bl", "br")}
    warn = [f"quadrant {q} has only {n} items; find more well-known candidates that land there" for q, n in quads.items() if n < 5]
    out = {"ok": True, "picked": len(sel), "candidates": len(items), "per_quadrant": quads, "warnings": warn, **stats}
    if render:
        r = subprocess.run([sys.executable, "-m", "tools.writing.posts.render_explainer", str(topic_dir / "quadrant.json"),
                            "--out", str(topic_dir / "renders" / palette), "--as", "onepager", "--palette", palette],
                           capture_output=True, text=True)
        info = json.loads((topic_dir / "renders" / palette / "render.json").read_text()) if (topic_dir / "renders" / palette / "render.json").exists() else {}
        out["render"] = str(topic_dir / "renders" / palette / "onepager/png/onepager-01.png")
        out["fit_problems"] = info.get("fit_problems", r.stderr[-400:] if r.returncode else [])
        out["ok"] = r.returncode == 0 and not out["fit_problems"]
    return out


def self_test() -> int:
    import random
    import tempfile
    random.seed(7)
    emoji = [chr(c) for c in range(0x1F400, 0x1F43F)]
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "topic.json").write_text(json.dumps({"title": "Test\nchart", "dek": "{n} things", "x": {"low": "← less", "high": "more →"},
                                                  "y": {"low": "↓ low", "high": "↑ high"}, "sources": ["made-up test data"]}))
        with (d / "items.csv").open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["label", "icon", "x_value", "y_value", "x_source", "y_source"])
            for i, e in enumerate(emoji[:60]):
                w.writerow([f"Thing {i}", e, random.random(), random.random() * 100, "test", "test"])
        res = build(d, render=True)
        spec = json.loads((d / "quadrant.json").read_text())
        pts = spec["modules"][0]["points"]
        bad = d / "bad"
        bad.mkdir()
        (bad / "topic.json").write_text((d / "topic.json").read_text())
        (bad / "items.csv").write_text("label,icon,x_value,y_value,x_source,y_source\nA,🐶,1,2,,\n")
        caught = build(bad)
        ok = (res["ok"] and 20 <= len(pts) <= 40 and all(abs(p["x"] - 50) >= 4 and abs(p["y"] - 50) >= 4 for p in pts)
              and not caught["ok"])
        print(json.dumps({"passed": ok, "picked": res.get("picked"), "per_quadrant": res.get("per_quadrant"),
                          "fit": res.get("fit_problems"), "missing_source_caught": caught.get("errors")}, ensure_ascii=False))
    return 0 if ok else 1


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("topic_dir", nargs="?")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--palette", default="gold")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.topic_dir:
        ap.error("topic_dir is required")
    res = build(Path(a.topic_dir), a.render, a.palette)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
