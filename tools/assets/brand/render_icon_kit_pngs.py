#!/usr/bin/env python3
"""Render an SVG icon kit (e.g. workspace/4-Resources/icon-kits/mochi-icons) to PNGs.

Usage:
  render_icon_kit_pngs.py <kit-dir> [--size 1024]

Reads <kit-dir>/svg/*.svg and writes <kit-dir>/png/<slug>.png (transparent, square,
Chrome-rendered so filters, gradients and clip paths match the browser) and
<kit-dir>/contact-sheet.png (every icon with its slug, on a light grey ground).
Needs Google Chrome and ImageMagick.
"""
import argparse
import glob
import os
import subprocess
import tempfile

CHROME = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def shot(svg_path, out, size, tmp):
    svg = open(svg_path).read()
    svg = svg.replace("<svg", f'<svg style="width:{size}px;height:{size}px;display:block"', 1)
    page = os.path.join(tmp, "p.html")
    open(page, "w").write("<!doctype html><html><head><style>html,body{margin:0;background:transparent}"
                          "</style></head><body>" + svg + "</body></html>")
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
                    f"--screenshot={out}", f"--window-size={size},{size}", f"file://{page}"],
                   check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kit")
    ap.add_argument("--size", type=int, default=1024)
    a = ap.parse_args()
    png_dir = os.path.join(a.kit, "png")
    os.makedirs(png_dir, exist_ok=True)
    pngs = []
    with tempfile.TemporaryDirectory() as tmp:
        for svg in sorted(glob.glob(os.path.join(a.kit, "svg", "*.svg"))):
            slug = os.path.splitext(os.path.basename(svg))[0]
            out = os.path.join(png_dir, f"{slug}.png")
            shot(svg, out, a.size, tmp)
            pngs.append(out)
    subprocess.run(["magick", "montage", "-label", "%t", "-font", "/System/Library/Fonts/Supplemental/Arial.ttf", "-pointsize", "18", *pngs,
                    "-geometry", "200x200+16+16", "-tile", "10x", "-background", "#EDEDED",
                    os.path.join(a.kit, "contact-sheet.png")], check=True)
    print(f"{len(pngs)} PNGs + contact sheet -> {a.kit}")


if __name__ == "__main__":
    main()
