#!/usr/bin/env python3
"""Preview the Instagram profile grid after a posting queue goes out.

Lays out each Short's cover (<slug>/<slug>--cover.png) newest-first, the way the profile shows it: 3 columns of
3:4 tiles cropped from the centre of the 9:16 cover. Current posts can follow underneath (download their
thumbnails to <shorts>/_grid/existing-1.jpg, -2, ... in profile order). Use it to check that titles survive the
grid crop, that rows read well together, and how the series numbering lines up.

  python3 make_grid_preview.py --queue publish/derivatives/shorts/posting-queue.json [--existing 3]
Writes <shorts>/_grid/grid-preview.png.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

TW, TH, GAP = 360, 480, 6


def tile(path: Path) -> Image.Image:
    im = Image.open(path).convert("RGB")
    w, h = im.size
    if h > w * 4 / 3:
        top = (h - w * 4 / 3) / 2
        im = im.crop((0, top, w, top + w * 4 / 3))
    else:
        nw = h * 3 / 4
        left = (w - nw) / 2
        im = im.crop((left, 0, left + nw, h))
    return im.resize((TW, TH), Image.LANCZOS)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--queue", required=True, type=Path)
    ap.add_argument("--existing", type=int, default=3, help="how many current posts to show under the queue")
    a = ap.parse_args()
    base = a.queue.parent
    q = json.loads(a.queue.read_text())
    tiles = [tile(base / p["slug"] / f"{p['slug']}--cover.png") for p in sorted(q["posts"], key=lambda p: -p["n"])]
    tiles += [tile(f) for f in sorted((base / "_grid").glob("existing-*.jpg"))[: a.existing]]
    rows = (len(tiles) + 2) // 3
    canvas = Image.new("RGB", (3 * TW + 2 * GAP, rows * TH + (rows - 1) * GAP), (0, 0, 0))
    for i, t in enumerate(tiles):
        canvas.paste(t, ((i % 3) * (TW + GAP), (i // 3) * (TH + GAP)))
    out = base / "_grid" / "grid-preview.png"
    out.parent.mkdir(exist_ok=True)
    canvas.save(out)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
