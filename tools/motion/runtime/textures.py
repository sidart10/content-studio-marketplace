#!/usr/bin/env python3
"""Seeded film-and-paper textures for the collage look, made in code: no downloads, same bytes for the same seed.

    .venv/bin/python tools/motion/runtime/textures.py build [--out DIR] [--seed N]
    .venv/bin/python tools/motion/runtime/textures.py --self-test
    from tools.motion.runtime.textures import build, grain, dust, newsprint_paper, ...

Writes to studio-plugin/lib/motion/assets/textures/ by default (a cache: rebuild it any time; the PNGs are
git-ignored there):

  paper.png              2048 px seamless neutral paper centred on grey 128 (fibres, mottling, tooth, specks).
                         Blend with overlay or soft-light at 0.35-0.6 over any paper colour.
  paper_newsprint.jpg    the same sheet coloured as warm newsprint (ground around #D8CDB6, specks toward ink #141414).
  grain_0..7.png         512 px seamless film-grain tiles; PM.lens swaps them on the 12 fps grid (grain that lives).
  dust_0..11.png         1920 px transparent dust frames (ink and light specks, lint, the odd hairline), one per step.
  crumple.png            2048 px crumpled-paper shading, neutral grey. Overlay on cards at 0.3-0.5.
  tape_0..2.png          masking-tape strips with torn ends, semi-transparent.
  halftone.png           256 px seamless 45-degree dot screen, ink dots on white. Multiply over photos at 0.15-0.3.
  textures.json          what was made: seed, size and sha256 per file.

Every generator takes its seed as an argument (no module-level generator), so a single texture can be remade alone
and two calls with the same seed return identical arrays.

Ported 2026-11-14 (Sid: "OK to port", "we should adopt these"; plan:
workspace/4-Resources/research/tool-reviews/2026-11-13-oss-port-plan.md, pick 2).

Portions adapted from om-dubeyyy/vox-style-animation (scripts/make_textures.py lines 26-215, commit 4c62dc5),
MIT License.
Copyright (c) 2026 Ishan Dubey (@original.ishan)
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
Changes: explicit seed per generator instead of one module RNG; warm-newsprint colours (#D8CDB6 ground, #141414
ink) for the coloured paper, dust and halftone; dust as RGBA; riso speckle not ported; a build() API, a JSON
manifest and a self-test.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root


import argparse
import hashlib
import io
import json
import os
import sys
from pathlib import Path

if __name__ == "__main__":  # numpy and Pillow live in the workspace .venv
    try:
        import numpy  # noqa: F401
        import PIL  # noqa: F401
    except ImportError:
        venv = (repo_root() / ".venv") / "bin" / "python"
        if venv.exists() and Path(sys.executable).resolve() != venv.resolve():
            os.execv(str(venv), [str(venv), *sys.argv])
        raise

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent / "assets" / "textures"
GROUND = (0xD8, 0xCD, 0xB6)   # warm newsprint (style pack documentary-v0-9x16)
INK = (0x14, 0x14, 0x14)
LIGHT = (240, 232, 215)       # light film dust (Lemo damage() light speck colour)
TAPE = (235, 225, 196)
BASE_SEED = 1969              # vox's seed; every file's seed is derived from it below


def fft_noise(n: int, beta: float, seed: int) -> np.ndarray:
    """Seamless (periodic) 1/f^beta noise, mean 0, std 1."""
    r = np.random.default_rng(seed)
    f = np.fft.fft2(r.normal(size=(n, n)))
    ky, kx = np.fft.fftfreq(n)[:, None], np.fft.fftfreq(n)[None, :]
    k = np.sqrt(kx * kx + ky * ky)
    k[0, 0] = 1
    f *= 1 / k ** beta
    f[0, 0] = 0
    a = np.real(np.fft.ifft2(f))
    return (a - a.mean()) / (a.std() + 1e-9)


def band(n: int, lo: float, hi: float, seed: int) -> np.ndarray:
    """Seamless band-passed noise: features between n/hi and n/lo px."""
    r = np.random.default_rng(seed)
    f = np.fft.fft2(r.normal(size=(n, n)))
    ky, kx = np.fft.fftfreq(n)[:, None] * n, np.fft.fftfreq(n)[None, :] * n
    k = np.sqrt(kx * kx + ky * ky)
    f *= ((k >= lo) & (k <= hi)).astype(float)
    a = np.real(np.fft.ifft2(f))
    return (a - a.mean()) / (a.std() + 1e-9)


def _wrap_line(d, n, pts, fill, width=1):
    """A polyline drawn on a torus so strokes cross the edges seamlessly."""
    for ox in (-n, 0, n):
        for oy in (-n, 0, n):
            d.line([(x + ox, y + oy) for x, y in pts], fill=fill, width=width)


def paper(n: int = 2048, seed: int = BASE_SEED) -> np.ndarray:
    """Neutral seamless paper (uint8, grey 128): 1/f mottling, tooth, fibres, a few print specks."""
    rng = np.random.default_rng(seed)
    g = 128 + fft_noise(n, 1.8, seed + 1) * 6 + band(n, 40, 160, seed + 2) * 1.4 + rng.normal(0, 3.0, (n, n))
    fib = Image.new("L", (n, n), 128)
    d = ImageDraw.Draw(fib)
    for _ in range(int(9000 * (n / 2048) ** 2)):   # fibres: short, thin, slightly curved, lighter or darker
        x, y = rng.uniform(0, n), rng.uniform(0, n)
        a, ln = rng.uniform(0, np.pi), rng.uniform(5, 30)
        pts = []
        for _ in range(5):
            a += rng.normal(0, 0.15)
            pts.append((x, y))
            x, y = x + np.cos(a) * ln / 4, y + np.sin(a) * ln / 4
        _wrap_line(d, n, pts, 128 + int(rng.choice([-1, 1]) * rng.uniform(5, 13)))
    g += np.asarray(fib.filter(ImageFilter.GaussianBlur(0.55)), np.float32) - 128
    for _ in range(int(160 * (n / 2048) ** 2)):     # print specks / inclusions
        x, y, r = int(rng.uniform(4, n - 4)), int(rng.uniform(4, n - 4)), rng.uniform(0.6, 2.0)
        yy, xx = np.ogrid[y - 3:y + 4, x - 3:x + 4]
        m = (xx - x) ** 2 + (yy - y) ** 2 <= r * r
        g[y - 3:y + 4, x - 3:x + 4][m] -= rng.uniform(18, 40)
    return np.clip(g, 0, 255).astype(np.uint8)


def newsprint_paper(gray: np.ndarray, seed: int = BASE_SEED + 7, base=GROUND, ink=INK) -> np.ndarray:
    """The neutral sheet coloured as warm newsprint: ground around #D8CDB6, dark specks pulled toward ink #141414."""
    t = (gray.astype(np.float32) - 128) / 128                                         # -1..1
    lo = fft_noise(gray.shape[0], 2.2, seed)[..., None] * np.array([2.5, 2.0, 0.5])   # faint yellowing drift
    rgb = np.array(base, np.float32)[None, None, :] * (1 + t[..., None] * 0.45) + lo
    dark = np.clip(-t - 0.25, 0, 1)[..., None]                                         # specks and dark fibres go inky
    rgb = rgb * (1 - dark) + np.array(ink, np.float32)[None, None, :] * dark
    return np.clip(rgb, 0, 255).astype(np.uint8)


def grain(n: int = 512, seed: int = 100) -> np.ndarray:
    """Seamless film grain, grey 128 +- 34, soft clumps (sigma 0.65 px). For an overlay layer."""
    r = np.random.default_rng(seed)
    a = r.normal(0, 1, (n, n))
    k2 = np.fft.fftfreq(n)[:, None] ** 2 + np.fft.fftfreq(n)[None, :] ** 2
    a = np.real(np.fft.ifft2(np.fft.fft2(a) * np.exp(-2 * np.pi ** 2 * 0.65 ** 2 * k2)))
    a = (a - a.mean()) / a.std()
    return np.clip(128 + a * 34, 0, 255).astype(np.uint8)


def dust(n: int = 1920, seed: int = 500, ink=INK, light=LIGHT) -> Image.Image:
    """One transparent dust frame: ink and light specks, 0-2 lint curls, a hairline one time in five."""
    r = np.random.default_rng(seed)
    im = Image.new("RGBA", (n, n), (*light, 0))
    d = ImageDraw.Draw(im)
    for _ in range(int(r.integers(10, 22))):
        x, y, rad = r.uniform(0, n), r.uniform(0, n), r.uniform(0.7, 2.8)
        tone = ink if r.random() < 0.5 else light   # dark specks (on the print) and light ones (on the film)
        d.ellipse([x - rad, y - rad, x + rad, y + rad], fill=(*tone, int(r.uniform(120, 230))))
    for _ in range(int(r.integers(0, 3))):
        x, y, a = r.uniform(0, n), r.uniform(0, n), r.uniform(0, 2 * np.pi)
        pts = []
        for _ in range(int(r.integers(8, 20))):
            pts.append((x, y))
            a += r.normal(0, 0.45)
            x, y = x + np.cos(a) * 4, y + np.sin(a) * 4
        tone = ink if r.random() < 0.5 else light
        d.line(pts, fill=(*tone, int(r.uniform(90, 170))), width=1)
    if r.random() < 0.2:
        x = r.uniform(0, n)
        d.line([(x, 0), (x + r.normal(0, 8), n)], fill=(*light, int(r.uniform(40, 90))), width=1)
    return im.filter(ImageFilter.GaussianBlur(0.45))


def crumple(n: int = 2048, seed: int = BASE_SEED + 20) -> np.ndarray:
    """Crumpled paper: Voronoi creases lit from the top-left, plus soft folds. Neutral grey 128."""
    rng = np.random.default_rng(seed)
    pts = rng.uniform(0, n, (70, 2))
    yy, xx = np.mgrid[0:n:2, 0:n:2].astype(np.float32)
    dmin = np.full(xx.shape, 1e9, np.float32)
    d2 = np.full(xx.shape, 1e9, np.float32)
    owner = np.zeros(xx.shape, np.int32)
    for i, (px, py) in enumerate(pts):
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                dist = np.hypot(xx - px - ox, yy - py - oy)
                closer = dist < dmin
                d2 = np.where(closer, dmin, np.minimum(d2, dist))
                owner = np.where(closer, i, owner)
                dmin = np.minimum(dmin, dist)
    gx, gy = rng.normal(0, 1, len(pts)), rng.normal(0, 1, len(pts))   # each facet a gently tilted plane
    facet = rng.normal(0, 1, len(pts))[owner] * 3 + (gx[owner] * (xx - pts[owner, 0]) + gy[owner] * (yy - pts[owner, 1])) * 0.03
    crease = np.exp(-((d2 - dmin) / 1.6) ** 2) * 10                    # thin ridge where facets meet
    sign = np.where(rng.random(len(pts))[owner] > 0.5, 1, -1)
    h = 128 + np.clip(facet, -14, 14) + crease * sign
    img = Image.fromarray(np.clip(h, 0, 255).astype(np.uint8)).resize((n, n), Image.BICUBIC)
    a = np.asarray(img.filter(ImageFilter.GaussianBlur(1.0)), np.float32) + fft_noise(n, 1.8, seed + 1) * 4
    return np.clip(a, 0, 255).astype(np.uint8)


def tape(seed: int = 900, w: int = 420, h: int = 120, colour=TAPE) -> Image.Image:
    """A masking-tape strip with torn zig-zag ends, semi-transparent."""
    r = np.random.default_rng(seed)
    a = np.full((h, w), 1.0, np.float32)
    for side in (0, 1):
        xs = np.cumsum(r.normal(0, 2.2, h))
        xs = xs - xs.mean() + 12
        for y in range(h):
            e = int(np.clip(xs[y] + r.normal(0, 1.5), 2, 26))
            if side == 0:
                a[y, :e] = 0
            else:
                a[y, w - e:] = 0
    m = max(512, w, h)
    tone = band(m, 8, 80, seed + 50)[:h, :w] * 6
    rgb = np.array(colour, np.float32)[None, None, :] + tone[..., None]
    alpha = a * (0.78 + band(m, 10, 120, seed + 60)[:h, :w] * 0.04)
    out = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    return Image.fromarray(out, "RGBA").filter(ImageFilter.GaussianBlur(0.4))


def halftone(n: int = 256, cell: int = 8, ink=INK) -> np.ndarray:
    """A 45-degree dot screen, white ground and ink dots, seamless when n is a multiple of 2*cell. RGB uint8.
    (Fully determined by n and cell; it takes no seed.)"""
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    u, v = (xx + yy) / np.sqrt(2), (xx - yy) / np.sqrt(2)
    c = cell / np.sqrt(2) * 2
    dist = np.hypot((u % c) - c / 2, (v % c) - c / 2)
    a = np.clip((dist - c * 0.28) * 1.8, 0, 1)[..., None]                # 0 in a dot, 1 on the ground
    rgb = np.array(ink, np.float32) * (1 - a) + 255 * a
    return rgb.astype(np.uint8)


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def _jpg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def render_all(seed: int = BASE_SEED, small: bool = False) -> dict[str, tuple[bytes, int]]:
    """{filename: (bytes, seed)} for the whole set. small=True shrinks every size (the self-test)."""
    s = (lambda n: max(64, n // 8)) if small else (lambda n: n)
    out: dict[str, tuple[bytes, int]] = {}
    g = paper(s(2048), seed)
    out["paper.png"] = (_png(Image.fromarray(g, "L")), seed)
    out["paper_newsprint.jpg"] = (_jpg(Image.fromarray(newsprint_paper(g, seed + 7))), seed + 7)
    for i in range(8):
        out[f"grain_{i}.png"] = (_png(Image.fromarray(grain(s(512), seed + 100 + i), "L")), seed + 100 + i)
    for i in range(12):
        out[f"dust_{i}.png"] = (_png(dust(s(1920), seed + 500 + i)), seed + 500 + i)
    out["crumple.png"] = (_png(Image.fromarray(crumple(s(2048), seed + 20), "L")), seed + 20)
    for i in range(3):
        out[f"tape_{i}.png"] = (_png(tape(seed + 900 + i)), seed + 900 + i)
    out["halftone.png"] = (_png(Image.fromarray(halftone(s(256)))), 0)
    return out


def build(out: Path = OUT, seed: int = BASE_SEED) -> dict:
    """Write the set and textures.json into `out`; returns the manifest."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, (data, sd) in render_all(seed).items():
        (out / name).write_bytes(data)
        files[name] = {"seed": sd, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    manifest = {"generator": "tools/motion/runtime/textures.py", "base_seed": seed,
                "colours": {"ground": "#%02X%02X%02X" % GROUND, "ink": "#%02X%02X%02X" % INK}, "files": files}
    (out / "textures.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def self_test() -> int:
    fails = 0

    def ok(name, cond):
        nonlocal fails
        print(("PASS " if cond else "FAIL ") + name, file=sys.stderr)
        fails += 0 if cond else 1

    a, b, c = render_all(BASE_SEED, small=True), render_all(BASE_SEED, small=True), render_all(BASE_SEED + 1, small=True)
    ok("same seed gives byte-identical output for every file", all(a[k][0] == b[k][0] for k in a))
    seeded = [k for k in a if k != "halftone.png"]
    ok("a different seed changes every seeded file", all(a[k][0] != c[k][0] for k in seeded))
    ok("grain tiles differ from each other", len({a[f"grain_{i}.png"][0] for i in range(8)}) == 8)
    ok("dust frames differ from each other", len({a[f"dust_{i}.png"][0] for i in range(12)}) == 12)
    ok("grain(seed) is a pure function", np.array_equal(grain(64, 3), grain(64, 3)) and not np.array_equal(grain(64, 3), grain(64, 4)))
    ok("tape(seed) is a pure function", _png(tape(901)) == _png(tape(901)) and _png(tape(901)) != _png(tape(902)))
    g = grain(128, 5)
    ok("grain is centred on 128", abs(float(g.mean()) - 128) < 2)
    hp = paper(128, 1)
    ok("paper tile is seamless (edge step close to an interior step)",
       float(np.abs(hp[:, 0].astype(int) - hp[:, -1]).mean()) < 3 * float(np.abs(hp[:, 1].astype(int) - hp[:, 0]).mean()) + 1)
    np_ = newsprint_paper(hp, 8).reshape(-1, 3).mean(0)
    ok("newsprint paper averages near #D8CDB6", all(abs(float(np_[i]) - GROUND[i]) < 12 for i in range(3)))
    d = np.asarray(dust(128, 501))
    ok("dust is transparent except specks", d.shape[2] == 4 and (d[..., 3] == 0).mean() > 0.9)
    h = halftone(64)
    ok("halftone has ink dots and white ground", int(h.min()) <= INK[0] + 2 and int(h.max()) == 255)
    print(json.dumps({"self_test": "pass" if not fails else "fail", "failures": fails}))
    return 1 if fails else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--self-test", action="store_true")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build", help="write the texture set")
    b.add_argument("--out", type=Path, default=OUT)
    b.add_argument("--seed", type=int, default=BASE_SEED)
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd == "build":
        m = build(a.out, a.seed)
        total = sum(f["bytes"] for f in m["files"].values())
        print(json.dumps({"out": str(a.out), "files": len(m["files"]), "bytes": total}))
        return 0
    ap.print_help()
    return 4


if __name__ == "__main__":
    sys.exit(main())
