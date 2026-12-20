#!/usr/bin/env python3
"""Compare our talking-head effects with the reference creator's, frame by frame: what learning an effect means.

    effect_fidelity.py <spec.json> --out <dir> [--page]

The 2026-10-19 lesson: the effects library was built from one still per effect and a written description, never
from how the reference moves, and Sid judged the result "not... learned properly". This measures the motion.

spec.json:
  {"ref_video": "<his reel>", "ours_dir": "<talking-head-test/previews>",
   "effects": [{"id": "04", "name": "Prompt bar", "ref": [t0, t1], "kind": "prompt-bar", "cue": 1.0,
                "gaps": ["..."], "status": "..."}]}
  ref    his window in ref_video: from just before the effect's cue to the next effect (seconds)
  kind   our kind; its preview is <ours_dir>/<kind>/<kind>.mp4 with the effect cued at `cue` (effect_preview.py),
         or "preview": a path to another preview mp4 (the twin test bed, a serif variant)

For each effect it writes <out>/<id>.jpg: his frames on the top row and ours on the bottom, at the same offsets
after each cue (0, .1, .2, .3, .45, .6, .8, 1.0, 1.5 s), and measures from the per-frame motion (mean absolute
difference between frames, 270 px grey): onset (first frame clearly above the resting motion), peak, and settle
(first frame after the peak back within a quarter of the way from rest to peak). Our hold is the preview's own.
The whole-frame motion numbers are rough (his face, hands and cuts move too), so they stay in <out>/fidelity.json
and the page shows the frames and the written gaps; --page also writes <out>/fidelity.html on the review page kit (images
inlined, ready to publish). Local and free; numpy from the analysis venv.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import base64
import html
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(engine_root() / "studio-plugin/lib"))
from tools.shared import venv  # noqa: E402

venv.reexec_in_analysis_venv("numpy")
import numpy as np  # noqa: E402

OFFSETS = (0, 0.1, 0.2, 0.3, 0.45, 0.6, 0.8, 1.0, 1.5)
FPS = 30
W = 270


def gray_frames(video, t0, t1):
    """Grey frames at 30 fps between t0 and t1, 270 px wide."""
    h = int(W * 16 / 9)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t0):.3f}", "-to", f"{t1:.3f}", "-i", str(video),
                          "-vf", f"fps={FPS},scale={W}:{h},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // (W * h)
    return np.frombuffer(raw[: n * W * h], np.uint8).reshape(n, h, W).astype(np.float32)


def motion(frames):
    """Mean absolute change per frame (0-255), the first frame repeated so the curve lines up with the frames."""
    if len(frames) < 2:
        return np.zeros(len(frames))
    d = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    return np.concatenate([[d[0]], d])


def timing(curve, rest=None):
    """Onset, peak and settle (seconds from the window start) of the biggest motion in the curve."""
    if not len(curve):
        return {}
    rest = float(np.percentile(curve, 20) if rest is None else rest)
    pk = int(np.argmax(curve))
    span = max(1e-6, curve[pk] - rest)
    onset = next((i for i in range(pk + 1) if curve[i] > rest + 0.25 * span), pk)
    settle = next((i for i in range(pk, len(curve) - 2) if all(curve[i + k] <= rest + 0.25 * span for k in range(3))), None)
    r = lambda i: None if i is None else round(i / FPS, 2)  # noqa: E731
    return {"onset_s": r(onset), "peak_s": r(pk), "settle_s": r(settle),
            "entrance_s": None if settle is None else round((settle - onset) / FPS, 2),
            "peak_motion": round(float(curve[pk]), 1), "rest_motion": round(rest, 1)}


def strip(rows, out):
    """rows: [(video, cue, end)] -> one jpg, a row per video, a frame per offset (grey after the window ends)."""
    ins, filt, k = [], [], 0
    for r, (video, cue, end) in enumerate(rows):
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                   capture_output=True, text=True).stdout or 0)
        for c, off in enumerate(OFFSETS):
            t = min(cue + off, dur - 0.1)  # past the end of the video: its last frame (shown darkened)
            ins += ["-ss", f"{t:.3f}", "-i", str(video)]
            dim = "" if end is None or t <= end else ",colorchannelmixer=.3:.3:.3:0:.3:.3:.3:0:.3:.3:.3"
            filt.append(f"[{k}:v]trim=end_frame=1,scale=216:384{dim}[v{k}]")
            k += 1
    lay = "|".join(f"{c * 216}_{r * 384}" for r in range(len(rows)) for c in range(len(OFFSETS)))
    fc = ";".join(filt) + ";" + "".join(f"[v{i}]" for i in range(k)) + f"xstack=inputs={k}:layout={lay}[o]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", fc, "-map", "[o]", "-frames:v", "1",
                    "-q:v", "4", str(out)], check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--page", action="store_true")
    a = ap.parse_args()
    spec = json.loads(a.spec.read_text())
    root = a.spec.parent
    ref = (root / spec["ref_video"]).resolve() if not Path(spec["ref_video"]).is_absolute() else Path(spec["ref_video"])
    ours_dir = (root / spec["ours_dir"]).resolve() if not Path(spec["ours_dir"]).is_absolute() else Path(spec["ours_dir"])
    a.out.mkdir(parents=True, exist_ok=True)
    results = []
    for e in spec["effects"]:
        t0, t1 = e["ref"]
        his = timing(motion(gray_frames(ref, t0, t1)))
        row = {"id": e["id"], "name": e["name"], "kind": e.get("kind"), "his_window_s": round(t1 - t0, 2), "his": his,
               "gaps": e.get("gaps", []), "status": e.get("status", "")}
        rows = [(ref, t0, t1)]
        # a row may point at its own preview (another test bed, a named variant): "preview": "<path to mp4>"
        # relative to the spec, like ref_video and ours_dir (a bare relative path was read from the shell's folder)
        prev = (root / e["preview"]).resolve() if e.get("preview") else ours_dir / str(e.get("kind")) / f"{e.get('kind')}.mp4"
        if e.get("kind") and prev.exists():
            cue = float(e.get("cue", 1.0))
            pre = gray_frames(prev, cue - 0.6, cue)
            rest = float(np.percentile(motion(pre), 50)) if len(pre) > 2 else None
            ours = timing(motion(gray_frames(prev, cue, cue + 2.5)), rest)
            row["ours"] = ours
            rows.append((prev, cue, None))
        else:
            row["ours"] = None
        strip(rows, a.out / f"{e['id']}.jpg")
        results.append(row)
        print(json.dumps({k: row[k] for k in ("id", "name", "his", "ours")}), flush=True)
    (a.out / "fidelity.json").write_text(json.dumps(results, indent=1))
    if a.page:
        page(results, a.out, spec.get("title", "Effect fidelity"), spec.get("lede", ""), spec.get("findings", []))


def page(results, out, title, lede, findings=()):
    def fmt(m, k):
        return "–" if not m or m.get(k) is None else f"{m[k]:.2f} s"
    cards = []
    for r in results:
        img = base64.b64encode((out / f"{r['id']}.jpg").read_bytes()).decode()
        gaps = "".join(f"<li>{html.escape(g)}</li>" for g in r["gaps"]) or "<li>not reviewed yet</li>"
        ours = r["ours"]
        cards.append(f"""<section class="card">
  <div class="card-head"><span class="catno">{html.escape(r['id'])}</span><h2>{html.escape(r['name'])}</h2>
    <span class="tag">{html.escape(r['kind'] or 'not built')}</span><span class="status">{html.escape(r['status'])}</span></div>
  <img class="fx" alt="" src="data:image/jpeg;base64,{img}" />
  <p class="meta">Top row: his. Bottom row: ours. Same moments after each cue: {', '.join(f'{o:g}' for o in OFFSETS)} s.
    Darkened frames are past his window (the next effect).</p>
  <ul class="list">{gaps}</ul>
</section>""")
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8" /><meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{html.escape(title)}</title>
<style>/* @kit */
.fx {{ display: block; width: 100%; height: auto; border-radius: var(--r-sm); margin: 12px 0; }}
.nums {{ border-collapse: collapse; font-family: var(--f-mono); font-size: var(--t-sm); margin: 8px 0 12px; }}
.nums th, .nums td {{ padding: 4px 14px 4px 0; text-align: left; color: var(--quiet); }}
.nums td:first-child {{ color: var(--ink); }}
.card h2 {{ font-family: var(--f-title); font-size: var(--t-lg); margin: 0 10px; }}
</style></head>
<body><main class="page"><header class="kit-head"><p class="eyebrow">Talking-head effects</p><h1>{html.escape(title)}</h1>
<p class="lede">{html.escape(lede)}</p></header>
{('<section class="card"><h2>What is different overall</h2><ul class="list">' + ''.join(f'<li>{html.escape(f)}</li>' for f in findings) + '</ul></section>') if findings else ''}
<div class="stack">{''.join(cards)}</div></main></body></html>"""
    src = out / "fidelity.src.html"
    src.write_text(doc)
    subprocess.run([sys.executable, "-m", "tools.review.review_page", "build", str(src),
                    "--out", str(out / "fidelity.html")], check=True,
                   env={**os.environ, "PYTHONPATH": str(engine_root())})


if __name__ == "__main__":
    main()
