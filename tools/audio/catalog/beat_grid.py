#!/usr/bin/env python3
"""Tempo and beat grid for every music file in the sound library, so a Short or Reel can be cut on the beat.

For each music sound in the sound bank that has a file and no grid yet, this measures the tempo (BPM) and the time of
every beat with librosa, writes workspace/4-Resources/sound-library/beats/<sound-id>.json, and logs the BPM on the
sound in the bank (`annotate --bpm`). The grid JSON holds: bpm, beats (seconds), downbeats (every 4th beat from the
strongest-onset phase, a guess for 4/4 music), the first beat and the file's sha256, so a changed file is re-measured.

This is signal analysis of files we hold under licence; it is not AI training (OpenTracks and 魔王魂 forbid that).
Re-runs itself under the workspace .venv, which has librosa (`uv pip install --python .venv/bin/python librosa`).

  B=tools/audio/catalog/beat_grid.py
  python3 $B                    # every music file without a current grid
  python3 $B --sound <id>       # one sound
  python3 $B --cuts <id> --every 2 --start 0 --length 30   # cut points (seconds) on every 2nd beat for a 30 s edit
  python3 $B --energy           # low / medium / high energy labels (thirds of the library)
"""

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout

import argparse, json, os, sys


def _root() -> str:
    layout = resolve_layout()
    return str(layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root)


def _beats() -> str:
    return str(resolve_layout().banks_dir / "sound-library/beats")


if __name__ == "__main__":
    _venv_py = str(engine_root() / ".venv/bin/python")
    if os.path.realpath(sys.executable) != os.path.realpath(_venv_py) and os.path.exists(_venv_py) and not os.environ.get("BEAT_GRID_NO_REEXEC"):
        os.environ["BEAT_GRID_NO_REEXEC"] = "1"
        os.execv(_venv_py, [_venv_py] + sys.argv)


def __getattr__(name: str):
    if name == "ROOT":
        return _root()
    if name == "BEATS":
        return _beats()
    raise AttributeError(name)


def bank():
    from tools.audio.catalog import sound_bank

    return sound_bank


def measure(path):
    import librosa
    import numpy as np
    y, sr = librosa.load(path, sr=22050, mono=True)
    onset = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, frames = librosa.beat.beat_track(onset_envelope=onset, sr=sr, units="frames")
    beats = librosa.frames_to_time(frames, sr=sr)
    strength = onset[frames] if len(frames) else np.array([])
    phase = int(np.argmax([strength[i::4].sum() for i in range(4)])) if len(strength) >= 8 else 0
    bpm = float(np.atleast_1d(tempo)[0])
    rms = librosa.feature.rms(y=y)[0]
    onsets = librosa.onset.onset_detect(onset_envelope=onset, sr=sr)
    return dict(bpm=round(bpm, 1), first_beat=round(float(beats[0]), 3) if len(beats) else None,
                beats=[round(float(t), 3) for t in beats], downbeats=[round(float(t), 3) for t in beats[phase::4]],
                duration=round(len(y) / sr, 2), onset_rate=round(len(onsets) / max(1.0, len(y) / sr), 2),
                rms_db=round(float(20 * np.log10(np.mean(rms) + 1e-9)), 1),
                method="librosa.beat.beat_track (22.05 kHz mono); downbeats = strongest 4-beat phase")


def grid_path(sound_id):
    return os.path.join(_beats(), f"{sound_id}.json")


def run(sounds, force=False):
    sb = bank()
    beats_dir = _beats()
    root = _root()
    os.makedirs(beats_dir, exist_ok=True)
    done = 0
    for s in sounds:
        gp = grid_path(s["sound"])
        if not force and os.path.exists(gp) and json.load(open(gp)).get("sha256") == s["sha256"]:
            continue
        try:
            g = measure(os.path.join(root, s["file"]))
        except Exception as e:  # noqa: BLE001 - report and keep going
            print(f"FAILED {s['sound']}: {e}", file=sys.stderr)
            continue
        g.update(sound=s["sound"], file=s["file"], sha256=s["sha256"])
        json.dump(g, open(gp, "w"), indent=0)
        sb.append(dict(event="annotate", sound=s["sound"], bpm=g["bpm"], source=f"beat_grid.py ({os.path.relpath(gp, root)})"))
        done += 1
        print(f"{g['bpm']:6.1f} bpm  {len(g['beats']):4d} beats  {s['sound']}")
    print(f"beat_grid: {done} measured")


def energy(force=False):
    """Low, medium or high energy for every gridded track: thirds of the library by onset rate (busy-ness) plus loudness."""
    sb = bank()
    sounds = {s["sound"]: s for s in sb.state()[1]}
    grids = []
    beats_dir = _beats()
    root = _root()
    for fn in sorted(os.listdir(beats_dir)):
        g = json.load(open(os.path.join(beats_dir, fn)))
        if g.get("onset_rate") is None:
            try:
                import librosa, numpy as np  # noqa: F401
                m = measure(os.path.join(root, g["file"]))
                g.update(onset_rate=m["onset_rate"], rms_db=m["rms_db"])
                json.dump(g, open(os.path.join(beats_dir, fn), "w"), indent=0)
            except Exception as e:  # noqa: BLE001
                print(f"FAILED {g['sound']}: {e}", file=sys.stderr)
                continue
        grids.append(g)
    if not grids:
        return
    score = {g["sound"]: g["onset_rate"] + (g["rms_db"] + 40) / 10 for g in grids}
    ordered = sorted(score.values())
    lo, hi = ordered[len(ordered) // 3], ordered[2 * len(ordered) // 3]
    n = 0
    for sid, v in score.items():
        label = "low" if v < lo else "high" if v >= hi else "medium"
        if sid in sounds and (force or sounds[sid].get("energy") != label):
            sb.append(dict(event="annotate", sound=sid, energy=label, source="beat_grid.py energy (library thirds)"))
            n += 1
    print(f"energy: {len(grids)} tracks, {n} labels written")


def cuts(sound_id, every, start, length):
    g = json.load(open(grid_path(sound_id)))
    pts = [t for t in g["beats"][::every] if start <= t <= start + length]
    print(json.dumps(dict(sound=sound_id, bpm=g["bpm"], cut_points=[round(t - start, 3) for t in pts]), indent=1))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sound")
    p.add_argument("--force", action="store_true")
    p.add_argument("--cuts")
    p.add_argument("--energy", action="store_true", help="label every gridded track low, medium or high energy (library thirds)")
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--length", type=float, default=60.0)
    a = p.parse_args()
    if a.cuts:
        return cuts(a.cuts, a.every, a.start, a.length)
    if a.energy:
        return energy(a.force)
    sounds = [s for s in bank().state()[1] if s.get("file") and "/music/" in s["file"] and (not a.sound or s["sound"] == a.sound)]
    run(sounds, a.force)


if __name__ == "__main__":
    main()
