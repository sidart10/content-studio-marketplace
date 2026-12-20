#!/usr/bin/env python3
"""Time a narration master from its own audio: whisper.cpp word times aligned to the locked script words.

    align_master.py <master.wav> <lines.json> <out timeline.json> [--prompt "vocab"]

lines.json: [{"n", "text"}...] in spoken order. Writes {"duration_s", "words": [{w, start, end, line}],
"lines": [{n, text, start, end}], "match_ratio"}. Wording always comes from the script; whisper only gives timing
(difflib alignment; words whisper missed are interpolated between their neighbours).
Word times are DTW token timestamps (shifted 0.1 s earlier), then snapped forward to the speech onset when they
fall in silence.
Why: ElevenLabs character alignment plus mp3 seeking put line times 0.2-0.4 s off on 2026-10-13, which clipped
words from twin slices and made captions and page cues land late. Use this timeline for captions, twin slicing
and page cues.
"""
import argparse, difflib, json, os, re, subprocess, sys, tempfile
from pathlib import Path

try:  # numpy is needed for the onset snap: re-run under the workspace .venv when plain python3 lacks it
    import numpy  # noqa: F401
except ImportError:
    for parent in Path(__file__).resolve().parents:
        venv = parent / ".venv/bin/python"
        if venv.is_file():
            os.execv(str(venv), [str(venv), *sys.argv])

MODEL = Path.home() / ".local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"
VOICED_DB = float(__import__('os').environ.get('VOICED_DB', 20))  # dB under the 95th-percentile level; at 32 inhales counted as onsets, 20 measured best (OpenAI-HF, 2026-10-13)
DTW_LEAD = 0.25  # DTW token times sit about 0.25 s after the audible word onset (cut review v5 re-check: 0.1 left highlights 0.1-0.38 s late)


def snap_onsets(heard, master):
    """Snap word starts to the waveform: a word that starts in silence moves forward to the next onset (within 0.4 s);
    a word with a silence-to-speech onset in the 0.4 s before it moves back to that onset (it starts after a pause);
    then every word keeps at least 0.08 s so none flashes past."""
    import numpy as np
    x = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", master, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]), np.float32)
    f = 10 * np.log10((x[: len(x) // 160 * 160].reshape(-1, 160) ** 2).mean(1) + 1e-12)
    loud = f > np.percentile(f, 95) - VOICED_DB  # voiced speech only: breaths and room tone sit below it
    onsets = [i for i in range(8, len(loud)) if loud[i] and not loud[i - 8:i].any()]  # speech after >= 80 ms of silence
    out = []
    for k, (s0, e0, t) in enumerate(heard):
        i = int(s0 * 100)
        if i < len(loud) and not loud[i:i + 5].any():
            nxt = next((j for j in range(i, min(len(loud), i + 40)) if loud[j]), None)
            if nxt is not None:
                s0 = nxt / 100 - 0.02
        else:
            prev_start = out[-1][0] if out else -1.0
            back = [o for o in onsets if s0 - 0.4 <= o / 100 <= s0 and o / 100 - 0.05 > prev_start]
            if back:
                s0 = back[-1] / 100 - 0.02
        out.append([s0, e0, t])
    for k in range(1, len(out)):
        out[k][0] = max(out[k][0], out[k - 1][0] + 0.08)
    for k in range(len(out)):
        out[k][1] = max(out[k + 1][0] if k + 1 < len(out) else out[k][1], out[k][0] + 0.05)
    return [tuple(o) for o in out]


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("master")
    ap.add_argument("lines")
    ap.add_argument("out")
    ap.add_argument("--prompt", default="")
    a = ap.parse_args()
    lines = json.loads(Path(a.lines).read_text())
    exp = [(w, ln["n"]) for ln in lines for w in ln["text"].split()]
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "m.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.master, "-ac", "1", "-ar", "16000", str(wav)], check=True)
        # DTW token timestamps (needs flash attention off): -ml 1 segment times drifted 0.3-1.0 s around pauses
        # (OpenAI-HF explainer cut reviews v4-v5); DTW lands within about 0.1 s of the waveform onset
        cmd = ["whisper-cli", "-m", str(MODEL), "-f", str(wav), "-l", "en", "-ojf", "--dtw", "large.v3.turbo", "-nfa",
               "-of", str(Path(tmp) / "m"), "-np"]
        if a.prompt:
            cmd += ["--prompt", a.prompt]
        subprocess.run(cmd, capture_output=True, check=True)
        segs = json.loads((Path(tmp) / "m.json").read_text())["transcription"]
        dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.master]).decode())
    heard = []  # (start, end, text) per spoken word, from DTW token times
    for seg in segs:
        for t in seg.get("tokens", []):
            txt = t["text"]
            if txt.startswith("[_") or t.get("t_dtw", -1) < 0:
                continue
            at = max(0.0, t["t_dtw"] / 100 - DTW_LEAD)
            if heard and (not txt.startswith(" ") or not re.match(r"[A-Za-z0-9]", txt.strip()[:1] or "x")):
                heard[-1] = (heard[-1][0], heard[-1][1], heard[-1][2] + txt.strip())  # sub-word piece or punctuation
            elif txt.strip():
                heard.append((at, at, txt.strip()))
    heard = [(a0, (heard[i + 1][0] if i + 1 < len(heard) else a0 + 0.4), t) for i, (a0, _, t) in enumerate(heard)]
    heard = snap_onsets(heard, a.master)
    A, B = [norm(w) for w, _ in exp], [norm(t) for _, _, t in heard]
    times = [None] * len(exp)
    sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                times[i1 + k] = heard[j1 + k][:2]
        elif op == "replace" and j2 > j1:
            s0, e0, n = heard[j1][0], heard[j2 - 1][1], i2 - i1
            for k in range(n):
                times[i1 + k] = (s0 + (e0 - s0) * k / n, s0 + (e0 - s0) * (k + 1) / n)
    for i in range(len(times)):
        if times[i] is None:
            prev = next((times[j][1] for j in range(i - 1, -1, -1) if times[j]), 0.0)
            ni = next((j for j in range(i + 1, len(times)) if times[j]), None)
            nxt = times[ni][0] if ni is not None else prev + 0.3
            gap = (ni - i + 1) if ni is not None else 2
            times[i] = (prev, prev + max((nxt - prev) / gap, 0.1))
    words = [{"w": w, "start": round(t[0], 3), "end": round(t[1], 3), "line": n} for (w, n), t in zip(exp, times)]
    out_lines = []
    for ln in lines:
        ws = [w for w in words if w["line"] == ln["n"]]
        out_lines.append({"n": ln["n"], "text": ln["text"], "start": ws[0]["start"], "end": ws[-1]["end"]})
    Path(a.out).write_text(json.dumps({"duration_s": round(dur, 3), "words": words, "lines": out_lines,
                                       "match_ratio": round(sm.ratio(), 3), "source": "whisper.cpp timing aligned to script words"}, indent=1))
    print(json.dumps({"out": a.out, "lines": len(out_lines), "match_ratio": round(sm.ratio(), 3)}))


if __name__ == "__main__":
    main()
