#!/usr/bin/env python3
"""Print a 20 ms peak envelope of an audio slice, to place cuts on silence and find word edges.

    audio_envelope.py FILE START DUR            -> "t:level" pairs (level = peak x 100)
    audio_envelope.py FILE START DUR --bars     -> one character per 20 ms ('#' voiced, '_' quiet), 50 per line

Pairs with slice_transcribe.py: transcription says which word, the envelope says exactly where it ends.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import subprocess
from array import array


def envelope(path: str, start: float, dur: float, hop_s: float = 0.02):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", path, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = array("f"); x.frombytes(raw); n = int(16000 * hop_s)
    return [(round(start + i / 16000, 2), max(abs(v) for v in x[i:i + n])) for i in range(0, len(x) - n, n)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file"); ap.add_argument("start", type=float); ap.add_argument("dur", type=float)
    ap.add_argument("--bars", action="store_true"); ap.add_argument("--quiet-below", type=float, default=0.04)
    a = ap.parse_args()
    env = envelope(a.file, a.start, a.dur)
    if not a.bars:
        print(" ".join(f"{t:.2f}:{int(v * 100)}" for t, v in env))
    else:
        for i in range(0, len(env), 50):
            row = env[i:i + 50]; print("".join("#" if v >= a.quiet_below else "_" for _, v in row), f"{row[-1][0]:.2f}")
