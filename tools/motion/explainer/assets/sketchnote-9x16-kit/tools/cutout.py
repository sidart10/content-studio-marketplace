#!/usr/bin/env python3
"""Cut generated sketchnote objects off their white background: flood-fill near-white from the border to alpha 0,
feather 0.8 px, crop to the bounding box plus 4 px.

    cutout.py <src.png> [<src2.png> ...] --out <dir>

Objects come from an image model on a pure flat white background (prompt template in ../objects/objects.json). Interior
whites (a label window, a screen) stay opaque because only white connected to the border is removed. Needs numpy, Pillow.
"""
import argparse
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ap = argparse.ArgumentParser()
ap.add_argument("src", nargs="+")
ap.add_argument("--out", required=True)
ap.add_argument("--white", type=int, default=232, help="min channel value counted as background white")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
for f in a.src:
    im = Image.open(f).convert("RGB")
    arr = np.asarray(im).astype(int)
    m = Image.fromarray(np.where(arr.min(axis=2) > a.white, 255, 0).astype("uint8")).copy()  # copy: fromarray can share a read-only buffer, and floodfill then silently does nothing
    w, h = m.size
    for x in range(0, w, 8):
        for y in (0, h - 1):
            if m.getpixel((x, y)) == 255:
                ImageDraw.floodfill(m, (x, y), 128)
    for y in range(0, h, 8):
        for x in (0, w - 1):
            if m.getpixel((x, y)) == 255:
                ImageDraw.floodfill(m, (x, y), 128)
    alpha = Image.fromarray(np.where(np.asarray(m) == 128, 0, 255).astype("uint8")).filter(ImageFilter.GaussianBlur(0.8))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    bb = out.getbbox()
    out = out.crop((max(0, bb[0] - 4), max(0, bb[1] - 4), min(w, bb[2] + 4), min(h, bb[3] + 4)))
    dst = os.path.join(a.out, os.path.basename(f))
    out.save(dst)
    print(dst, out.size)
