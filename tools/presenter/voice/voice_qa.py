#!/usr/bin/env python3
"""Check a narration folder for the echoey, hissy take Sid hears as "not my professional voice".

    voice_qa.py <narration-dir> [<narration-dir> ...] [--json]

Every chunk is the same PVC (Sid - PVC (Oct 2026), eleven_multilingual_v2, natural-brisk) according to ElevenLabs'
own history, yet some stitched runs come out with longer reverb-like tails between words and about twice the
4-8 kHz hiss. Sid heard it on How AI learns Shorts 4, 6 and 8 (2026-11-13: "the echo that always appears in these
kinds of voices you generate", "This is not the professional audio that we have for videos 1 or 2") and not on
1, 2, 3, 5 and 7. Measured on those eight runs:

    good (1, 2, 3, 5, 7)  tail_band 0.223-0.242  hiband 0.004-0.005
    bad  (4, 6, 8)        tail_band 0.273-0.285  hiband 0.009-0.010

tail_band: share of 10 ms frames sitting 20-45 dB under the loud speech (tails, room, reverb).
hiband:    share of energy above 4 kHz.
level_drift: p90 level of the first third of speech frames (within 40 dB of the loud speech) minus p90 of the last
           third, in dB. Some story-lively reads fade over the read (How Anthropic began Part 8, seed 53: -16.9 to
           -36.3 dB); of 65 runs measured 2026-11-29, the 11 faders drift 11.5-16.9 dB and every other run, every
           take Sid approved by ear included, sits within 6.0 dB (issue #86). A fader also scores tail_band 0.33 or
           more, because its quiet speech lands in that band, so it reads as echo.
A run passes at tail_band <= 0.255, hiband <= 0.007 and level_drift <= 8. A fail means: re-render the whole read
with a new --seed (never patch chunks, never gain-fix a fade), and check again. A drift fail is never waived from a
clip listen: a clip can't show a whole-read fade. Passing is not Sid's approval; he still listens.

Single whole-script takes (one request, no chunk stitching; How Anthropic began, 2026-11-24) fail tail_band far more
often (22 of 29 at 0.26-0.37, hiband always passing) and Sid approved the best failing takes by ear. For single
takes, after two failed seeds stop and ask him to listen to a pass/fail pair before spending more; a FAIL still
ships only on his ear approval.

It also fails a folder whose chunks are not Sid's ElevenLabs PVC (the rejected HeyGen PVC, a retired quick or turbo
preset, another voice id): tools/review/corrections.py voice_source, from Sid's repeated "professional voice only".
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tools.review.corrections import voice_source  # noqa: E402

TAIL_MAX, HIBAND_MAX, DRIFT_MAX = 0.255, 0.007, 8.0


def pcm(f: Path, sr: int = 16000) -> np.ndarray:
    b = subprocess.run(['ffmpeg', '-v', 'error', '-i', str(f), '-ac', '1', '-ar', str(sr), '-f', 's16le', '-'],
                       capture_output=True, check=True).stdout
    return np.frombuffer(b, np.int16).astype(float) / 32768


def level_drift(e: np.ndarray) -> float:
    """p90 dB of the first third of the speech frames minus the last third. presenter_voice.level_drift must agree."""
    sp = e[e > np.percentile(e, 95) - 40]   # speech frames, in order
    third = np.array_split(sp, 3)
    return float(np.percentile(third[0], 90) - np.percentile(third[2], 90))


def measure(d: Path) -> dict:
    files = sorted(d.glob('*.mp3')) or sorted(d.glob('*.wav'))
    if not files:
        sys.exit(f'{d}: no .mp3 or .wav chunks')
    x = np.concatenate([pcm(f) for f in files])
    fr = x[: len(x) // 160 * 160].reshape(-1, 160)
    e = 10 * np.log10((fr ** 2).mean(1) + 1e-12)
    pk = np.percentile(e, 95)
    tail = float(((e < pk - 20) & (e > pk - 45)).mean())
    spec = np.abs(np.fft.rfft(fr * np.hanning(160), axis=1)) ** 2
    hib = float(spec[:, 40:].sum() / spec.sum())
    drift = level_drift(e)
    ok = tail <= TAIL_MAX and hib <= HIBAND_MAX and drift <= DRIFT_MAX
    voice = voice_source(d)   # Sid's repeated correction (ticket #47): professional voice only
    ok = ok and not any(f['level'] == 'fail' for f in voice)
    return dict(dir=str(d), chunks=len(files), tail_band=round(tail, 3), hiband=round(hib, 4), level_drift=round(drift, 2), fades=drift > DRIFT_MAX, passes=ok, voice=voice)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dirs', nargs='+', type=Path)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    rows = [measure(d) for d in a.dirs]
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        for r in rows:
            print(f"{'PASS' if r['passes'] else 'FAIL'}  tail_band={r['tail_band']:.3f} (<= {TAIL_MAX})  "
                  f"hiband={r['hiband']:.4f} (<= {HIBAND_MAX})  level_drift={r['level_drift']:.2f} dB (<= {DRIFT_MAX:g})  "
                  f"{r['chunks']} chunks  {r['dir']}")
            if r['fades']:   # the unrounded decision: 8.03 dB fails and must say so
                print('  FAIL  level_drift: the read fades over its length; reroll the seed (no gain fix, and a clip '
                      "listen can't clear it)")
            for f in r['voice']:
                print(f"  {f['level'].upper()}  {f['code']}: {f['message']}")
    return 0 if all(r['passes'] for r in rows) else 1


if __name__ == '__main__':
    sys.exit(main())
