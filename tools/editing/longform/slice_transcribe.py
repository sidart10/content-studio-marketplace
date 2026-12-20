#!/usr/bin/env python3
"""Transcribe a short slice of an audio or video file with local whisper.cpp.

    slice_transcribe.py FILE START DUR            -> "START+DUR:  text"
    slice_transcribe.py FILE START DUR --words    -> word timestamps in absolute file time

Short slices are how cut points get confirmed: a long-window transcript hides repeated words and
fragments, and merges a soft word into its neighbour ("full. To" read as "further"). Trim-transcribe
the slice ending exactly at a cut to see which word it ends on. Whisper word times run ~0.3 s early;
confirm boundaries against the energy envelope (audio_envelope.py).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import os
import subprocess
import tempfile

# whisper.cpp model; override with WHISPER_MODEL. Default: ~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin
MODEL = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"))


def transcribe(path: str, start: float, dur: float, words: bool = False):
    with tempfile.TemporaryDirectory() as d:
        wav = f"{d}/c.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(dur), "-i", path, "-ar", "16000", "-ac", "1", wav], check=True)
        if not words:
            r = subprocess.run(["whisper-cli", "-m", MODEL, "-f", wav, "-nt", "-np"], capture_output=True, text=True)
            return " ".join(r.stdout.split())
        subprocess.run(["whisper-cli", "-m", MODEL, "-f", wav, "-ml", "1", "-sow", "-oj", "-of", f"{d}/o", "-np"], capture_output=True)
        j = json.load(open(f"{d}/o.json"))
        return [(round(start + s["offsets"]["from"] / 1000, 2), round(start + s["offsets"]["to"] / 1000, 2), s["text"].strip()) for s in j["transcription"] if s["text"].strip()]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file"); ap.add_argument("start", type=float); ap.add_argument("dur", type=float); ap.add_argument("--words", action="store_true")
    a = ap.parse_args()
    r = transcribe(a.file, a.start, a.dur, a.words)
    print(f"{a.start}+{a.dur}: {r}" if not a.words else " ".join(f"{s:.2f}{t}" for s, _, t in r))
