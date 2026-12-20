#!/usr/bin/env python3
"""Lay narration lines end to end and measure every word's time on the Short's timeline (local whisper, free).

    narration_timing.py <narration dir> --out timing.json [--start 0.10] [--gap 0.15] [--glob "*.mp3"]

Takes the line files in name order (001-..., 002-...), places line 1 at --start and each next line --gap after the
previous one ends, and runs whisper-cli word timestamps on each line. Writes:
  {"total_s", "lines": [{"file", "start_s", "dur_s", "end_s", "words": [{"w", "t_s"}]}]}
Word times are absolute timeline seconds: cue animations and captions from them. Whisper hears names badly
("Wonderful" for "Wonder Full"); captions must still come from the locked script, never from these words.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.workspace_layout import resolve_layout

import argparse, json, subprocess, tempfile
from pathlib import Path

MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"


def _root() -> Path:
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    raise AttributeError(name)


def rel(p):
    # workspace-relative when inside the workspace, so mix_composition.py resolves it from any working folder
    p = Path(p).resolve()
    root = _root()
    return str(p.relative_to(root)) if p.is_relative_to(root) else str(p)


def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]))


def words(p, tmp):
    wav = tmp / (p.stem + ".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(p), "-ac", "1", "-ar", "16000", str(wav)], check=True)
    subprocess.run(["whisper-cli", "-m", str(MODEL), "-f", str(wav), "-l", "en", "-ml", "1", "-sow", "-oj", "-of", str(tmp / p.stem), "-np"],
                   check=True, capture_output=True)
    segs = json.loads((tmp / (p.stem + ".json")).read_text())["transcription"]
    return [(s["text"].strip(), s["offsets"]["from"] / 1000) for s in segs if s["text"].strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", type=Path); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--start", type=float, default=0.10); ap.add_argument("--gap", type=float, default=0.15)
    ap.add_argument("--glob", default="*.mp3")
    a = ap.parse_args()
    files = sorted(f for f in a.dir.glob(a.glob) if f.name[:3].isdigit())
    if not files:
        raise SystemExit(f"no numbered line files matching {a.glob} in {a.dir}")
    t, lines = a.start, []
    with tempfile.TemporaryDirectory() as td:
        for f in files:
            d = dur(f)
            lines.append({"file": rel(f), "start_s": round(t, 3), "dur_s": round(d, 3), "end_s": round(t + d, 3),
                          "words": [{"w": w, "t_s": round(t + o, 3)} for w, o in words(f, Path(td))]})
            t += d + a.gap
    total = round(lines[-1]["end_s"], 3)
    a.out.write_text(json.dumps({"total_s": total, "start_s": a.start, "gap_s": a.gap, "lines": lines}, indent=1))
    for i, l in enumerate(lines, 1):
        print(f"{i}: {l['start_s']:6.2f}-{l['end_s']:6.2f}  " + " ".join(f"{w['w']}@{w['t_s']:.2f}" for w in l["words"]))
    print(f"total {total}s -> {a.out}")


if __name__ == "__main__":
    main()
