#!/usr/bin/env python3
"""Mix the narration master with page SFX buses, sample-accurately (numpy; no ffmpeg filter graph).

    mix_master_sfx.py <master.wav> <out.wav> '[["<sfx.wav>", start_s, max_dur_s], ...]'

Output: 48 kHz stereo float, same length as the master. No loudness change (normalise afterwards).
"""
import json, subprocess, sys
import numpy as np

SR = 48000


def load(p):
    b = subprocess.check_output(["ffmpeg", "-v", "error", "-i", p, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"])
    return np.frombuffer(b, np.float32).reshape(-1, 2).copy()


master, out, items = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
mix = load(master)
for path, t, d in items:
    x = load(path)[: int(round(d * SR))]
    s = int(round(t * SR))
    e = min(len(mix), s + len(x))
    if e > s:
        mix[s:e] += x[: e - s]
pk = float(np.abs(mix).max())
if pk > 0.98:
    mix *= 0.98 / pk
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-c:a", "pcm_s24le", out],
               input=mix.astype(np.float32).tobytes(), check=True)
