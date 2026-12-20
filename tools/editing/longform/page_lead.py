#!/usr/bin/env python3
"""Find how long a rendered page stays on its first (usually empty-paper) frame.

    page_lead.py RENDER.mp4 [...]   -> seconds until the picture first changes, or None

Page prep trims this blank lead-in when a page follows A-roll, so the A-roll holds instead of
flashing empty paper. A frame counts as changed when at least 6 pixels of a 192x108 grey proxy
differ from frame 0 by more than 30 levels. Only trim pages known to open on empty paper.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import subprocess
import sys


def frames(path: str, secs: float = 3.0, w: int = 192, h: int = 108):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-t", str(secs), "-vf", f"scale={w}:{h},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    n = w * h
    return [b[i:i + n] for i in range(0, len(b) - n + 1, n)]


def lead(path: str, fps: float = 30.0):
    fr = frames(path)
    if not fr: return None
    f0 = fr[0]
    for i, f in enumerate(fr):
        if sum(1 for a, b in zip(f0, f) if abs(a - b) > 30) >= 6: return i / fps
    return None


if __name__ == "__main__":
    for p in sys.argv[1:]: print(p.split("/")[-1], lead(p))
