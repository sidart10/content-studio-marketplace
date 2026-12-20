#!/usr/bin/env python3
"""Cut one span out of a stitched narration master and shift every timing after it.

    cut_master_span.py --master narration-master.dry.wav --timeline timeline-true.json --lines lines.json \
        --beat-times beat-times.json --cut 89.15 90.45 --out-dir <new master dir> [--extra-wav narration-master.wav]

Use when Sid drops a spoken line after the master and pages are built (chat+Cowork Reel v8, "Not yours", 2026-10-18):
no re-voice, no re-alignment. The span must sit in silence at both ends (check the envelope first); a 15 ms
crossfade hides the join. Words and lines inside the span are removed; later words, lines and beat starts move
earlier by the cut length; the beat that contains the cut gets shorter. Writes the cut wav(s), timeline-true.json,
lines.json and beat-times.json into --out-dir, plus cut-receipt.json. Needs numpy and soundfile (.venv).
"""
import argparse, json
from pathlib import Path

import numpy as np
try:
    import soundfile as sf
except ImportError:  # pragma: no cover - optional [audio] extra
    sf = None


def _require_soundfile():
    if sf is None:
        raise RuntimeError("soundfile is required for cut_master_span (install: pip install 'content-studio[audio]')")
    return sf

XF = 0.015


def cut_wav(src, dst, a, b):
    mod = _require_soundfile()
    x, sr = mod.read(src, always_2d=True)
    ia, ib, n = int(round(a * sr)), int(round(b * sr)), int(round(XF * sr))
    head, tail = x[:ia + n].copy(), x[ib:].copy()
    ramp = np.linspace(1, 0, n)[:, None]
    head[-n:] = head[-n:] * ramp + tail[:n] * (1 - ramp)
    y = np.concatenate([head, tail[n:]])
    mod.write(dst, y, sr, subtype="PCM_24" if mod.info(src).subtype == "PCM_24" else "PCM_16")
    return len(y) / sr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--master", required=True)
    ap.add_argument("--extra-wav", action="append", default=[])
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--lines", required=True)
    ap.add_argument("--beat-times", required=True)
    ap.add_argument("--cut", nargs=2, type=float, required=True, metavar=("START", "END"))
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--why", default="")
    a = ap.parse_args()
    s0, s1 = a.cut
    d = s1 - s0
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sh = lambda t: t if t <= s0 else (t - d if t >= s1 else s0)

    dur = cut_wav(a.master, out / Path(a.master).name, s0, s1)
    for w in a.extra_wav:
        cut_wav(w, out / Path(w).name, s0, s1)

    tl = json.loads(Path(a.timeline).read_text())
    # a word is cut when it starts inside the span (aligned word ends often run into the following gap)
    inside = lambda w: s0 <= w["start"] < s1
    gone_words = [w["w"] for w in tl["words"] if inside(w)]
    tl["words"] = [dict(w, start=round(sh(w["start"]), 3), end=round(sh(min(w["end"], s0) if w["start"] < s0 else w["end"]), 3))
                   for w in tl["words"] if not inside(w)]
    kept = {w.get("line") for w in tl["words"]}
    gone_lines = [L["n"] for L in tl["lines"] if L["n"] not in kept]
    tl["lines"] = [dict(L, start=round(sh(L["start"]), 3), end=round(sh(L["end"]), 3))
                   for L in tl["lines"] if L["n"] not in gone_lines]
    tl["duration_s"] = round(dur, 3)
    tl["source"] = tl.get("source", "") + f"; span {s0}-{s1} cut by cut_master_span.py"
    (out / "timeline-true.json").write_text(json.dumps(tl, indent=1))

    lines = json.loads(Path(a.lines).read_text())
    (out / "lines.json").write_text(json.dumps([L for L in lines if L["n"] not in gone_lines], indent=1))

    bt = json.loads(Path(a.beat_times).read_text())
    for k, b in bt.items():
        st, en = b["start"], b["end"]
        b["start"], b["end"] = round(sh(st), 3), round(sh(en), 3)
        b["duration"] = round(b["end"] - b["start"], 3)
        if "words" in b:
            b["words"] = [dict(w, t=round(sh(st + w["t"]) - b["start"], 3)) for w in b["words"]
                          if not (s0 <= st + w["t"] < s1)]
    (out / "beat-times.json").write_text(json.dumps(bt, indent=1))

    receipt = {"cut_s": [s0, s1], "length_s": round(d, 3), "duration_s": round(dur, 3), "words_removed": gone_words,
               "lines_removed": gone_lines, "why": a.why,
               "inputs": {"master": a.master, "timeline": a.timeline, "lines": a.lines, "beat_times": a.beat_times}}
    (out / "cut-receipt.json").write_text(json.dumps(receipt, indent=1))
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
