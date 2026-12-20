#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pygments>=2.17", "pillow>=10"]
# ///
"""Render a code snippet as an image for a post that can't show code blocks (carousels, X posts, quote cards).

X Articles DO have real code blocks (Insert > Code; x-article-guide.md): put code there as text, not as a card.

  uv run tools/writing/posts/render_code_card.py <snippet.py> [<snippet.py> ..] --out-dir <dir> [--font-size 30] [--style github-dark]
                             [--caption "Simplified from motionre/fit.py. Full code: github.com/..."]

One PNG per snippet, named after it. Lines over 72 characters are refused: a feed or carousel shows images about
680 px wide, so a longer line renders too small to read on a phone. The snippet's first comment line is shown as the
card's title bar; a caption, when given, sits under the code.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
try:
    from pygments import highlight
    from pygments.formatters import ImageFormatter
    from pygments.lexers import get_lexer_for_filename
    from pygments.styles import get_style_by_name
except ImportError:  # pragma: no cover - optional [writing] extra
    highlight = ImageFormatter = get_lexer_for_filename = get_style_by_name = None

MAX_COLS = 72
BG = (14, 14, 14)
CARD = (22, 22, 24)
MONO = ["/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/SFNSMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]


def font(size):
    for f in MONO:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def render(src: Path, out: Path, size: int, style: str, caption: str | None):
    if highlight is None:
        raise RuntimeError("pygments is required for render_code_card (install: pip install 'content-studio[writing]')")
    lines = src.read_text().rstrip("\n").splitlines()
    long = [i + 1 for i, l in enumerate(lines) if len(l) > MAX_COLS]
    if long:
        raise SystemExit(f"{src.name}: lines {long} are over {MAX_COLS} characters; wrap them")
    title = lines[0].lstrip("# ").strip() if lines and lines[0].startswith("#") else src.stem
    body = "\n".join(lines[1:] if lines and lines[0].startswith("#") else lines)
    st = get_style_by_name(style)
    fmt = ImageFormatter(style=st, font_name="Menlo", font_size=size, line_numbers=False, image_pad=0,
                         line_pad=int(size * 0.35))
    tmp = out.with_suffix(".code.png")
    tmp.write_bytes(highlight(body, get_lexer_for_filename(src.name), fmt))
    code = Image.open(tmp).convert("RGB")
    tmp.unlink()
    pad, bar = int(size * 1.6), int(size * 2.2)
    cap_font, title_font = font(int(size * 0.7)), font(int(size * 0.75))
    cap_h = int(size * 1.8) if caption else 0
    w = max(code.width + 2 * pad, int(size * 0.62 * MAX_COLS) + 2 * pad)
    h = bar + code.height + 2 * pad + cap_h
    img = Image.new("RGB", (w + 2 * pad, h + 2 * pad), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([pad, pad, pad + w, pad + h - cap_h], radius=int(size * 0.6), fill=CARD)
    code_bg = code.getpixel((0, 0))
    d.rounded_rectangle([pad, pad + bar, pad + w, pad + h - cap_h], radius=int(size * 0.6), fill=code_bg)
    d.rectangle([pad, pad + bar, pad + w, pad + bar + int(size * 0.6)], fill=code_bg)
    for k, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        cx, cy, r = pad + int(size * 1.1) + k * int(size * 1.0), pad + bar // 2, int(size * 0.28)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    d.text((pad + int(size * 4.0), pad + bar // 2), title, font=title_font, fill=(200, 200, 200), anchor="lm")
    img.paste(code, (2 * pad, pad + bar + pad))
    if caption:
        d.text((pad + int(size * 0.2), pad + h - cap_h // 2), caption, font=cap_font, fill=(150, 150, 150), anchor="lm")
    img.save(out, optimize=True)
    return {"png": str(out), "size": f"{img.width}x{img.height}", "lines": len(lines)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("snippets", nargs="+")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--font-size", type=int, default=30)
    ap.add_argument("--style", default="github-dark")
    ap.add_argument("--caption")
    a = ap.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    print(json.dumps([render(Path(s), out / (Path(s).stem + ".png"), a.font_size, a.style, a.caption)
                      for s in a.snippets], indent=1))


if __name__ == "__main__":
    main()
