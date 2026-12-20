#!/usr/bin/env python3
"""Place sound effects on a narration track: each hit lands by its loudest 10 ms on its cue, set below the voice.

    place_sfx.py --voice VOICE.wav --cues cues.json --out VOICE_SFX.wav

cues.json: [{"t": seconds on the voice's clock, "file": sfx path, "under": dB below the voice (default 11),
             "label": "what lands"}]
The level follows shorts-profile.md "Sound": hits 9 to 14 dB under the narration, only on big moments, about one
every 6 s at most (a warning prints when two cues sit closer than 4 s). "under" compares the hit's loudest 10 ms
window with the voice's speech-level RMS (95th percentile of its 50 ms windows). Writes 48 kHz mono 24-bit WAV and a
<out>.cues.json receipt with each hit's start, peak offset and gain.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:  # rerun under the workspace .venv
    import os
    for parent in Path(__file__).resolve().parents:
        venv = parent / ".venv/bin/python"
        if venv.is_file():
            os.execv(str(venv), [str(venv), *sys.argv])
    raise

SR = 48000


def load(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def env(x: np.ndarray, win_s: float) -> np.ndarray:
    n = max(int(SR * win_s), 1)
    k = len(x) // n
    return np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(axis=1) + 1e-12)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice", type=Path, required=True)
    ap.add_argument("--cues", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    voice = load(a.voice)
    cues = sorted(json.loads(a.cues.read_text()), key=lambda c: c["t"])
    v_level = np.percentile(env(voice, 0.05), 95)
    out = voice.copy()
    receipt = []
    for i, c in enumerate(cues):
        if i and c["t"] - cues[i - 1]["t"] < 4:
            print(f"warn: {c.get('label', c['t'])} is {c['t'] - cues[i - 1]['t']:.1f} s after the previous hit", file=sys.stderr)
        sfx = load(Path(c["file"]))
        e = env(sfx, 0.01)
        peak_s = int(np.argmax(e)) * 0.01
        gain = v_level / e.max() * 10 ** (-c.get("under", 11) / 20)
        start = int(round((c["t"] - peak_s) * SR))
        s0 = max(start, 0)
        seg = sfx[s0 - start:] * gain
        end = min(s0 + len(seg), len(out))
        out[s0:end] += seg[: end - s0]
        receipt.append({**c, "start_s": round(s0 / SR, 3), "peak_offset_s": round(float(peak_s), 3), "gain_db": round(float(20 * np.log10(gain)), 1)})
    if np.abs(out).max() > 0.99:
        out *= 0.99 / np.abs(out).max()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", "pcm_s24le",
                    str(a.out)], input=out.astype(np.float32).tobytes(), check=True)
    Path(str(a.out) + ".cues.json").write_text(json.dumps(receipt, indent=1))
    print(json.dumps({"out": str(a.out), "hits": len(receipt)}))


if __name__ == "__main__":
    main()
