#!/usr/bin/env python3
"""Place Sid (from a black-background photo) onto a thumbnail background plate.

Why this exists: matting a photo shot on a light background and putting it on
a dark plate leaves light strands around the hair, which Sid rejected. The
working route is:
  1. Edit an approved likeness image so only its background becomes pure black
     (GPT Image 2 edit), and register that edit in the likeness ledger.
  2. Upscale it 4x with a non-generative upscaler (fal-ai/esrgan, face=False).
  3. Run this script.

Modes:
  lighten  Plate is dark wherever the subject sits; per-pixel max(plate, subject).
           No matte at all, so hair edges are exactly the photo's own.
  matte    Plate is busy or bright behind the subject. A matting model
           (`hyperframes remove-background`) cuts the subject from the black
           version, so any edge contamination is dark, not light.

Usage:
  compose_on_plate.py --plate bg.png --subject sid-black-4x.png --out plate.png
      [--mode lighten|matte] [--scale 1.2] [--src-x 0.5] [--dst-x 900]
      [--top 0.02] [--plate-offset 0,0] [--plate-size 1280x720]
      [--fade-left 160] [--darken 760,40,1180,760] [--darken-strength 0.8]

  --scale        subject height as a multiple of 720
  --src-x        horizontal subject centre in the source image (0-1)
  --dst-x        where that centre lands on the 1280 canvas
  --fade-left    lighten mode: px ramp that fades the photo's left edge
  --darken       ellipse x0,y0,x1,y1 on the plate darkened behind the subject
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import repo_root

import argparse
import os
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1280, 720


def plate(path, size, offset):
    pw, ph = size
    img = Image.open(path).convert("RGB").resize((pw, ph), Image.LANCZOS)
    canvas = Image.new("RGB", (W, H), (0, 0, 0))
    canvas.paste(img, offset)
    return canvas


def darken(img, box, strength, blur=60):
    if not box:
        return img
    m = Image.new("L", (W, H), 0)
    ImageDraw.Draw(m).ellipse(box, fill=255)
    m = np.asarray(m.filter(ImageFilter.GaussianBlur(blur))).astype(float)[..., None] / 255
    return Image.fromarray((np.asarray(img).astype(float) * (1 - strength * m)).clip(0, 255).astype("uint8"))


def place(img, scale, src_x, dst_x, top, mode="RGB"):
    sw, sh = img.size
    h = int(H * scale)
    w = int(sw * h / sh)
    img = img.resize((w, h), Image.LANCZOS)
    canvas = Image.new(mode, (W, H), (0, 0, 0, 0) if mode == "RGBA" else (0, 0, 0))
    canvas.paste(img, (-int(src_x * w - dst_x), -int(top * h)))
    return canvas


def _mattes_dir() -> str:
    try:
        from tools.thumbnails import studio_lib as _L

        return os.path.join(_L.compositing_dir(), ".mattes")
    except ImportError:
        from tools.shared.workspace_layout import resolve_layout

        return str(resolve_layout().banks_dir / "thumbnail-studio/likeness/compositing/.mattes")


def __getattr__(name: str):
    if name == "MATTES":
        return _mattes_dir()
    raise AttributeError(name)


def matte_of(subject):
    """Cut the subject from its black background (cached by file hash)."""
    import hashlib
    digest = hashlib.sha256(open(subject, "rb").read()).hexdigest()[:16]
    mattes = _mattes_dir()
    os.makedirs(mattes, exist_ok=True)
    cached = os.path.join(mattes, f"{digest}.png")
    if not os.path.exists(cached):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src.png")
            Image.open(subject).convert("RGB").save(src)
            subprocess.run(["hyperframes", "remove-background", src, "-o", cached], check=True, capture_output=True)
    return cached


def compose(plate_path, subject, mode="lighten", scale=1.2, src_x=0.5, dst_x=900, top=0.02,
            plate_offset=(0, 0), plate_size=(W, H), fade_left=160, darken_box=None, darken_strength=0.8):
    """Return (plate_only, composite, subject_alpha) as PIL RGB, PIL RGB, float array 0-1."""
    bg = darken(plate(plate_path, plate_size, plate_offset), darken_box, darken_strength)
    if mode == "lighten":
        subj = place(Image.open(subject).convert("RGB"), scale, src_x, dst_x, top)
        s = np.asarray(subj).astype(float)
        nz = np.where(s.max(axis=2).max(axis=0) > 12)[0]
        if fade_left and len(nz):
            x0 = nz[0]
            s *= np.clip((np.arange(W) - x0) / fade_left, 0, 1)[None, :, None]
        out = np.maximum(np.asarray(bg).astype(float), s)
        alpha = np.clip((s.max(axis=2) - 12) / 40, 0, 1)
        return bg, Image.fromarray(out.clip(0, 255).astype("uint8")), alpha
    subj = place(Image.open(matte_of(subject)).convert("RGBA"), scale, src_x, dst_x, top, mode="RGBA")
    out = bg.copy()
    out.paste(subj, (0, 0), subj)
    return bg, out, np.asarray(subj)[..., 3].astype(float) / 255


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plate", required=True)
    ap.add_argument("--subject", required=True, help="Sid on a pure black background (ledger-approved)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["lighten", "matte"], default="lighten")
    ap.add_argument("--scale", type=float, default=1.2)
    ap.add_argument("--src-x", type=float, default=0.5)
    ap.add_argument("--dst-x", type=int, default=900)
    ap.add_argument("--top", type=float, default=0.02)
    ap.add_argument("--plate-offset", default="0,0")
    ap.add_argument("--plate-size", default="1280x720")
    ap.add_argument("--fade-left", type=int, default=160)
    ap.add_argument("--darken", default="")
    ap.add_argument("--darken-strength", type=float, default=0.8)
    a = ap.parse_args()
    _, out, _ = compose(a.plate, a.subject, a.mode, a.scale, a.src_x, a.dst_x, a.top,
                        tuple(int(v) for v in a.plate_offset.split(",")),
                        tuple(int(v) for v in a.plate_size.split("x")),
                        a.fade_left, [int(v) for v in a.darken.split(",")] if a.darken else None,
                        a.darken_strength)
    out.save(a.out)
    print(a.out)


if __name__ == "__main__":
    main()
