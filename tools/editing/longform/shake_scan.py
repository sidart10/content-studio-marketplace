#!/usr/bin/env python3
"""Rank the shots of a render by camera shake, to choose which ones to stabilise.

    shake_scan.py <render.mp4> <plan.json> [--out shake.json] [--top 15]

Frames are read at 160x90 grey, 30 fps. Global motion between neighbouring frames comes from phase correlation
(numpy FFT); shake is the jitter left after removing the smooth camera move (a 0.5 s moving average), as RMS pixels at
1920 wide. Deliberate pans score low; handheld wobble scores high. Each plan event with kind "clip" is one shot
(fields: start, seconds, source). Cards and photos are skipped. Needs numpy and ffmpeg. Reads only; writes the JSON.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import subprocess
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("render")
ap.add_argument("plan")
ap.add_argument("--out", default="shake.json")
ap.add_argument("--top", type=int, default=15)
a = ap.parse_args()

W, H, FPS = 160, 90, 30
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", a.render, "-vf", f"fps={FPS},scale={W}:{H},format=gray", "-f", "rawvideo", "-"],
                     capture_output=True, check=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.float32)
win = np.outer(np.hanning(H), np.hanning(W)).astype(np.float32)


def shift(f0, f1):
    A, B = np.fft.fft2(f0 * win), np.fft.fft2(f1 * win)
    R = A * np.conj(B)
    R /= np.abs(R) + 1e-6
    c = np.fft.ifft2(R).real
    y, x = np.unravel_index(np.argmax(c), c.shape)
    return (x if x < W // 2 else x - W), (y if y < H // 2 else y - H)


d = np.array([shift(fr[i], fr[i + 1]) for i in range(len(fr) - 1)], np.float32)   # px per frame at 160 wide
plan = json.load(open(a.plan))
rows = []
k = FPS // 2
for e in plan["events"]:
    if e.get("kind") != "clip":
        continue
    i0, i1 = int(e["start"] * FPS) + 3, int((e["start"] + e["seconds"]) * FPS) - 3   # skip frames at the cuts
    seg = d[i0:i1]
    if len(seg) < k * 2:
        continue
    path = np.cumsum(seg, axis=0)
    smooth = np.stack([np.convolve(path[:, j], np.ones(k) / k, mode="same") for j in (0, 1)], 1)
    jit = (path - smooth)[k:-k] * (1920 / W)
    rows.append({"start": round(e["start"], 2), "source": e.get("source"), "source_in": e.get("source_in"),
                 "seconds": e["seconds"], "shake_px": round(float(np.sqrt((jit ** 2).sum(1).mean())), 1),
                 "pan_px_per_s": round(float(np.abs(seg.mean(0)).sum() * FPS * 1920 / W), 1)})
rows.sort(key=lambda r: -r["shake_px"])
json.dump(rows, open(a.out, "w"), indent=1)
for r in rows[:a.top]:
    m, s = divmod(r["start"], 60)
    print(f"{int(m)}:{s:04.1f}  shake {r['shake_px']:6.1f}px  pan {r['pan_px_per_s']:6.1f}px/s  {r['source']} @{r['source_in']}")
