"""Styleframe board: variants side by side at the moments that matter, for Sid to pick before anything is animated.

    build_board(title, rows, out_dir) -> (board.jpg, board.html)
    rows = [{"id": "A", "name": "Paper atlas, ink route", "note": "...", "frames": [(label, png_path), ...]}, ...]

Writes a single JPEG (for chat and quick looks) and a review page built with the review-page kit
(studio-plugin/references/review-pages, tools.review.review_page), with the images copied beside it. Tiles keep each
frame's own aspect (one tile height per board; 9:16 stills are never stretched to 16:9). A kit build or kit check
failure is printed to stderr, and board.html is then the unstyled source.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root


import html
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(n):
    for p in ("/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, n)
    return ImageFont.load_default()


def build_board(title: str, rows: list, out_dir: Path, tile_w: int = 640, matte=(128, 128, 128)):
    out_dir = Path(out_dir)
    (out_dir / "img").mkdir(parents=True, exist_ok=True)
    sizes = {}
    for r in rows:
        for _, p in r["frames"]:
            with Image.open(p) as f:
                sizes[str(p)] = f.size
    # one tile height for the board (16:9 boards as before: tile_w x 9/16); each tile is as wide as its own frame's
    # aspect at that height, so a portrait still is never squashed into a landscape box
    tile_h = tile_w if any(w < h for w, h in sizes.values()) else int(tile_w * 9 / 16)

    def width(p):
        w, h = sizes[str(p)]
        return max(1, round(tile_h * w / h))

    W = 260 + max(sum(width(p) + 16 for _, p in r["frames"]) for r in rows)
    H = 70 + len(rows) * (tile_h + 40)
    im = Image.new("RGB", (W, H), (22, 22, 22))
    d = ImageDraw.Draw(im)
    d.text((20, 20), title, fill=(240, 220, 160), font=_font(30))
    cards = []
    for i, r in enumerate(rows):
        y = 70 + i * (tile_h + 40)
        d.text((20, y + 10), r["id"], fill=(255, 255, 255), font=_font(54))
        d.text((20, y + 80), r["name"][:26], fill=(220, 220, 220), font=_font(20))
        figs = []
        x = 260
        for j, (label, p) in enumerate(r["frames"]):
            # alpha stills (overlays) sit on the same neutral matte the sheet and the critic use, not on black
            src = Image.open(p).convert("RGBA")
            flat = Image.alpha_composite(Image.new("RGBA", src.size, tuple(matte) + (255,)), src).convert("RGB")
            im.paste(flat.resize((width(p), tile_h), Image.LANCZOS), (x, y))
            d.text((x, y + tile_h + 6), label, fill=(190, 190, 190), font=_font(18))
            dest = out_dir / "img" / f"{r['id']}-{j}.png"
            flat.save(dest)
            figs.append(f'<figure><img src="img/{dest.name}" alt="{html.escape(r["id"])} {html.escape(label)}">'
                        f'<figcaption>{html.escape(label)}</figcaption></figure>')
            x += width(p) + 16
        cards.append(f'<section class="card"><h2>{html.escape(r["id"])} · {html.escape(r["name"])}</h2>'
                     f'<p>{html.escape(r.get("note", ""))}</p><div class="row">{"".join(figs)}</div></section>')
    jpg = out_dir / "board.jpg"
    im.save(jpg, quality=90)
    page = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            '<style>/* @kit */ .row{display:grid;grid-template-columns:repeat(3,1fr);gap:12px} img{width:100%;height:auto}'
            '</style></head>'
            f'<body><main><h1>{html.escape(title)}</h1>{"".join(cards)}</main></body></html>')
    src = out_dir / "board.src.html"
    src.write_text(page)
    built = out_dir / "board.html"
    try:
        plugin = plugin_root()
        if str(plugin.parent) not in sys.path:
            sys.path.insert(0, str(plugin.parent))
        from tools.review.review_page import build, problems
        bad = problems(page)   # `review_page.py check` reads the source, before the kit is inlined
        if bad:
            print(f"board.py: {src} fails the review-page kit check: {'; '.join(bad)}", file=sys.stderr)
        build(src, built)
    except (Exception, SystemExit) as e:  # review_page.build exits (SystemExit) on a page without the kit marker
        print(f"board.py: review-page kit build failed ({type(e).__name__}: {e}); {built} is the unstyled source",
              file=sys.stderr)
        shutil.copy(src, built)
    return jpg, built
