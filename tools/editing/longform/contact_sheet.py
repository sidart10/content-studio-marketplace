#!/usr/bin/env python3
"""Tile frames from a video at given times into one contact sheet (left to right, red gutters).

    contact_sheet.py VIDEO OUT.png --cols 6 --width 320 T1 T2 ...

Used for frame-by-frame review of joins, page starts and ends, and flagged moments. No text is drawn
on the frames (this ffmpeg build has no drawtext), so keep the list of times next to the sheet.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import subprocess
import tempfile
from pathlib import Path


def sheet(video: str, out: str, times: list[float], cols: int = 6, width: int = 320) -> None:
    with tempfile.TemporaryDirectory() as d:
        for i, t in enumerate(times):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", video, "-frames:v", "1", "-vf", f"scale={width}:-2", f"{d}/f{i:03d}.png"], check=True)
        rows = (len(times) + cols - 1) // cols
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-pattern_type", "glob", "-i", f"{d}/f*.png", "-vf", f"tile={cols}x{rows}:padding=4:color=red", out], check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video"); ap.add_argument("out"); ap.add_argument("times", nargs="+", type=float)
    ap.add_argument("--cols", type=int, default=6); ap.add_argument("--width", type=int, default=320)
    a = ap.parse_args()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    sheet(a.video, a.out, a.times, a.cols, a.width)
