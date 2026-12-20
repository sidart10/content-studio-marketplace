#!/usr/bin/env python3
"""Build or extend the third-party logo kit (workspace/4-Resources/third-party-logos).

Each row of <kit>/brands.tsv is: slug<TAB>display name<TAB>source id<TAB>brand hex
  source id = a @lobehub/icons-static-svg icon name (MIT), or "si:<slug>" for simple-icons (CC0).
Manually sourced brands (e.g. official favicons) are added to manifest.json by hand
with their source URL and sha256, then rendered with --only.

Usage:
  build_logo_kit.py <kit-dir> [--download] [--only slug ...]

--download  fetch the SVGs listed in brands.tsv (mono, color, wordmark, brand-color);
            with --only, fetch just those slugs
Rendering always writes, per brand, transparent 1024 px PNGs:
  <slug>-color, <slug>-white, <slug>-black, <slug>-tile (app-icon style),
  <slug>-wordmark-black / -white (trimmed) when a wordmark exists.
Needs Google Chrome and ImageMagick. Marks remain their owners' trademarks:
use them only to name the product being discussed (nominative use).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import urllib.request

LOBE = "https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@{v}/icons/{name}.svg"
SIMPLE = "https://cdn.jsdelivr.net/npm/simple-icons@latest/icons/{name}.svg"
LOBE_VERSION = "1.95.1"
CHROME = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
LIGHT_BRANDS = {"#FFD21E", "#F9C80E"}


def get(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            data = r.read()
        return data if data.lstrip().startswith(b"<svg") else None
    except Exception:
        return None


def download(kit, manifest, only=None):
    for line in open(os.path.join(kit, "brands.tsv")):
        if not line.strip() or line.startswith("#"):
            continue
        slug, name, src, hexc = line.rstrip("\n").split("\t")
        if only and slug not in only:
            continue
        os.makedirs(os.path.join(kit, slug), exist_ok=True)
        files = {}
        variants = [("", "mono")] if src.startswith("si:") else [("", "mono"), ("-color", "color"), ("-text", "wordmark"), ("-brand-color", "brand-color")]
        for suffix, key in variants:
            url = SIMPLE.format(name=src[3:]) if src.startswith("si:") else LOBE.format(v=LOBE_VERSION, name=src + suffix)
            data = get(url)
            if data:
                open(os.path.join(kit, slug, f"{key}.svg"), "wb").write(data)
                files[key] = {"source": url, "sha256": hashlib.sha256(data).hexdigest()}
        lic = "simple-icons (CC0)" if src.startswith("si:") else f"@lobehub/icons-static-svg {LOBE_VERSION} (MIT)"
        manifest[slug] = {"name": name, "brand_hex": "#" + hexc, "files": files,
                          "license": f"Icon SVG: {lic}. Marks are trademarks of their owners; editorial/nominative use only."}
        print(slug, sorted(files))


def svg_inline(path):
    t = open(path).read()
    t = re.sub(r"<\?xml[^>]*\?>", "", t)
    t = re.sub(r'\swidth="[^"]*"', "", t, count=1)
    t = re.sub(r'\sheight="[^"]*"', "", t, count=1)
    return t.replace("<svg", '<svg style="width:100%;height:100%"', 1)


def shot(html, out, w, h, tmp):
    page = os.path.join(tmp, "p.html")
    open(page, "w").write("<!doctype html><html><head><style>html,body{margin:0;background:transparent}</style></head><body>" + html + "</body></html>")
    subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", "--default-background-color=00000000",
                    f"--screenshot={out}", f"--window-size={w},{h}", f"file://{page}"], check=True, capture_output=True)


def box(inner, color, px, size=1024):
    return (f'<div style="width:{size}px;height:{size}px;display:flex;align-items:center;justify-content:center">'
            f'<div style="width:{px}px;height:{px}px;color:{color};fill:{color}">{inner}</div></div>')


def render(kit, slug, entry, tmp):
    d = os.path.join(kit, slug)
    f = entry["files"]
    mono = os.path.join(d, "mono.svg") if "mono" in f else None
    col = os.path.join(d, "color.svg") if "color" in f else None
    hexc = entry["brand_hex"]
    if col:
        shot(box(svg_inline(col), "#000", 900), os.path.join(d, f"{slug}-color.png"), 1024, 1024, tmp)
    elif mono:
        shot(box(svg_inline(mono), hexc, 900), os.path.join(d, f"{slug}-color.png"), 1024, 1024, tmp)
    if mono:
        shot(box(svg_inline(mono), "#fff", 900), os.path.join(d, f"{slug}-white.png"), 1024, 1024, tmp)
        shot(box(svg_inline(mono), "#000", 900), os.path.join(d, f"{slug}-black.png"), 1024, 1024, tmp)
    if col or mono:
        if col:
            bg, inner = "#ffffff", box(svg_inline(col), "#000", 560, 880)
        else:
            bg = hexc
            inner = box(svg_inline(mono), "#000" if hexc.upper() in LIGHT_BRANDS else "#fff", 560, 880)
        tile = (f'<div style="width:1024px;height:1024px;display:flex;align-items:center;justify-content:center">'
                f'<div style="width:880px;height:880px;border-radius:200px;background:{bg};box-shadow:0 0 0 2px rgba(0,0,0,.06)">{inner}</div></div>')
        shot(tile, os.path.join(d, f"{slug}-tile.png"), 1024, 1024, tmp)
    if "wordmark" in f:
        t = svg_inline(os.path.join(d, "wordmark.svg")).replace('style="width:100%;height:100%"', 'style="width:1600px;height:auto"', 1)
        for name, c in (("wordmark-black", "#000"), ("wordmark-white", "#fff")):
            out = os.path.join(d, f"{slug}-{name}.png")
            shot(f'<div style="width:1700px;padding:50px;color:{c};fill:{c}">{t}</div>', out, 1700, 1400, tmp)
            subprocess.run(["magick", out, "-trim", "+repage", out], check=True)


def contact_sheet(kit, manifest):
    font = os.path.expanduser("~/Library/Fonts/Inter-Variable.ttf")
    with tempfile.TemporaryDirectory() as tmp:
        tiles = []
        for slug in sorted(manifest):
            t = os.path.join(kit, slug, f"{slug}-tile.png")
            if not os.path.exists(t):
                continue
            o = os.path.join(tmp, f"{slug}.png")
            subprocess.run(["magick", "-size", "220x250", "xc:#e9e6df", "(", t, "-resize", "200x200", ")",
                            "-gravity", "north", "-geometry", "+0+6", "-composite", "-font", font, "-pointsize", "16",
                            "-fill", "black", "-gravity", "south", "-annotate", "+0+8", slug, o], check=True)
            tiles.append(o)
        subprocess.run(["magick", "montage", "-font", font, *tiles, "-tile", "10x", "-geometry", "+3+3",
                        os.path.join(kit, "logo-kit-tiles.png")], check=True, capture_output=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kit")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    kit = os.path.abspath(a.kit)
    mpath = os.path.join(kit, "manifest.json")
    manifest = json.load(open(mpath)) if os.path.exists(mpath) else {}
    if a.download:
        download(kit, manifest, a.only)
        json.dump(manifest, open(mpath, "w"), indent=1)
    with tempfile.TemporaryDirectory() as tmp:
        for slug, entry in manifest.items():
            if a.only and slug not in a.only:
                continue
            render(kit, slug, entry, tmp)
            print("rendered", slug)
    contact_sheet(kit, manifest)


if __name__ == "__main__":
    main()
