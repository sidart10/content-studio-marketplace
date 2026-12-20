#!/usr/bin/env python3
"""Give a re-rendered page the exact timing of the clip the edit actually used.

Edits often retime a page render (trimmed heads, held frames, dropped frames). A portrait or patched re-render
of the same page has the same timeline as the original render but not the edit's retiming. This maps every frame
of the edit clip to its frame in the original render (global thumbnail match), then writes the same frame
sequence from the new render. The result lines up with the master frame for frame.

  python3 retime_like.py --original page.mp4 --edit-clip page--v20.mp4 --new page-9x16.mp4 --out page-9x16--v20.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
from collections import OrderedDict
from pathlib import Path

import numpy as np

FPS = "30000/1001"
BAD = 3.0   # mean grey-level error (0-255) above which a frame is a dissolve, not the page


def size(p: Path) -> tuple[int, int]:
    w, h = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(p)],
                          capture_output=True, text=True, check=True).stdout.strip().splitlines()[0].split(",")
    return int(w), int(h)


def frames(p: Path, w: int, h: int, fmt: str = "gray"):
    c = 1 if fmt == "gray" else 3
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(p), "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", fmt, "-"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = w * h * c
    while True:
        b = proc.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w, c)


def match(original: Path, edit_clip: Path) -> tuple[list[int], list[float]]:
    tw, th = 96, 54
    src = np.stack([f[..., 0].astype(np.float32).ravel() for f in frames(original, tw, th)])
    idx, err = [], []
    for f in frames(edit_clip, tw, th):
        e = np.abs(src - f[..., 0].astype(np.float32).ravel()).mean(1)
        j = int(np.argmin(e))
        idx.append(j)
        err.append(float(e[j]))
    # frames that match nothing well (a dissolve to or from A-roll) take the nearest well-matched frame,
    # otherwise they jump to whatever page frame happens to be closest in pixels
    good = [i for i, x in enumerate(err) if x <= BAD]
    if good:
        for i, x in enumerate(err):
            if x > BAD:
                idx[i] = idx[min(good, key=lambda g: (abs(g - i), g))]
    return idx, err


def write(new: Path, idx: list[int], out: Path) -> None:
    w, h = size(new)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", FPS, "-i", "-",
                            "-vf", "format=yuv420p", "-c:v", "libx264", "-crf", "12", "-preset", "slow", "-an", str(out)], stdin=subprocess.PIPE)
    cache: OrderedDict[int, bytes] = OrderedDict()
    gen, pos = frames(new, w, h, "rgb24"), -1
    for j in idx:
        if j not in cache:
            if j <= pos:   # went back further than the cache: start the decoder again
                gen, pos = frames(new, w, h, "rgb24"), -1
            for f in gen:
                pos += 1
                cache[pos] = f.tobytes()
                if len(cache) > 120:
                    cache.popitem(last=False)
                if pos == j:
                    break
        enc.stdin.write(cache[j])
    enc.stdin.close()
    enc.wait()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--original", required=True, type=Path, help="the page render the edit clip was made from")
    ap.add_argument("--edit-clip", required=True, type=Path, help="the retimed clip on the edit timeline")
    ap.add_argument("--new", required=True, type=Path, help="the re-render (same timeline as --original)")
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    idx, err = match(a.original, a.edit_clip)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    write(a.new, idx, a.out)
    receipt = {"original": str(a.original), "edit_clip": str(a.edit_clip), "new": str(a.new), "out": str(a.out), "frames": len(idx),
               "match_error_mean": round(sum(err) / len(err), 3), "match_error_max": round(max(err), 3),
               "unmatched_frames": sum(1 for x in err if x > BAD), "backsteps": sum(1 for x, y in zip(idx, idx[1:]) if y < x)}
    a.out.with_suffix(".retime.json").write_text(json.dumps(receipt, indent=1) + "\n")
    print(json.dumps(receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
