#!/usr/bin/env python3
"""Pull the outlier videos of reference channels and lay their thumbnails out for study.

For each channel handle: fetch the last N uploads (public data via yt-dlp),
compute the channel's median views, keep the top K by views, download those
thumbnails and label each with views and its multiple of the median.

Usage:
  collect_outlier_thumbnails.py --out ~/Pictures/thumbnail-research-YYYY-MM \
      mreflow nateherk rileybrownai mkbhd [--last 40] [--top 6]

Writes <out>/<handle>/<videoid>.jpg, <out>/outliers.json and
<out>/top-outlier-thumbnails.jpg. Study only: never copy a competitor's
thumbnail, layout or distinctive treatment (research-creator-content rule).
The multiple-of-median is our own outlier view, not a YouTube metric.
"""
import argparse
import json
import os
import statistics
import subprocess
import urllib.request

FONT = os.path.expanduser("~/Library/Fonts/Inter-Variable.ttf")


def uploads(handle, last):
    r = subprocess.run(["yt-dlp", "--flat-playlist", "--playlist-end", str(last), "--print",
                        "%(id)s\t%(view_count)s\t%(title)s", f"https://www.youtube.com/@{handle}/videos"],
                       capture_output=True, text=True)
    rows = []
    for line in r.stdout.splitlines():
        p = line.split("\t")
        if len(p) >= 3 and p[1].isdigit():
            rows.append((p[0], int(p[1]), p[2]))
    return rows


def fetch(vid, path):
    for name in ("maxresdefault", "hqdefault"):
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/{name}.jpg", timeout=20) as r:
                data = r.read()
            if len(data) > 5000:
                open(path, "wb").write(data)
                return True
        except Exception:
            continue
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("handles", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--last", type=int, default=40)
    ap.add_argument("--top", type=int, default=6)
    a = ap.parse_args()
    out = os.path.expanduser(a.out)
    os.makedirs(out, exist_ok=True)
    report, sheets = {}, []
    for h in a.handles:
        rows = uploads(h, a.last)
        if not rows:
            print(f"{h}: no uploads read")
            continue
        med = statistics.median(v for _, v, _ in rows)
        top = sorted(rows, key=lambda r: -r[1])[: a.top]
        os.makedirs(os.path.join(out, h.lower()), exist_ok=True)
        tiles = []
        for vid, views, title in top:
            p = os.path.join(out, h.lower(), f"{vid}.jpg")
            if not (os.path.exists(p) or fetch(vid, p)):
                continue
            t = p + ".tile.png"
            label = f"{views / 1e6:.1f}M views ({views / med:.1f}x median)"
            subprocess.run(["magick", p, "-resize", "480x270^", "-gravity", "center", "-extent", "480x270",
                            "-gravity", "south", "-background", "#111", "-fill", "white", "-font", FONT,
                            "-pointsize", "15", "-splice", "0x44", "-annotate", "+0+24", label,
                            "-annotate", "+0+6", title[:60].replace("%", "%%"), t], check=True)
            tiles.append(t)
        report[h] = {"median_views": med, "outliers": [
            {"id": v, "views": n, "x_median": round(n / med, 1), "title": t} for v, n, t in top]}
        if tiles:
            s = os.path.join(out, f"sheet-{h.lower()}.png")
            subprocess.run(["magick", "montage", "-font", FONT, *tiles, "-tile", f"{a.top}x", "-geometry", "+2+2", s],
                           check=True, capture_output=True)
            sheets.append(s)
        print(h, int(med), [(x[2][:40], round(x[1] / med, 1)) for x in top[:3]])
    json.dump(report, open(os.path.join(out, "outliers.json"), "w"), indent=1)
    if sheets:
        subprocess.run(["magick", *sheets, "-append", os.path.join(out, "top-outlier-thumbnails.jpg")], check=True)
        print(os.path.join(out, "top-outlier-thumbnails.jpg"))


if __name__ == "__main__":
    main()
