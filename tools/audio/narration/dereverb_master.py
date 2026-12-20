#!/usr/bin/env python3
"""Dereverb a narration master with Sidon without moving its clock, clicking or inventing sound.

    dereverb_master.py <master.wav> <out.wav> [--speed 0.00205485] [--lufs -18]

Why: the ElevenLabs PVC carries the room of its training recordings (Sid 2026-10-13: "sounds a bit echoey"; tail
about -21 dB at 100 ms after word ends). `speech restore` (Sidon, CoreML, small) removes it, but on a whole file it
  - runs 0.2055% fast (linear drift, -535 ms after 261 s),
  - processes in 10 s blocks and leaves a 1-2 ms click near full scale at every block seam,
  - can invent a short vowel-like burst inside true silence (4:04 on the OpenAI-HF master).
So: split the master at pauses into phrases of at most 6 s, lay each phrase WITH 1.5 s of its neighbours either side in
its own 10 s slot (block seams fall in padding; a short phrase restored alone came back 15 dB down and toneless: "And it
did." on 2026-10-13), restore once, undo the speed error, cut each phrase back out and overlap-add it at its original
time with 20 ms crossfades, check every phrase against the original (level within 6 dB, spectral-envelope correlation
>= 0.55; healthy dereverbed phrases sit at -4..+1 dB and r 0.74-0.80; else that phrase keeps the original audio, reported), then gate: wherever the original is silent the output is, and no 20 ms frame may exceed the original by 3 dB. Level-matched to --lufs,
float WAV (peaks may exceed 0 dBFS before the final loudnorm). Prints the sync check (envelope lag per window).
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import argparse, json, re, subprocess, tempfile
import sys
from pathlib import Path
import numpy as np

SR = 48000
SLOT, PRE, MAXP, CTX = 10.0, 0.4, 6.0, 1.5  # each phrase restored with CTX s of real neighbours either side


from tools.shared.media import integrated_lufs as lufs  # noqa: E402


def load(p):
    return np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]), np.float32).copy()


def save(x, p, codec="pcm_f32le"):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", codec, str(p)],
                   input=x.astype(np.float32).tobytes(), check=True)


def frames_db(x, hop):
    n = len(x) // hop * hop
    return 10 * np.log10((x[:n].reshape(-1, hop) ** 2).mean(1) + 1e-12)


def phrases(x):
    """Cut points in pauses (10 ms frames under -45 dB re the 95th percentile, at least 60 ms long)."""
    f = frames_db(x, 480)
    quiet = f < np.percentile(f, 95) - 45
    pauses, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]:
                j += 1
            if j - i >= 6:
                pauses.append(((i + j) // 2) * 480)
            i = j
        else:
            i += 1
    cuts, start, total = [0], 0, len(x)
    lim = int(MAXP * SR)
    while total - start > lim:
        cands = [p for p in pauses if start < p <= start + lim]
        if cands:
            nxt = cands[-1]
        else:  # no pause inside the limit: cut at the quietest 10 ms frame
            a, b = start // 480 + 100, (start + lim) // 480
            nxt = (a + int(np.argmin(f[a:b]))) * 480
        cuts.append(nxt)
        start = nxt
    cuts.append(total)
    return list(zip(cuts, cuts[1:]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("master")
    ap.add_argument("out")
    ap.add_argument("--speed", type=float, default=0.00205485, help="Sidon's speed error (fraction fast)")
    ap.add_argument("--lufs", type=float, default=-18.0)
    a = ap.parse_args()
    x = load(a.master)
    segs = phrases(x)
    slot, pre = int(SLOT * SR), int(PRE * SR)
    ctx = int(CTX * SR)
    lay = np.zeros(slot * len(segs), np.float32)
    for k, (s, e) in enumerate(segs):
        a0, b0 = max(0, s - ctx), min(len(x), e + ctx)
        lay[k * slot + pre + (a0 - (s - ctx)): k * slot + pre + (a0 - (s - ctx)) + (b0 - a0)] = x[a0:b0]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        save(lay, tmp / "lay.wav", "pcm_s16le")
        subprocess.run(["speech", "restore", str(tmp / "lay.wav"), "-o", str(tmp / "rest.wav"), "--variant", "int8"],
                       check=True, capture_output=True)
        rate = SR * (1 - a.speed)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp / "rest.wav"), "-af", f"asetrate={rate:.4f},aresample={SR}",
                        "-ac", "1", "-c:a", "pcm_f32le", str(tmp / "fix.wav")], check=True)
        r = load(tmp / "fix.wav")
    r = np.pad(r, (0, max(0, len(lay) - len(r))))
    out = np.zeros_like(x)
    X = int(0.010 * SR)  # crossfade half-width
    fallback, stats = [], []
    for k, (s, e) in enumerate(segs):
        base = k * slot + pre + ctx  # where x[s] sits in the slot
        a0, b0 = max(0, s - X), min(len(x), e + X)
        # fine-align this phrase (Sidon adds a few ms of latency): envelope lag search +/- 30 ms
        ea, best = frames_db(x[s:e], 96), (-2, 0)
        for lag in range(-15, 16):
            eb = frames_db(r[base + lag * 96: base + lag * 96 + (e - s)], 96)
            n = min(len(ea), len(eb))
            c = np.corrcoef(ea[:n], eb[:n])[0, 1] if n > 10 else 0
            if c > best[0]:
                best = (c, lag)
        o = best[1] * 96
        piece = r[base + o - (s - a0): base + o + (b0 - s)].copy()
        orig = x[a0:b0]
        # phrase check: level and spectral envelope against the original (sync alone missed a destroyed phrase)
        lv = lambda z: 10 * np.log10(np.mean(z ** 2) + 1e-12)
        spec = lambda z: np.log10(np.abs(np.fft.rfft(z[: len(z) // 1024 * 1024].reshape(-1, 1024) * np.hanning(1024))).mean(0) + 1e-9)[:400]
        dl = lv(piece) - lv(orig)
        sc = float(np.corrcoef(spec(piece), spec(orig))[0, 1]) if len(orig) >= 2048 else 1.0
        stats.append((round(float(dl), 1), round(sc, 2)))
        if abs(dl) > 6 or sc < 0.55:
            fallback.append({"phrase": k, "start_s": round(s / SR, 2), "level_db": round(float(dl), 1), "spec_r": round(sc, 2)})
            piece = orig.copy()
        w = np.ones(len(piece), np.float32)
        if s - a0:
            w[: 2 * (s - a0)] = np.linspace(0, 1, 2 * (s - a0))
        if b0 - e:
            w[len(w) - 2 * (b0 - e):] = np.linspace(1, 0, 2 * (b0 - e))
        out[a0:b0] += piece * w
    # gate: silent in the original (20 ms frames under -55 dB re 95th pct) -> silent here, with 15 ms ramps
    hop = 960
    f = frames_db(x, hop)
    open_ = (f > np.percentile(f, 95) - 55).astype(np.float32)
    open_ = np.convolve(open_, np.ones(5), "same").clip(0, 1)  # hold 2 frames either side so tails and onsets survive
    mask = np.repeat(open_, hop)
    mask = np.pad(mask, (0, len(out) - len(mask)), constant_values=mask[-1] if len(mask) else 0)[: len(out)]
    ramp = int(0.015 * SR)
    mask = np.convolve(mask, np.ones(ramp) / ramp, "same")
    out *= mask
    # dereverb only removes energy: cap every 20 ms frame at the original's level + 3 dB (Sidon invented a 150 ms
    # vowel-like burst at 4:04.2 on the OpenAI-HF master), smoothed so the cap never clicks
    ro = np.sqrt(np.repeat((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(1), hop)) + 1e-7
    rd = np.sqrt(np.repeat((out[: len(out) // hop * hop].reshape(-1, hop) ** 2).mean(1), hop)) + 1e-7
    cap = np.minimum(1.0, ro * 10 ** (3 / 20) / rd)
    cap = np.convolve(np.pad(cap, (0, len(out) - len(cap)), constant_values=1.0), np.ones(ramp) / ramp, "same")
    out *= np.minimum(cap, 1.0)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "o.wav"
        save(out, t)
        g = a.lufs - lufs(t)
    out *= 10 ** (g / 20)
    save(out, a.out)
    # sync check: loudness-envelope lag vs the original, 5 s windows every 10 s
    ea, eb, lags = frames_db(x, 240), frames_db(out, 240), []
    for t0 in range(2, int(len(x) / SR) - 6, 10):
        i = t0 * 200
        s1 = ea[i:i + 1000]
        lags.append(5 * max(range(-20, 21), key=lambda l: np.corrcoef(s1, eb[i + l:i + l + 1000])[0, 1]))
    print(json.dumps({"out": a.out, "phrases": len(segs), "gain_db": round(float(g), 2), "peak_dbfs": round(float(20 * np.log10(np.abs(out).max())), 2),
                      "sync_lag_ms": sorted(set(lags)), "fallback_phrases": fallback,
                      "phrase_level_db": [min(d for d, _ in stats), max(d for d, _ in stats)], "phrase_spec_r_min": min(c for _, c in stats)}))


if __name__ == "__main__":
    main()
