#!/usr/bin/env python3
"""Colour-theory check for a thumbnail: does it carry a complementary pair?

Usage:
  colour_pairs.py <image> [<image> ...] [--json out.json]

Method (design-video-thumbnail/references/colour-theory.md):
  - "Colour pixels" are those with HSV saturation >= 0.30 and value >= 0.22.
    Near-black, near-white and grey pixels carry no hue and are left out.
  - Hues go into 12 bins of 30 degrees centred on red, orange, yellow, ... pink.
    Skin sits in orange, so a face counts as an orange.
  - The main colour is the strongest bin plus its two neighbours (a 90-degree arc).
    The partner is any colour 120 to 180 degrees away from it (bins main+4 .. main+8),
    the "a third to half the wheel apart" spacing of the reel's examples (orange/green,
    red/blue, pink/blue, yellow/blue). The partner's name is its strongest bin.
  - Reported: colour share (colour pixels / all pixels), main and opposite shares
    (of all pixels), the pair's names, and colourfulness (Hasler and Suesstrunk).

Status (warn only; calibration in ../references/check-thresholds.md):
  pass  the partner range holds >= 2% of the frame (a second colour exists)
  warn  under 2%: one colour family on neutrals, nothing to pop against.
  Colour share alone is not judged: Brendan Jowett's white-studio outliers win
  with 4-20% colour, as long as a second hue is there.
"""
import argparse
import json
import sys

import numpy as np
from PIL import Image

NAMES = ["red", "orange", "yellow", "lime", "green", "teal", "cyan", "azure", "blue", "violet", "magenta", "pink"]
SAT_MIN, VAL_MIN = 0.30, 0.22
OPPOSITE_MIN = 0.02


def measure(path):
    img = Image.open(path).convert("RGB")
    img.thumbnail((640, 640))
    rgb = np.asarray(img).astype(float)
    hsv = np.asarray(img.convert("HSV")).astype(float)
    # +15 so each 30-degree bin is centred on its name (red = 345-15, orange = 15-45, which holds skin)
    h, s, v = (hsv[..., 0] * 360 / 255 + 15) % 360, hsv[..., 1] / 255, hsv[..., 2] / 255
    total = h.size
    colour = (s >= SAT_MIN) & (v >= VAL_MIN)
    # weight by saturation so a strong orange counts more than a dusty one
    w = (s * colour).ravel()
    bins = np.histogram(h.ravel(), bins=12, range=(0, 360), weights=w)[0]
    counts = np.histogram(h[colour], bins=12, range=(0, 360))[0]
    arc = lambda i: [(i - 1) % 12, i, (i + 1) % 12]  # noqa: E731
    main = int(np.argmax([bins[arc(i)].sum() for i in range(12)]))
    far = [(main + k) % 12 for k in range(4, 9)]
    opp = max(far, key=lambda i: counts[i])
    main_share = counts[arc(main)].sum() / total
    opp_share = counts[far].sum() / total
    # colourfulness (Hasler & Suesstrunk 2003); ~15 dull, ~33 moderate, ~45+ colourful at this scale
    rg = rgb[..., 0] - rgb[..., 1]
    yb = 0.5 * (rgb[..., 0] + rgb[..., 1]) - rgb[..., 2]
    cf = float(np.hypot(rg.std(), yb.std()) + 0.3 * np.hypot(rg.mean(), yb.mean()))
    share = float(colour.mean())
    ok = opp_share >= OPPOSITE_MIN
    if ok:
        msg = f"{NAMES[main]} against {NAMES[opp]}: {main_share:.0%} / {opp_share:.0%} of the frame"
    else:
        msg = (f"no second colour: {NAMES[main]} ({main_share:.0%}) on neutrals, {opp_share:.1%} in the partner range "
               f"({NAMES[(main + 4) % 12]} to {NAMES[(main + 8) % 12]}). Put a partner colour on the background, "
               "hero object or light (references/colour-theory.md).")
    return {"image": path, "status": "pass" if ok else "warn", "message": msg,
            "colour_share": round(share, 3), "main": NAMES[main], "opposite": NAMES[opp],
            "main_share": round(float(main_share), 3), "opposite_share": round(float(opp_share), 3),
            "colourfulness": round(cf, 1)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("images", nargs="+")
    ap.add_argument("--json")
    a = ap.parse_args()
    out = [measure(p) for p in a.images]
    for r in out:
        print(f"{r['status'].upper():5} colour={r['colour_share']:.2f} cf={r['colourfulness']:5.1f}  {r['image']}\n      {r['message']}")
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
