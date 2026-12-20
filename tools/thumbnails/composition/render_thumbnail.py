#!/usr/bin/env python3
"""Render 1280x720 thumbnail HTML files to PNG and build a phone-size review sheet.

Usage:
  render_thumbnail.py <file.html> [<file.html> ...] [--sheet sheet.png]

Each HTML renders to a PNG beside it. The sheet shows every thumbnail at
640x360 next to a 168x94 copy, roughly what a phone feed shows. Needs Google
Chrome and ImageMagick (`magick`). Fonts and images are loaded from file://
paths inside the HTML.
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse
import os
import subprocess
import sys
import tempfile

CHROME = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def render(html: str) -> str:
    html = os.path.abspath(html)
    png = os.path.splitext(html)[0] + ".png"
    from tools.thumbnails import studio_lib as L
    return L.chrome_screenshot(["--allow-file-access-from-files", "--hide-scrollbars", "--window-size=1280,720",
                                "--virtual-time-budget=3000", f"file://{html}"], png)


def sheet(pngs: list[str], out: str) -> None:
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, png in enumerate(pngs):
            big, small, row = (os.path.join(tmp, f"{i}-{n}.png") for n in ("l", "s", "r"))
            subprocess.run(["magick", png, "-resize", "640x360", big], check=True)
            subprocess.run(["magick", png, "-resize", "168x94", "-background", "white", "-gravity", "center",
                            "-extent", "200x360", small], check=True)
            subprocess.run(["magick", big, small, "+append", row], check=True)
            rows.append(row)
        subprocess.run(["magick", *rows, "-append", out], check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html", nargs="+")
    ap.add_argument("--sheet")
    a = ap.parse_args()
    if not os.path.exists(CHROME):
        print(f"Chrome not found at {CHROME}; set CHROME_BIN", file=sys.stderr)
        return 2
    pngs = [render(h) for h in a.html]
    for p in pngs:
        print(p)
    if a.sheet:
        sheet(pngs, a.sheet)
        print(a.sheet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
