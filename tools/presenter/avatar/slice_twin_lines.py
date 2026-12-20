#!/usr/bin/env python3
"""Slice twin lines out of a narration master at real waveform pauses (fully automated videos).

    slice_twin_lines.py --master <narration-master.wav> --words <edit/timing/*.words.json> --spans <spans.json>
                        --out-dir <assets/presenter/twin-audio> [--max-seconds 10] [--dry-run]

spans.json: [{"scene_id": "SC-04", "start": "So at this point", "end": "with the data."}, ...]
`start` and `end` are word runs as spoken (matched case- and punctuation-insensitively against the whisper words, in
order, each span searched after the previous one). Word times only say roughly where to look: every cut lands in the
middle of the longest silence near that word edge, measured on the waveform (Sid, OpenAI-HF: a slice 0.25 s late put
"the first word" on a frozen face). Spans longer than --max-seconds are split at sentence ends, also on silence,
because Avatar III drifts on clips over about 10 s.

Writes NNN--<scene>--pK.wav (48 kHz mono, 16-bit) and slices.json {n, scene_id, part, start, end, seconds, text,
file}. Placement later cross-correlates each twin clip against the master, so these times are a guide, not the sync.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

SR = 48000
HOP = 0.01  # 10 ms energy frames


def norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


def load(path):
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def energy_db(x):
    n = int(SR * HOP)
    frames = x[: len(x) // n * n].reshape(-1, n)
    return 20 * np.log10(np.sqrt((frames ** 2).mean(axis=1)) + 1e-9)


def find_run(words, phrase, start_at):
    toks = [norm(t) for t in phrase.split() if norm(t)]
    seq = [norm(w["text"]) for w in words]
    for i in range(start_at, len(seq) - len(toks) + 1):
        if seq[i:i + len(toks)] == toks:
            return i, i + len(toks) - 1
    # whisper may merge or split a token ("robotaxi" / "robo taxi"): fall back to a joined-string match
    joined = "".join(toks)
    for i in range(start_at, len(seq)):
        acc = ""
        for j in range(i, min(i + len(toks) + 3, len(seq))):
            acc += seq[j]
            if acc == joined:
                return i, j
            if not joined.startswith(acc):
                break
    raise SystemExit(f"phrase not found after word {start_at}: {phrase!r}")


def snap(db, t, lo, hi, floor):
    """Middle of the longest run of frames below `floor` inside [t+lo, t+hi]; t if there is none."""
    a, b = max(0, int((t + lo) / HOP)), min(len(db), int((t + hi) / HOP))
    best, run_start, best_span = None, None, 0
    for k in range(a, b + 1):
        quiet = k < b and db[k] < floor
        if quiet and run_start is None:
            run_start = k
        if not quiet and run_start is not None:
            if k - run_start > best_span:
                best_span, best = k - run_start, (run_start + k) / 2 * HOP
            run_start = None
    return (best, best_span * HOP) if best is not None else (t, 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", required=True, type=Path)
    ap.add_argument("--words", required=True, type=Path)
    ap.add_argument("--spans", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--max-seconds", type=float, default=10.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    words = json.loads(a.words.read_text())["words"]
    spans = json.loads(a.spans.read_text())
    x = load(a.master)
    db = energy_db(x)
    floor = float(np.percentile(db, 10)) + 8.0  # room tone plus a margin

    out, n, cursor = [], 0, 0
    for sp in spans:
        i0, _ = find_run(words, sp["start"], cursor)
        _, i1 = find_run(words, sp["end"], i0)
        cursor = i1 + 1
        start, gap_a = snap(db, words[i0]["start_s"], -0.9, 0.05, floor)
        end, gap_b = snap(db, words[i1]["end_s"], -0.05, 0.9, floor)
        # split points: sentence ends inside the span, snapped to silence
        cuts = [start]
        last = start
        sentence_ends = [k for k in range(i0, i1) if re.search(r"[.?!]$", words[k]["text"])]
        for idx, k in enumerate(sentence_ends):
            nxt = sentence_ends[idx + 1] if idx + 1 < len(sentence_ends) else None
            t_here = words[k]["end_s"]
            t_next = words[nxt]["end_s"] if nxt is not None else words[i1]["end_s"]
            if t_next - last > a.max_seconds and t_here - last > 2.0:
                c, _ = snap(db, t_here, -0.05, 0.9, floor)
                cuts.append(c)
                last = c
        cuts.append(end)
        for part, (s, e) in enumerate(zip(cuts, cuts[1:]), 1):
            n += 1
            text = " ".join(w["text"] for w in words if s <= w["start_s"] < e)
            rec = {"n": n, "scene_id": sp["scene_id"], "part": part, "start": round(s, 3), "end": round(e, 3),
                   "seconds": round(e - s, 2), "text": text,
                   "file": f"{n:03d}--{sp['scene_id']}--p{part}.wav"}
            if part == 1 and gap_a == 0.0:
                rec["warning"] = "no silence found before the first word; check the start by ear"
            if e == end and gap_b == 0.0:
                rec["warning"] = "no silence found after the last word; check the end by ear"
            if rec["seconds"] > a.max_seconds + 1:
                rec["warning"] = "still over the limit: no sentence break to split at"
            out.append(rec)
            if not a.dry_run:
                a.out_dir.mkdir(parents=True, exist_ok=True)
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-ss", f"{s:.3f}", "-to", f"{e:.3f}",
                                "-i", str(a.master), "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le",
                                str(a.out_dir / rec["file"])], check=True)
    summary = {"slices": len(out), "seconds": round(sum(r["seconds"] for r in out), 1),
               "warnings": [r for r in out if "warning" in r]}
    if not a.dry_run:
        (a.out_dir / "slices.json").write_text(json.dumps({"master": str(a.master), "slices": out}, indent=1))
    print(json.dumps({**summary, "slices_detail": out}, indent=1))


if __name__ == "__main__":
    main()
