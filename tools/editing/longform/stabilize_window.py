#!/usr/bin/env python3
"""Gentle handheld stabilisation of one source window, rendered as a new ProRes file (the source is only read).

    stabilize_window.py <source> <in_s> <out_s> <out.mov> [--zoom 1.10] [--smooth 0.2] [--fps 30000/1001] [--handle 1.0]

Why not Resolve's Stabilize(): the scripting API can switch it on but cannot set its crop or strength, and the default
zooms 1.5-1.8x into close-ups. Here the crop is fixed and small, and only the wobble is removed:
1. Global translation per frame from phase correlation on 480x270 grey frames (sub-pixel by parabolic fit).
2. The camera path is smoothed with a Gaussian (sigma = --smooth seconds), so deliberate pans and walks stay.
3. Each frame is shifted by (smooth - actual), clamped to what the zoom margin allows, and scaled by --zoom.
Translation only (no rotation); the margin clamp means a big jolt is reduced, never filled with black.
The window gets --handle seconds of handle on both sides, like the phone windows, so the edit can trim freely;
the output keeps the source's audio. Needs numpy, Pillow, ffmpeg.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

import argparse
import json
import subprocess
import sys
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("a", type=float); ap.add_argument("b", type=float); ap.add_argument("out")
ap.add_argument("--zoom", type=float, default=1.10)
ap.add_argument("--smooth", type=float, default=0.2)
ap.add_argument("--fps", default="30000/1001")
ap.add_argument("--handle", type=float, default=1.0)
ap.add_argument("--measure", action="store_true", help="only report the window's jitter; render nothing")
a = ap.parse_args()

W, H = 1920, 1080
s0 = max(0.0, a.a - a.handle)
dur = a.b + a.handle - s0
num, den = (int(x) for x in a.fps.split("/")) if "/" in a.fps else (int(a.fps), 1)
fps = num / den
# 1. motion, from small grey frames (pass 1; memory stays small even for long windows)
sw, sh = 480, 270
dec = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(s0), "-t", str(dur), "-i", a.src, "-vf", f"fps={a.fps},scale={sw}:{sh},format=gray",
                      "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
small = np.frombuffer(dec, np.uint8).reshape(-1, sh, sw).astype(np.float32)
n = len(small)
win = np.outer(np.hanning(sh), np.hanning(sw)).astype(np.float32)


def peak(c, i, n_):
    l, m, r = c[(i - 1) % n_], c[i], c[(i + 1) % n_]
    d = l - 2 * m + r
    return 0.0 if d == 0 else 0.5 * (l - r) / d


def shift(f0, f1):
    R = np.fft.fft2(f0 * win) * np.conj(np.fft.fft2(f1 * win))
    c = np.fft.ifft2(R / (np.abs(R) + 1e-6)).real
    y, x = np.unravel_index(np.argmax(c), c.shape)
    dx = x + peak(c[y, :], x, sw); dy = y + peak(c[:, x], y, sh)
    return (dx if dx < sw / 2 else dx - sw), (dy if dy < sh / 2 else dy - sh)


d = np.array([(0.0, 0.0)] + [shift(small[i], small[i + 1]) for i in range(n - 1)]) * (W / sw)
path = -np.cumsum(d, axis=0)             # where the camera content has moved to, in output pixels

# 2. smooth path (Gaussian, edge-padded)
sig = max(1.0, a.smooth * fps)
k = np.arange(-int(3 * sig), int(3 * sig) + 1)
g = np.exp(-0.5 * (k / sig) ** 2); g /= g.sum()
pad = len(k) // 2
smooth = np.stack([np.convolve(np.pad(path[:, j], pad, mode="edge"), g, mode="valid") for j in (0, 1)], 1)

# 3. correction, clamped to the zoom margin
mx, my = (a.zoom - 1) * W / 2 / a.zoom, (a.zoom - 1) * H / 2 / a.zoom
corr = smooth - path
corr[:, 0] = np.clip(corr[:, 0], -mx, mx); corr[:, 1] = np.clip(corr[:, 1], -my, my)
clamped = int(((np.abs(smooth - path) > [mx, my]).any(1)).sum())

if a.measure:
    print(json.dumps({"src": a.src, "window": [a.a, a.b], "jitter_px": round(float(np.sqrt(((path - smooth) ** 2).sum(1).mean())), 1)}))
    sys.exit(0)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", a.fps, "-i", "-",
                        "-ss", str(s0), "-t", str(dur), "-i", a.src, "-map", "0:v", "-map", "1:a?", "-c:v", "prores_ks", "-profile:v", "2",
                        "-pix_fmt", "yuv422p10le", "-c:a", "pcm_s16le", "-shortest", a.out], stdin=subprocess.PIPE)
z = a.zoom
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(s0), "-t", str(dur), "-i", a.src, "-vf", f"fps={a.fps},scale={W}:{H}",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
for k in range(n):   # pass 2: one full frame at a time
    buf = dec.stdout.read(W * H * 3)
    if len(buf) < W * H * 3:
        break
    f = np.frombuffer(buf, np.uint8).reshape(H, W, 3); cx, cy = corr[k]
    # output pixel (u,v) samples input at ((u - W/2)/z + W/2 - cx, (v - H/2)/z + H/2 - cy)
    coeffs = (1 / z, 0, W / 2 - W / 2 / z - cx, 0, 1 / z, H / 2 - H / 2 / z - cy)
    enc.stdin.write(Image.fromarray(f).transform((W, H), Image.AFFINE, coeffs, resample=Image.BICUBIC).tobytes())
enc.stdin.close(); enc.wait(); dec.stdout.close(); dec.wait()
jit_before = float(np.sqrt(((path - smooth) ** 2).sum(1).mean()))
jit_after = float(np.sqrt(((path + corr - smooth) ** 2).sum(1).mean()))
print(json.dumps({"out": a.out, "frames": n, "src_window": [round(s0, 3), round(s0 + dur, 3)], "handle_s": a.handle,
                  "zoom": z, "smooth_s": a.smooth, "jitter_px_before": round(jit_before, 1), "jitter_px_after": round(jit_after, 1),
                  "frames_at_margin": clamped}))
