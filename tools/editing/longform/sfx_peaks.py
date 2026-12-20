#!/usr/bin/env python3
"""Measure where each sound effect starts, peaks and fades inside its file.

    sfx_peaks.py FILE [FILE ...]   (or --json)

Place an SFX so its envelope PEAK lands on the frame where the picture changes: cue start =
event frame - peak_s * fps. Placing by file start made the memory video's page sounds land 8
frames late. Onset = first 10 ms window above 10% of the peak; end = last window above 5%.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import subprocess

import numpy as np


def measure(path: str, sr: int = 48000) -> dict:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32); w = sr // 100
    e = np.sqrt(np.convolve(x ** 2, np.ones(w) / w, "same")); pk = float(e.max())
    return dict(file=path, dur_s=round(len(x) / sr, 3), onset_s=round(int(np.argmax(e > pk * 0.1)) / sr, 3), peak_s=round(int(np.argmax(e)) / sr, 3),
                end_s=round((len(e) - int(np.argmax(e[::-1] > pk * 0.05))) / sr, 3), peak_db=round(20 * np.log10(pk + 1e-9), 1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows = [measure(f) for f in a.files]
    if a.json: print(json.dumps(rows, indent=1))
    else:
        for r in rows: print(f"{r['file'].split('/')[-1][:45]:45s} dur={r['dur_s']:5.2f} onset={r['onset_s']:5.3f} peak={r['peak_s']:5.3f} end={r['end_s']:5.2f} peakdB={r['peak_db']:6.1f}")
