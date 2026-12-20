#!/usr/bin/env python3
"""Check the grade on a render against what the camera recorded: skin colour, saturation and brightness on Sid's face.

    grade_check.py --render REVIEW.mp4 --source CAMERA.mp4 [--source CAMERA2.mov] [--frames 40] [--out DIR]

Why: on the memory video the first look made Sid "so bright and yellow, it looks weird" (v15c): skin R:G went from 1.27 to
about 1.4 and chroma up ~30%, and nobody measured it before he watched. This samples frames from the ungraded camera files
(the reference: his skin as recorded) and from the render, finds the face with Apple Vision, and compares the median skin
patch (centre of the face box, away from beard and hair): R:G ratio, chroma (YCbCr distance from grey), hue angle and luma.
Frames without a face (sketch pages) are skipped. Flags: skin warmer/yellower (R:G +5% or hue +6 deg) or more saturated
(chroma +15%) = block; brighter or darker by 15% = review. Writes <out>/grade-check.json and prints a summary.
Run with the workspace Python (.venv/bin/python): needs numpy, Pillow and pyobjc (Vision).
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
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np


sys.path.insert(0, str(engine_root()))
from tools.shared.media import ffprobe_duration as duration  # noqa: E402


def face_box(png: str):
    res = vision.detect_faces(Path(png), landmarks=False)
    if res.status != "ok" or not res.items:
        return None
    bb = res.items[0]["vision_bbox"]
    return bb[0], bb[1], bb[2], bb[3]


def skin_stats(path: str, n: int, skip_end_s: float = 0.0) -> list[dict]:
    from PIL import Image
    D = duration(path); out = []
    with tempfile.TemporaryDirectory() as d:
        for i, t in enumerate(np.linspace(3, max(4, D - 3 - skip_end_s), n)):
            f = f"{d}/f{i:03d}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1", "-vf", "scale=960:-2", f], check=True)
            fb = face_box(f)
            if not fb or fb[2] < 0.06: continue
            im = np.asarray(Image.open(f).convert("RGB")).astype(np.float32); H, W, _ = im.shape
            x, y, w, h = fb
            # skin patch: cheeks and forehead band, the middle 50% width and 30-60% height of the face box (beard is lower)
            x0, x1 = int((x + 0.25 * w) * W), int((x + 0.75 * w) * W)
            y0, y1 = int((1 - y - 0.70 * h) * H), int((1 - y - 0.40 * h) * H)
            p = im[max(0, y0):y1, max(0, x0):x1].reshape(-1, 3)
            if len(p) < 50: continue
            r, g, b = np.median(p, axis=0)
            Y = 0.299 * r + 0.587 * g + 0.114 * b; cb = -0.1687 * r - 0.3313 * g + 0.5 * b; cr = 0.5 * r - 0.4187 * g - 0.0813 * b
            out.append(dict(t=round(float(t), 1), rg=float(r / max(g, 1)), chroma=float(np.hypot(cb, cr)), hue=float(np.degrees(np.arctan2(cr, cb))), luma=float(Y)))
    return out


def summary(rows: list[dict]) -> dict:
    return {k: round(float(np.median([r[k] for r in rows])), 3) for k in ("rg", "chroma", "hue", "luma")} | dict(frames=len(rows))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--render", required=True); ap.add_argument("--source", action="append", required=True)
    ap.add_argument("--frames", type=int, default=40); ap.add_argument("--out")
    a = ap.parse_args()
    ref = [r for s in a.source for r in skin_stats(s, a.frames)]; got = skin_stats(a.render, a.frames * 2)
    if not ref or not got: print(json.dumps(dict(error="no faces found", ref=len(ref), render=len(got)))); return 2
    R, G = summary(ref), summary(got); flags = []
    if G["rg"] / R["rg"] - 1 > 0.05 or G["hue"] - R["hue"] > 6:
        flags.append(dict(check="skin-warm", severity="block", what=f"skin is warmer/yellower than recorded: R:G {R['rg']:.2f} -> {G['rg']:.2f}, hue {R['hue']:.0f} -> {G['hue']:.0f} deg"))
    if G["chroma"] / R["chroma"] - 1 > 0.15:
        flags.append(dict(check="skin-saturated", severity="block", what=f"skin is {G['chroma'] / R['chroma'] - 1:+.0%} more saturated than recorded (chroma {R['chroma']:.1f} -> {G['chroma']:.1f})"))
    if abs(G["luma"] / R["luma"] - 1) > 0.15:
        flags.append(dict(check="skin-brightness", severity="review", what=f"face is {G['luma'] / R['luma'] - 1:+.0%} brighter than recorded (luma {R['luma']:.0f} -> {G['luma']:.0f})"))
    res = dict(reference=R, render=G, flags=flags)
    if a.out:
        Path(a.out).mkdir(parents=True, exist_ok=True); json.dump(res | dict(ref_frames=ref, render_frames=got), open(Path(a.out) / "grade-check.json", "w"), indent=1)
    print(json.dumps(res))
    return 1 if any(f["severity"] == "block" for f in flags) else 0


if __name__ == "__main__":
    sys.exit(main())
