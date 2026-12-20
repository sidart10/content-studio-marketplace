#!/usr/bin/env python3
"""Contact sheet of a page's stills plus its last frame, at 42 percent size, for review before Sid sees it.

    sheet.py <page-dir> <out.png>

Reads <page>/stills/at-*.png (written by build_short_page.py --stills) and <page>/renders/<id>.png. Needs Pillow.
"""
import glob
import sys
from PIL import Image

page, out = sys.argv[1], sys.argv[2]
fs = sorted(glob.glob(page + "/stills/at-*.png"), key=lambda f: float(f.split("at-")[1][:-5])) + sorted(glob.glob(page + "/renders/*.png"))[:1]
if not fs:
    sys.exit("no stills; run build_short_page.py with --stills 0,1.5,3 first")
ims = [Image.open(f) for f in fs]
w, h = ims[0].size
s = 0.42
sheet = Image.new("RGB", (int(w * s) * len(ims) + 10 * len(ims), int(h * s)), "black")
for i, im in enumerate(ims):
    sheet.paste(im.convert("RGB").resize((int(w * s), int(h * s))), (i * (int(w * s) + 10), 0))
sheet.save(out)
print(out, fs)
