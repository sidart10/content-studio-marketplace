"""Duotone a cut-out (RGBA PNG) for the collage style: luma maps dark -> light, alpha is kept.

Defaults are collage look A (styles/collage-v0-9x16/DESIGN.md): near-black navy to white. Contrast is stretched
on the subject's own pixels (1st to 99th luma percentile) so a grey prop still spans the full range.

  python3 tools/motion/runtime/duotone.py <in.png> <out.png> [--dark 10,18,70] [--light 246,248,255] [--gamma 1.0]
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
from pathlib import Path

import numpy as np
from PIL import Image


def duotone(img: Image.Image, dark=(10, 18, 70), light=(246, 248, 255), gamma=1.0) -> Image.Image:
    a = np.asarray(img.convert("RGBA")).astype(np.float32) / 255
    rgb, alpha = a[..., :3], a[..., 3]
    luma = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    solid = alpha > 0.5
    lo, hi = np.percentile(luma[solid], [1, 99]) if solid.any() else (0.0, 1.0)
    t = np.clip((luma - lo) / max(hi - lo, 1e-3), 0, 1) ** gamma
    d, l = np.array(dark, np.float32) / 255, np.array(light, np.float32) / 255
    out = d + t[..., None] * (l - d)
    return Image.fromarray((np.dstack([out, alpha]) * 255).round().astype(np.uint8), "RGBA")


def rgb(s: str):
    return tuple(int(v) for v in s.split(","))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--dark", type=rgb, default=(10, 18, 70))
    ap.add_argument("--light", type=rgb, default=(246, 248, 255))
    ap.add_argument("--gamma", type=float, default=1.0)
    a = ap.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    duotone(Image.open(a.src), a.dark, a.light, a.gamma).save(a.out)
    print(a.out)


if __name__ == "__main__":
    main()
