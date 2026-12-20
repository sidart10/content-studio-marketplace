#!/usr/bin/env python3
"""Fill the dead pauses in a narration master with the voice's own room tone and fade their edges.

ElevenLabs renders <break> pauses, and build_narration_master.py joins chunks with, true silence (about -90 dB or
digital zero), while the read itself carries a steady floor of hiss and hum. Each pause therefore switches that floor
off and on: a small dropout ("little gaps") and, where it switches back on, a click 30-60 ms before the next word
("little pops"). Scene cuts land on sentence starts, so every cut carried one (Elon 2008 Part 2 v06, Sid 2026-10-23:
"little pops, little weird noises, or little gaps, just when we are transitioning from one scene to another").

For every run of at least 30 ms below -75 dB this fades the voice out over 20 ms into the run and in over 10 ms out of
it, and lays noise shaped to the read's own floor (spectrum and level measured from its quietest live frames) across
the run with complementary equal-power ramps. Length and word timings are unchanged.

    smooth_pauses.py <narration-master.wav> [--out <wav>]   # default: in place, original kept as *.unsmoothed.wav
    smooth_pauses.py <narration-master.wav> --check         # exit 1 if any dead pause is left (a master made before this)
    smooth_pauses.py --self-test
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 48000
DEAD_DB, MIN_DEAD_S, FADE_OUT_S, FADE_IN_S = -75.0, 0.030, 0.020, 0.010


def frame_db(x: np.ndarray, hop: int) -> np.ndarray:
    n = len(x) // hop
    return 20 * np.log10(np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-12)


def dead_runs(x: np.ndarray, sr: int = SR) -> list[tuple[int, int]]:
    hop = int(0.002 * sr)
    dead = np.r_[frame_db(x, hop) < DEAD_DB, False].astype(np.int8)
    d = np.diff(np.r_[0, dead])
    st, en = np.where(d == 1)[0], np.where(d == -1)[0]
    return [(a * hop, min(len(x), b * hop)) for a, b in zip(st, en) if (b - a) * hop >= MIN_DEAD_S * sr]


def room_tone(x: np.ndarray, n: int, sr: int = SR, seed: int = 7) -> np.ndarray:
    """Noise of length n shaped like the read's floor: the mean spectrum of its quietest live 20 ms frames."""
    hop, nfft = int(0.02 * sr), 1024
    db = frame_db(x, hop)
    live = np.where(db > DEAD_DB + 5)[0]
    if len(live) < 10:
        return np.zeros(n)
    floor = live[db[live] <= np.percentile(db[live], 8)]
    win = np.hanning(nfft)
    mags = [np.abs(np.fft.rfft(x[i * hop: i * hop + nfft] * win)) for i in floor if i * hop + nfft <= len(x)]
    mag = np.mean(mags, axis=0)
    level = np.sqrt(np.mean([np.mean(x[i * hop:(i + 1) * hop] ** 2) for i in floor]))
    w = np.random.default_rng(seed).standard_normal(n)
    W = np.fft.rfft(w)
    W *= np.interp(np.linspace(0, 1, len(W)), np.linspace(0, 1, len(mag)), mag)
    t = np.fft.irfft(W, n)
    return t * (level / (np.sqrt(np.mean(t ** 2)) + 1e-12)) * 10 ** (-3 / 20)   # 3 dB under the floor: felt, not heard


def smooth(x: np.ndarray, sr: int = SR) -> tuple[np.ndarray, int]:
    y = x.astype(np.float64).copy()
    runs = dead_runs(y, sr)
    tone = room_tone(y, len(y), sr)
    fo, fi = int(FADE_OUT_S * sr), int(FADE_IN_S * sr)
    for a, b in runs:
        env = np.zeros(len(y))
        a0, b1 = max(0, a - fo), min(len(y), b + fi)
        env[a:b] = 1
        if a > 0:
            r = np.linspace(0, np.pi / 2, a - a0)
            y[a0:a] *= np.cos(r)
            env[a0:a] = np.sin(r)
        if b < len(y):
            r = np.linspace(0, np.pi / 2, b1 - b)
            y[b:b1] *= np.sin(r)
            env[b:b1] = np.cos(r)
        y[a0:b1] += tone[a0:b1] * env[a0:b1]
    return y, len(runs)


def load(p: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(SR), "-f", "f64le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float64)


def save(y: np.ndarray, p: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f64le", "-ac", "1", "-ar", str(SR), "-i", "-", "-c:a", "pcm_s24le",
                    str(p)], input=y.astype(np.float64).tobytes(), check=True)


def self_test() -> int:
    rng = np.random.default_rng(1)
    t = np.arange(SR) / SR
    floor = 0.002 * rng.standard_normal(SR)
    x = 0.3 * np.sin(2 * np.pi * 220 * t) + floor
    x[20000:30000] = 0.0                       # a dead pause with a hard edge on both sides
    y, n = smooth(x)
    hop = int(0.002 * SR)
    gap_db = frame_db(y[20500:29500], hop).min()
    step_in = abs(y[30000] - y[29999])
    ok = n == 1 and len(y) == len(x) and gap_db > DEAD_DB and step_in < 0.02 and abs(y[40000] - x[40000]) < 1e-12
    print(json.dumps({"runs": n, "gap_min_db": round(float(gap_db), 1), "step_at_restart": round(float(step_in), 4),
                      "speech_untouched": bool(abs(y[40000] - x[40000]) < 1e-12), "passed": bool(ok)}))
    return 0 if ok else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("master", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--check", action="store_true", help="report dead pauses without changing anything")
    a = ap.parse_args()
    x = load(a.master)
    if a.check:
        runs = dead_runs(x)
        print(json.dumps({"master": str(a.master), "dead_pauses": len(runs),
                          "first": [round(r[0] / SR, 2) for r in runs[:8]]}))
        return 1 if runs else 0
    y, n = smooth(x)
    out = a.out or a.master
    if out == a.master:
        bak = a.master.with_name(a.master.stem + ".unsmoothed.wav")
        if not bak.exists():
            shutil.copy2(a.master, bak)
    save(y, out)
    print(json.dumps({"out": str(out), "pauses_filled": n, "seconds": round(len(y) / SR, 3)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
