#!/usr/bin/env python3
"""paper.py: static paper bakes for the collage look (documentary-v0-9x16 look D, collage-recipe.md steps 2-4).

Real torn paper with a white fibre fringe, white-margin cut-outs with a matching drop shadow, a rotated AM print
halftone, a soft background key and a membrane fill behind a cut-out. numpy + PIL + scipy, build-time only; every
random draw takes an explicit seed, so the same inputs and seed give byte-identical PNGs.

    paper.py cutout IN OUT [--key] [--edges all] [--halftone] [--cell 6] [--angle 45] [--level 0.02,0.80,1.5]
                           [--margin 10] [--tear-bottom 0] [--no-shadow] [--seed N]
    paper.py key    IN OUT [--edges all] [--hard 28] [--soft 18] [--erode 0]
    paper.py tear   IN OUT [--seed N] [--rough 4] [--amp 0.35] [--texture]
    paper.py --self-test

Python API: paper_field(w, h, seed), tear(mask, seed), margin_cutout(rgba, margin_px, seed), halftone(gray, cell,
angle), key_flood(rgb, edges, hard, soft), fill_hole(rgba); plus fbm(), print_rgba(), pushpull().

Ported 2026-11-14 (Sid: OK to port the MIT open-source code; plan:
workspace/4-Resources/research/tool-reviews/2026-11-13-oss-port-plan.md, pick 3):

  fbm(), paper_texture() -> paper_field(), torn() -> tear(), cutout()/place() -> margin_cutout():
    from lemomo-ai/lemo-opuscar styles/vintage-collage/demo/src/collage_lib.py lines 28-189, commit 3a7132b
  AM halftone in bake_photo() -> halftone(): from the same repo, styles/vintage-collage/demo/src/bake2.py lines 93-103
  pushpull() -> pushpull()/fill_hole(): from the same repo, styles/archive-lighttable/demo/tools/prep.py lines 24-56
    Portions adapted from lemomo-ai/lemo-opuscar (files above, commit 3a7132b), MIT License.
    Copyright (c) 2026 Lemomo (LemoLab)
    Lemo-Opuscar by Lemomo (LemoLab), https://github.com/lemomo-ai/lemo-opuscar, code under MIT, changed.

  border_colour(), flood_alpha() -> key_flood(): from sanskarprajapati/parallax-doc
    plugin/skills/parallax-doc/scripts/cut_layers.py lines 30-59, commit 6580f0a
    Portions adapted from sanskarprajapati/parallax-doc (cut_layers.py, commit 6580f0a), MIT License.
    Copyright (c) 2026 Sanskar Prajapati

  Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
  documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
  rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to
  permit persons to whom the Software is furnished to do so, subject to the following conditions:
  The above copyright notice and this permission notice shall be included in all copies or substantial portions of
  the Software.
  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
  WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
  COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
  OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

  Changes: the module-level RNG in paper_texture() is gone (every draw takes an explicit seed, so output no longer
  depends on call order); the Canvas class, engrave(), hand tinting and the demo palettes are not ported; the
  margin cut-out works on any RGBA (not a scanned engraving), dilates by distance (round corners) and bakes the
  place() shadow into a padded RGBA; the halftone dot radius is sqrt(dark/pi) up to the cell edge and then solved
  so ink coverage equals the tone to full black (the original saturates above about 78%), with a 1 px
  anti-aliasing ramp; the flood key takes edges "all", returns float alpha and keeps the 1.2 px blur and optional
  erode; pushpull() drops an unused line and fill_hole() runs it per channel behind an RGBA cut-out.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import io
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
try:
    from scipy import ndimage as ndi
except ImportError:  # pragma: no cover - optional [audio] extra providing scipy
    ndi = None

PAPER_WHITE = (246, 243, 236)   # cut-out margin and fibre fringe
INK = (22, 20, 18)              # print ink
SHADOW = (60, 40, 25)           # warm paper shadow (Lemo place())


# ---------- noise and paper ----------
def fbm(h: int, w: int, scales=(2, 6, 18, 60), weights=(0.15, 0.25, 0.3, 0.3), seed: int = 0) -> np.ndarray:
    """Multi-scale smoothed noise, unit std."""
    r = np.random.default_rng(seed)
    out = np.zeros((h, w))
    for s, wt in zip(scales, weights):
        n = ndi.gaussian_filter(r.standard_normal((h, w)), s)
        out += wt * n / (n.std() + 1e-9)
    return out / (out.std() + 1e-9)


def paper_field(w: int, h: int, seed: int, fibers: int | None = None, foxing: bool = True) -> np.ndarray:
    """Paper as a lightness multiplier (about 0.85-1.05), shape (h, w): mottling, fibres and foxing stains."""
    r = np.random.default_rng(seed + 5)
    fibers = int(w * h / 2300) if fibers is None else fibers
    t = 1 + 0.035 * fbm(h, w, seed=seed)
    t += 0.012 * np.random.default_rng(seed + 1).standard_normal((h, w))
    img = Image.new("L", (w, h), 128)
    d = ImageDraw.Draw(img)
    for _ in range(fibers):
        x, y = r.uniform(0, w), r.uniform(0, h)
        a, L = r.uniform(0, math.pi), r.uniform(6, 26)
        pts = [(x + math.cos(a) * L * k / 4 + r.normal(0, 1.2), y + math.sin(a) * L * k / 4 + r.normal(0, 1.2))
               for k in range(5)]
        d.line(pts, fill=int(r.choice([110, 150, 160])), width=1)
    f = (np.asarray(img, float) - 128) / 128
    t += 0.05 * ndi.gaussian_filter(f, 0.6)
    if foxing:
        yy, xx = np.ogrid[:h, :w]
        for _ in range(int(h * w / 90000)):
            cy, cx, rr = r.uniform(0, h), r.uniform(0, w), r.uniform(10, 60)
            sy = slice(max(0, int(cy - rr * 2)), max(0, int(cy + rr * 2)))
            sx = slice(max(0, int(cx - rr * 2)), max(0, int(cx + rr * 2)))
            sub = np.exp(-(((yy[sy] - cy) ** 2 + (xx[:, sx] - cx) ** 2) / (2 * rr * rr)))
            t[sy, sx] -= 0.03 * r.uniform(0.3, 1) * sub
    return t


def tear(mask: np.ndarray, seed: int, rough: float = 5.0, amp: float = 0.35) -> tuple[np.ndarray, np.ndarray]:
    """Any mask to a torn-paper edge. Returns (body alpha, white fibre fringe alpha), both float (h, w) 0..1.
    Noise only perturbs the edge band, so the interior never gets specks."""
    h, w = mask.shape
    m = ndi.gaussian_filter(mask.astype(float), rough)
    n = fbm(h, w, scales=(1.5, 4, 10), weights=(0.3, 0.4, 0.3), seed=seed)
    n = n * np.clip(4 * m * (1 - m) * 1.6, 0, 1)
    body = np.clip((m + amp * 0.5 * n - 0.5) * 3 + 0.5, 0, 1)
    body = np.clip((body - 0.5) * 6 + 0.5, 0, 1)
    fringe = np.clip(((m + amp * 0.5 * n) - 0.40) * 18, 0, 1)
    return body, np.clip(fringe - body, 0, 1)


# ---------- compositing helpers ----------
def _over(dst_rgb, dst_a, src_rgb, src_a):
    """Straight-alpha 'over' (float arrays; rgb 0..255, alpha 0..1)."""
    out_a = src_a + dst_a * (1 - src_a)
    num = src_rgb * src_a[..., None] + dst_rgb * (dst_a * (1 - src_a))[..., None]
    out_rgb = np.where(out_a[..., None] > 1e-6, num / np.maximum(out_a, 1e-6)[..., None], 0)
    return out_rgb, out_a


def _to_u8(rgb, a) -> np.ndarray:
    return np.dstack([np.clip(rgb, 0, 255), np.clip(a, 0, 1) * 255]).round().astype(np.uint8)


def margin_cutout(rgba: np.ndarray, margin_px: float = 10, seed: int = 0, paper=PAPER_WHITE, rough: float = 1.2,
                  amp: float = 0.25, shadow: float = 0.38, shadow_blur: float = 5, shadow_offset=(7, 10),
                  texture: float = 0.03) -> np.ndarray:
    """A cut-out with a slightly rough white paper margin and a matching drop shadow baked in.
    rgba: uint8 (h, w, 4). Returns a padded uint8 RGBA; shadow=0 leaves the shadow out."""
    rgb = rgba[..., :3].astype(float)
    a = rgba[..., 3].astype(float) / 255
    dx, dy = shadow_offset
    pad = int(math.ceil(margin_px + 3 * shadow_blur + max(abs(dx), abs(dy)) + 6)) if shadow > 0 else int(margin_px + 8)
    rgb = np.pad(rgb, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    a = np.pad(a, pad)
    h, w = a.shape
    solid = a > 0.5
    grown = ndi.distance_transform_edt(~solid) <= margin_px
    body, _ = tear(grown, seed=seed, rough=rough, amp=amp)
    alpha = np.maximum(body, a)
    base = np.ones((h, w, 3)) * np.asarray(paper, float)
    base *= (1 + texture * fbm(h, w, scales=(2, 8), weights=(0.5, 0.5), seed=seed + 3))[..., None]
    col = base * (1 - a[..., None]) + rgb * a[..., None]
    if shadow <= 0:
        return _to_u8(col, alpha)
    sh = ndi.shift(ndi.gaussian_filter(alpha, shadow_blur), (dy, dx), order=1, mode="constant") * shadow
    out_rgb, out_a = _over(np.ones((h, w, 3)) * np.asarray(SHADOW, float), sh, col, alpha)
    return _to_u8(out_rgb, out_a)


# ---------- halftone ----------
_LUT: dict = {}


def _radius_lut(cell: float):
    """Expected ink coverage of one anti-aliased dot against its radius (cell units), measured over a fine grid of
    the unit cell, so the solved radius gives coverage = tone at this cell size (ramp and corner clipping included)."""
    key = round(float(cell), 4)
    if key not in _LUT:
        g = (np.arange(96) + 0.5) / 96 - 0.5
        d = np.sqrt(g[:, None] ** 2 + g[None, :] ** 2).ravel()
        radii = np.linspace(0, math.sqrt(0.5) + 1.0 / cell, 1024)
        cov = np.array([np.clip((r - d) * cell + 0.5, 0, 1).mean() for r in radii])
        cov = np.maximum.accumulate(cov)
        _LUT[key] = (cov, radii)
    return _LUT[key]


def halftone(gray: np.ndarray, cell: float = 6.0, angle: float = 45.0) -> np.ndarray:
    """Rotated AM screen. gray: float 0..1 (1 = paper white). Returns ink 0..1 (1 = ink), anti-aliased.
    Dot radius is about sqrt(dark/pi) cells; it is solved from a measured coverage table so the anti-aliased dot,
    clipped to its cell past about 78% ink, still covers exactly `dark` on average."""
    gray = np.asarray(gray, float)
    h, w = gray.shape
    yy, xx = np.mgrid[:h, :w].astype(float)
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    u, v = (xx * c + yy * s) / cell, (-xx * s + yy * c) / cell
    du, dv = (u % 1) - 0.5, (v % 1) - 0.5
    d = np.sqrt(du * du + dv * dv)
    dark = np.clip(1 - gray, 0, 1)
    cov, radii = _radius_lut(cell)
    rad = np.interp(dark, cov, radii)
    return np.clip((rad - d) * cell + 0.5, 0, 1) * (dark > 0)


def level(gray: np.ndarray, lo: float = 0.0, hi: float = 1.0, gamma: float = 1.0) -> np.ndarray:
    """ImageMagick -level lo,hi,gamma on a 0..1 grey."""
    return np.clip((gray - lo) / max(hi - lo, 1e-6), 0, 1) ** (1 / gamma)


def print_rgba(ink: np.ndarray, alpha: np.ndarray | None = None, ink_rgb=INK, paper=PAPER_WHITE,
               paper_seed: int | None = None) -> np.ndarray:
    """Ink on paper as uint8 RGBA; paper_seed adds a paper_field() lightness texture."""
    h, w = ink.shape
    base = np.ones((h, w, 3)) * np.asarray(paper, float)
    if paper_seed is not None:
        base *= (1 + (paper_field(w, h, paper_seed) - 1) * 0.6)[..., None]
    col = base * (1 - ink[..., None]) + np.asarray(ink_rgb, float) * ink[..., None]
    return _to_u8(col, np.ones((h, w)) if alpha is None else alpha)


# ---------- key and hole fill ----------
def _edges(edges: str) -> str:
    return "tlrb" if edges in ("all", "", None) else edges


def border_colour(rgb: np.ndarray, edges: str = "all") -> np.ndarray:
    strips = {"t": rgb[:6], "b": rgb[-6:], "l": rgb[:, :6], "r": rgb[:, -6:]}
    return np.median(np.concatenate([strips[e].reshape(-1, 3) for e in _edges(edges)]), axis=0)


def key_flood(rgb: np.ndarray, edges: str = "all", hard: float = 28, soft: float = 18, blur: float = 1.2,
              erode: int = 0) -> np.ndarray:
    """Soft background key: pixels near the border colour that connect to the chosen frame edges (t, l, r, b or
    'all') become transparent, ramping from `hard` to `hard + soft` colour distance. Light areas inside the subject
    are kept. Returns float alpha 0..1."""
    rgb = np.asarray(rgb, np.float32)[..., :3]
    edges = _edges(edges)
    dist = np.linalg.norm(rgb - border_colour(rgb, edges), axis=2)
    labels, _ = ndi.label(dist < hard + soft)
    sides = {"t": labels[0], "b": labels[-1], "l": labels[:, 0], "r": labels[:, -1]}
    touching = set()
    for e in edges:
        touching.update(np.unique(sides[e]).tolist())
    touching.discard(0)
    background = np.isin(labels, list(touching))
    alpha = np.where(background, np.clip((dist - hard) / soft, 0, 1), 1.0)
    alpha = np.clip(ndi.gaussian_filter(alpha, blur), 0, 1)
    if erode:
        alpha = ndi.grey_erosion(alpha, size=(erode, erode))
    return alpha


def pushpull(val: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Fill unknown pixels from a pyramid of known ones (smooth membrane fill)."""
    if min(val.shape) < 4 or known.all():
        filled = val.copy()
        if not known.all():
            filled[~known] = val[known].mean() if known.any() else 0.5
        return filled
    h, w = val.shape
    h2, w2 = (h + 1) // 2, (w + 1) // 2
    pv = np.zeros((h2 * 2, w2 * 2)); pk = np.zeros((h2 * 2, w2 * 2))
    pv[:h, :w] = val * known; pk[:h, :w] = known
    sv = pv.reshape(h2, 2, w2, 2).sum((1, 3)); sk = pk.reshape(h2, 2, w2, 2).sum((1, 3))
    cv = np.where(sk > 0, sv / np.maximum(sk, 1e-9), 0); ck = sk > 0
    coarse = pushpull(cv, ck)
    up = np.asarray(Image.fromarray(coarse.astype(np.float32)).resize((w2 * 2, h2 * 2), Image.BILINEAR))[:h, :w]
    out = val.copy(); out[~known] = up[~known]
    return out


def fill_hole(rgba: np.ndarray, threshold: float = 0.5) -> np.ndarray:
    """Clean plate: transparent pixels (alpha < threshold; the hole left by a lifted cut-out) are filled with a
    membrane from the known pixels around them. Returns uint8 RGB."""
    known = rgba[..., 3].astype(float) / 255 >= threshold
    rgb = rgba[..., :3].astype(float) / 255
    out = np.dstack([pushpull(rgb[..., k], known) for k in range(3)])
    return (np.clip(out, 0, 1) * 255).round().astype(np.uint8)


# ---------- recipe steps ----------
def torn_page(gray_or_rgb: np.ndarray, seed: int, rough: float = 4.0, amp: float = 0.35, pad: int = 14,
              inset: int = 4, texture: bool = False, paper=PAPER_WHITE) -> np.ndarray:
    """A printed page with torn edges all round and a white fibre fringe. Returns uint8 RGBA (padded by `pad`)."""
    src = gray_or_rgb if gray_or_rgb.ndim == 3 else np.repeat(gray_or_rgb[..., None], 3, axis=2)
    src = src[..., :3].astype(float)
    h, w = src.shape[:2]
    H, W = h + 2 * pad, w + 2 * pad
    canvas = np.ones((H, W, 3)) * np.median(np.concatenate([src[:3].reshape(-1, 3), src[-3:].reshape(-1, 3)]), axis=0)
    canvas[pad:pad + h, pad:pad + w] = src
    if texture:
        canvas *= (1 + (paper_field(W, H, seed + 17) - 1) * 0.6)[..., None]
    m = np.zeros((H, W), bool)
    m[pad + inset:pad + h - inset, pad + inset:pad + w - inset] = True
    body, fringe = tear(m, seed=seed, rough=rough, amp=amp)
    rgb, a = _over(np.ones((H, W, 3)) * np.asarray(paper, float), fringe * 0.9, canvas, body)
    return _to_u8(rgb, a)


def cutout_image(rgba: np.ndarray, seed: int, margin: float = 10, do_halftone: bool = False, cell: float = 6.0,
                 angle: float = 45.0, lvl=(0.0, 1.0, 1.0), tear_bottom: int = 0, shadow: bool = True) -> np.ndarray:
    """Recipe steps 2 and 4: optional greyscale + level + halftone, optional torn bottom edge, white margin, shadow."""
    rgb = rgba[..., :3].astype(float)
    a = rgba[..., 3].astype(float) / 255
    if do_halftone:
        g = (rgb @ np.array([0.299, 0.587, 0.114])) / 255
        g = level(g, *lvl)
        ink = halftone(g, cell=cell, angle=angle)
        rgb = print_rgba(ink)[..., :3].astype(float)
    if tear_bottom:
        h, w = a.shape
        rows = np.nonzero(a.max(axis=1) > 0.5)[0]
        if rows.size:
            p = 20
            m = np.zeros((h + 2 * p, w + 2 * p), bool)
            m[:p + rows.max() - tear_bottom, :] = True
            body, fringe = tear(m, seed=seed + 101, rough=3.0, amp=0.5)
            body, fringe = body[p:-p, p:-p], fringe[p:-p, p:-p]
            rgb, a = _over(np.ones_like(rgb) * np.asarray(PAPER_WHITE, float), fringe * a, rgb, a * body)
    src = _to_u8(rgb, a)
    out = margin_cutout(src, margin_px=margin, seed=seed, shadow=0.38 if shadow else 0)
    ys, xs = np.nonzero(out[..., 3] > 0)
    return out[ys.min():ys.max() + 1, xs.min():xs.max() + 1] if ys.size else out


def png_bytes(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def _load(path) -> np.ndarray:
    im = Image.open(path)
    return np.asarray(im.convert("RGBA"))


# ---------- self-test ----------
def self_test() -> int:
    fails = []

    def check(name, ok, detail=""):
        print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}")
        if not ok:
            fails.append(name)

    # determinism
    pf = lambda s: png_bytes((np.clip(paper_field(160, 120, s), 0, 1.2) / 1.2 * 255).astype(np.uint8))
    check("paper_field same seed -> identical bytes", pf(3) == pf(3))
    check("paper_field different seed -> different bytes", pf(3) != pf(4))
    m = np.zeros((120, 160), bool); m[20:100, 30:130] = True
    tb = lambda s: png_bytes((np.dstack(tear(m, s)) * 255).astype(np.uint8)[..., 0])
    check("tear same seed -> identical bytes", tb(9) == tb(9))
    check("tear different seed -> different bytes", tb(9) != tb(10))
    body, fringe = tear(m, 9)
    check("tear fringe sits outside the body", float((fringe * body).max()) < 0.25 and fringe.sum() > 0)
    obj = np.zeros((80, 80, 4), np.uint8); obj[20:60, 20:60] = (40, 40, 40, 255)
    check("margin_cutout same seed -> identical bytes",
          png_bytes(margin_cutout(obj, 6, seed=1)) == png_bytes(margin_cutout(obj, 6, seed=1)))
    check("torn_page same seed -> identical bytes",
          png_bytes(torn_page(np.full((90, 120), 200, np.uint8), 5)) == png_bytes(torn_page(np.full((90, 120), 200, np.uint8), 5)))

    # halftone coverage on flat greys
    worst = 0.0
    for tone in (0.05, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 0.97):
        ink = halftone(np.full((480, 480), 1 - tone), cell=7.0, angle=45)
        worst = max(worst, abs(ink.mean() - tone))
    check("halftone ink coverage = tone within 2% (5-97% dark, 45 deg)", worst <= 0.02, f"worst error {worst:.4f}")
    ink15 = halftone(np.full((480, 480), 0.6), cell=7.0, angle=15)
    check("halftone at 15 deg within 2%", abs(ink15.mean() - 0.4) <= 0.02, f"{ink15.mean():.4f} vs 0.4000")
    check("halftone of white is no ink", halftone(np.ones((50, 50))).max() == 0)

    # key: a dark object with a light window on flat noisy grey
    r = np.random.default_rng(0)
    img = np.full((200, 200, 3), 150.0) + r.normal(0, 2.5, (200, 200, 3))
    img[50:150, 60:140] = 60
    img[80:120, 85:115] = 150          # same grey as the ground but enclosed: must stay
    a = key_flood(img, "all", hard=20, soft=14)
    check("key keeps the object", a[55:145, 65:135].min() > 0.99)
    check("key keeps the enclosed light window", a[85:115, 90:110].min() > 0.99)
    border = np.concatenate([a[:30].ravel(), a[-30:].ravel(), a[:, :30].ravel(), a[:, -30:].ravel()])
    check("key clears the border", border.max() < 0.01, f"max alpha {border.max():.4f}")
    a2 = key_flood(img, "t", hard=20, soft=14)
    check("key with edges='t' still clears a ground connected to the top", a2[-5:, :].max() < 0.01)

    # fill_hole on a smooth gradient
    yy, xx = np.mgrid[:128, :128]
    grad = np.dstack([xx * 2, yy * 2, np.full_like(xx, 128)]).astype(np.uint8)
    holed = np.dstack([grad, np.full((128, 128), 255, np.uint8)])
    holed[40:90, 50:100, 3] = 0
    plate = fill_hole(holed)
    err = np.abs(plate[40:90, 50:100].astype(float) - grad[40:90, 50:100]).mean()
    check("fill_hole membrane follows the surrounding gradient", err < 12, f"mean error {err:.1f}/255")
    check("fill_hole keeps known pixels", np.array_equal(plate[:30], grad[:30]))

    print(f"\n{'all passed' if not fails else str(len(fails)) + ' failed'}")
    return 1 if fails else 0


# ---------- CLI ----------
def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "--self-test":
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("cutout", help="recipe steps 2/4: (key) + (halftone) + white margin + shadow")
    c.add_argument("inp"); c.add_argument("out")
    c.add_argument("--key", action="store_true", help="key the background first (key_flood) instead of using alpha")
    c.add_argument("--edges", default="all"); c.add_argument("--hard", type=float, default=28)
    c.add_argument("--soft", type=float, default=18); c.add_argument("--erode", type=int, default=0)
    c.add_argument("--halftone", action="store_true"); c.add_argument("--cell", type=float, default=6.0)
    c.add_argument("--angle", type=float, default=45.0)
    c.add_argument("--level", default="0,1,1", help="lo,hi,gamma as fractions (recipe Sid: 0.02,0.80,1.5)")
    c.add_argument("--margin", type=float, default=10); c.add_argument("--tear-bottom", type=int, default=0)
    c.add_argument("--no-shadow", action="store_true"); c.add_argument("--seed", type=int, default=0)

    k = sub.add_parser("key", help="recipe step 2: soft flood key from the border colour")
    k.add_argument("inp"); k.add_argument("out"); k.add_argument("--edges", default="all")
    k.add_argument("--hard", type=float, default=28); k.add_argument("--soft", type=float, default=18)
    k.add_argument("--erode", type=int, default=0)

    t = sub.add_parser("tear", help="recipe step 3: torn edges with a white fibre fringe on a printed page")
    t.add_argument("inp"); t.add_argument("out"); t.add_argument("--seed", type=int, default=0)
    t.add_argument("--rough", type=float, default=4.0); t.add_argument("--amp", type=float, default=0.35)
    t.add_argument("--pad", type=int, default=14); t.add_argument("--texture", action="store_true")

    args = ap.parse_args(argv)
    src = _load(args.inp)
    if args.cmd == "key":
        a = key_flood(src[..., :3], args.edges, args.hard, args.soft, erode=args.erode)
        out = np.dstack([src[..., :3], (a * 255).round().astype(np.uint8)])
    elif args.cmd == "tear":
        im = Image.open(args.inp)
        arr = np.asarray(im.convert("L")) if im.mode in ("L", "LA", "I", "1") else np.asarray(im.convert("RGB"))
        out = torn_page(arr, args.seed, rough=args.rough, amp=args.amp, pad=args.pad, texture=args.texture)
    else:
        if args.key:
            a = key_flood(src[..., :3], args.edges, args.hard, args.soft, erode=args.erode)
            src = np.dstack([src[..., :3], (a * 255).round().astype(np.uint8)])
        lo, hi, g = (float(v) for v in args.level.split(","))
        out = cutout_image(src, args.seed, margin=args.margin, do_halftone=args.halftone, cell=args.cell,
                           angle=args.angle, lvl=(lo, hi, g), tear_bottom=args.tear_bottom, shadow=not args.no_shadow)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out).save(args.out)
    print(f"{args.out}  {out.shape[1]}x{out.shape[0]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
