"""Extra cut_qa checks, each from a miss on the memory video (2026-10-13). Imported by cut_qa.py; not run on its own.

- word endings: a cut that lands inside a high-frequency sound clips an "s"/"sh" ending ("harnesses", "-cations");
- duck on first words: the music bed must already be ducked when Sid's first word after a cut starts (v19 note);
- A/V sync: the processed dialogue against the raw source audio (afftdn delayed v17b/v18 by 25 ms; nobody heard it);
- close present: the cut ends on the script's closing line (the close was missing from every plan once);
- page anchors: a page or a drawn element lands on its word, never before it (V39 ran 0.4 s early);
- changed joins: a pause at a join that is new since the previous version is a likely regression (v19's "harness just
  [0.56 s] is" came from fixing a v18 note).
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import json
import os
import re
import subprocess
from pathlib import Path

import numpy as np

SR = 16000
FPS = 30000 / 1001


def _db(x: np.ndarray, hop: int) -> np.ndarray:
    n = len(x) // hop
    return 20 * np.log10(np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9)


def _load(path: str, start: float | None = None, dur: float | None = None) -> np.ndarray:
    args = ["ffmpeg", "-v", "error"] + (["-ss", f"{start:.4f}"] if start is not None else []) + ["-i", path] + (["-t", f"{dur:.4f}"] if dur else []) + ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(args, capture_output=True).stdout, np.float32)


def high_band_db(x: np.ndarray, cutoff: float = 2500.0, hop: int = 160) -> np.ndarray:
    """Per-10 ms energy above `cutoff` Hz in dB (FFT of each frame)."""
    n = len(x) // hop
    fr = x[: n * hop].reshape(n, hop) * np.hanning(hop)
    P = np.abs(np.fft.rfft(fr, axis=1)) ** 2
    band = np.fft.rfftfreq(hop, 1 / SR) >= cutoff
    return 10 * np.log10(P[:, band].sum(1) + 1e-12)


def check_word_endings(segs, x, words, flags, add_listen=True, vlog=False):
    """Flag a join whose last 20 ms before the cut still carry strong high-band energy that has not started to decay."""
    hb = high_band_db(x); floor = float(np.percentile(hb, 10)); hop = 0.01; n0 = len(flags.items)
    for s in segs[1:]:
        j = int(round(s["t0"] / hop))
        if j < 6 or j >= len(hb): continue
        last, before = hb[j - 2:j].mean(), hb[j - 6:j - 3].mean()
        prev_word = next((w for w in reversed(words) if w[0] < s["t0"] <= w[1] + 0.25), None)
        if prev_word is None:   # no word ends near this cut: wind, surf or road noise, not a clipped ending
            continue
        if last - floor > 22 and last > before - 2:
            word = prev_word[2] if prev_word else "?"
            flags.add("word-ending", s["t0"], "review", f"cut lands inside a high-frequency sound ({last - floor:.0f} dB over the hiss, not decaying): clipped s/sh/ch ending of '{word}'?",
                      size=float(last - floor) / 40)
    hits = [f for f in flags.items[n0:] if f["check"] == "word-ending"]
    # On a footage vlog, wind, surf and road noise carry the same high-band energy and Whisper invents words over them,
    # so each hit stays a review item and they don't add up to a block (parents-trip v03: 23 of 24 were ambient).
    if len(hits) > 8 and not vlog:   # A-roll v2 (32 clipped endings) gave 16 here; the fixed v3 gave 1 and v20 gave 4
        flags.add("word-endings", hits[0]["t"], "block", f"{len(hits)} cuts land inside s/sh sounds: run refine_speech_boundaries.py on the plan (band-energy cut points)")


MUSIC_DIR = os.environ.get("CONTENT_STUDIO_MUSIC_DIR", "")


def duck_gain(A, project):
    """The duck gain actually applied to the music bed, in dB per 10 ms: bed level minus the un-ducked track level at the
    same moment (rebuilt from the cue file's music sequence), normalised so the median outside speech is 0. None when the
    bed or the track is not available."""
    M = A.get("music", {}) if A else {}
    f = M.get("file"); seq = M.get("sequence")
    if not f or not seq: return None
    f = f if os.path.isabs(f) else str(Path(project or ".") / f)
    if not os.path.exists(f): return None
    bed = _db(_load(f), 160); raw = np.full(len(bed), np.nan); cache = {}
    for i, (name, a, b) in enumerate(seq):
        src = os.path.join(M.get("dir", MUSIC_DIR), name)
        if not os.path.exists(src): return None
        if name not in cache: cache[name] = _db(_load(src), 160)
        tr = cache[name]; i0 = int(round(a / 0.01)) + (400 if i else 0); i1 = int(round(b / 0.01)) - 400   # skip the 4 s crossfades
        n = max(0, min(i1, len(bed)) - i0); k0 = i0 - int(round(a / 0.01))
        raw[i0:i0 + n] = tr[k0:k0 + n]
    g = bed - raw
    return g


def check_duck(A, project, segs, voiced, flags):
    """The music must already be ducked when Sid's first word after a cut starts. Duck gain (smoothed 50 ms, 0 = un-ducked)
    from 100 ms before to 80 ms after the first word, against its median under speech. Calibrated on the memory video:
    v19 (no look-ahead, Sid heard the bed come up after cuts): mean +1.0 dB, 16% of joins over +1.5 dB; v20 (0.2 s
    look-ahead): mean +0.1 dB, 4.4%. Blocks above mean +0.5 dB or 10%."""
    g = duck_gain(A, project)
    if g is None: return
    n = min(len(g), len(voiced)); g, v = g[:n], voiced[:n]
    ok = ~np.isnan(g)
    if ok.sum() < 1000: return
    gs = np.convolve(np.nan_to_num(g, nan=float(np.nanmedian(g))), np.ones(5) / 5, "same")
    gs = gs - np.percentile(gs[ok], 97); under = float(np.median(gs[ok & v]))
    if under > -2: return   # no ducking to judge
    ex = []
    for s in segs[1:]:
        j = int(round(s["t0"] / 0.01))
        on = next((k for k in range(j, min(n, j + 50)) if v[k]), None)
        if on is None or on < 10 or not ok[on - 10:on + 8].all(): continue
        ex.append((on * 0.01, float(np.mean(gs[on - 10:on + 8])) - under))
    if not ex: return
    late = [(t, e) for t, e in ex if e > 1.5]; mean = float(np.mean([e for _, e in ex]))
    if len(late) / len(ex) > 0.10 or mean > 0.5:
        worst = ", ".join(f"{int(t // 60)}:{t % 60:04.1f} (+{e:.1f})" for t, e in sorted(late, key=lambda x: -x[1])[:5])
        flags.add("duck-late", late[0][0] if late else 0, "block", f"music comes up on the first word after {len(late)} of {len(ex)} cuts (mean +{mean:.1f} dB; duck reacts late, add look-ahead). Worst: {worst}")


def check_sync(segs, x, sources, flags, n_check: int = 8):
    """Lag of the dialogue against the raw source audio, measured on long segments; positive = dialogue late."""
    if not sources: return
    long = [s for s in segs if s["t1"] - s["t0"] >= 4.0]
    if not long: return
    pick = [long[i] for i in np.linspace(0, len(long) - 1, min(n_check, len(long))).astype(int)]
    lags = []
    for s in pick:
        src = next((p for k, p in sources.items() if s["source"].endswith(k)), None)
        if not src or not os.path.exists(src): continue
        dur = min(6.0, s["t1"] - s["t0"]) - 0.4
        r = _load(src, s["a"] + 0.2, dur); d = x[int((s["t0"] + 0.2) * SR): int((s["t0"] + 0.2 + dur) * SR)]
        L = min(len(r), len(d)) // 16 * 16
        if L < SR: continue
        env = lambda z: np.abs(z[:L]).reshape(-1, 16).mean(1)   # 1 ms
        a, b = env(r), env(d); a = (a - a.mean()) / (a.std() + 1e-9); b = (b - b.mean()) / (b.std() + 1e-9)
        c = np.correlate(b, a, "full"); mid = len(a) - 1; w = 80
        k = int(np.argmax(c[mid - w: mid + w + 1])) - w
        lags.append(k)
    if not lags: return
    lag = float(np.median(lags))
    if abs(lag) > 34: sev = "block"
    elif abs(lag) > 10: sev = "review"
    else: return
    flags.add("av-sync", 0, sev, f"dialogue is {lag:+.0f} ms against the raw recording (median of {len(lags)} segments): {'late' if lag > 0 else 'early'} against the picture; check filter delays (afftdn adds 25 ms)")


def check_close(x, script_text, transcribe, flags):
    """The last 12 s of the cut should contain the script's closing line."""
    lines = [re.sub(r"[*_>#`\[\]]", "", l).strip() for l in script_text.splitlines()]
    lines = [l for l in lines if len(re.findall(r"[A-Za-z']+", l)) >= 5 and not l.startswith(("---", "|", "type:", "description:"))]
    if not lines: return
    want = set(re.findall(r"[a-z']+", lines[-1].lower())); end = len(x) / SR
    heard = set(re.findall(r"[a-z']+", transcribe(x, [(max(0, end - 12), end)])[0].lower()))
    if want and len(want & heard) / len(want) < 0.5:
        flags.add("close-missing", end - 12, "block", f"the cut does not end on the script's closing line (\"{lines[-1][:60]}\"); heard \"{' '.join(sorted(heard))[:60]}\"")


def check_anchors(G, words, anchors_path, flags, early_s=0.25, late_s=0.5):
    """anchors: [{"page": name, "words": "which are", "at_page_s": 5.09}] - the page frame `at_page_s` into the page must not
    come before the first anchor word starts, nor more than late_s after it. Whisper word times run early (~0.1-0.3 s), so
    "early" uses the word's start and the threshold early_s."""
    if not G or not anchors_path or not os.path.exists(anchors_path): return
    pages = {p["name"]: p for p in G["pages"]}
    W = [(s, e, re.sub(r"[^a-z0-9']", "", t.lower())) for s, e, t in words]
    for a in json.load(open(anchors_path)).get("anchors", []):
        p = pages.get(a["page"])
        if not p: continue
        expect = p["F"] / FPS + a.get("at_page_s", 0.0)
        want = [re.sub(r"[^a-z0-9']", "", w) for w in a["words"].lower().split()]
        hits = [W[i][0] for i in range(len(W) - len(want) + 1) if [w[2] for w in W[i:i + len(want)]] == want and abs(W[i][0] - expect) < 8]
        if not hits:
            flags.add("anchor", expect, "review", f"{a['page']}: anchor words '{a['words']}' not heard within 8 s of where the page puts them"); continue
        t = min(hits, key=lambda h: abs(h - expect)); d = expect - t
        if d < -early_s: flags.add("anchor", expect, "block", f"{a['page']} lands {-d:.2f} s before '{a['words']}' is said (visuals land on the word, never before)")
        elif d > late_s: flags.add("anchor", expect, "review", f"{a['page']} lands {d:.2f} s after '{a['words']}'")


def changed_joins(segs, prev_segs) -> set:
    key = lambda p, q: (p["source"], round(p["b"], 2), q["source"], round(q["a"], 2))
    old = {key(p, q) for p, q in zip(prev_segs, prev_segs[1:])}
    return {round(q["t0"], 2) for p, q in zip(segs, segs[1:]) if key(p, q) not in old}


def promote_changed(flags, changed: set, x, transcribe, prev_label: str):
    """A pause of 0.4 s or more at a join that is new since the previous version, or in the first 1.5 s after one, is a block
    when the phrase before it is unfinished: fixing a note made it (v19 "harness | just [0.56 s] is"). Whisper word times
    misplace words around pauses, so the phrase end is read from a short transcription of the 1.5 s before the pause: a
    trailing comma or full stop means a natural pause (v21 "previous chats, [0.49 s] checks" stays a listen item)."""
    todo = []
    for f in flags.items:
        if f["check"] not in ("join-pause", "pause") or f.get("size", 0) < 0.4: continue
        if f["check"] == "pause": near = any(-0.05 <= f["t"] - J <= 1.5 for J in changed)
        else: near = round(f["t"], 2) in changed
        if near: todo.append(f)
    if not todo: return
    texts = transcribe(x, [(max(0, f["t"] - 1.5), f["t"] + 0.05) for f in todo])
    for f, left in zip(todo, texts):
        f["what"] += f" [new since {prev_label}; before it: '{left[-40:]}']"
        if left and not re.search(r"[,.;:?!]\s*$", left.strip()):
            f["severity"] = "block"; f["check"] = "join-regression"


def check_truncation(segs, sources, transcribe, flags, load_audio):
    """A cut that ends inside a word: compare the last word heard when the source stops at the out point with the last
    word heard when it runs 0.5 s longer. "old history" vs "old histories" (memory video 8:57, missed by every other check
    and by Sid's watches) means the out point clips the word. Needs the raw sources (--sources)."""
    if not sources: return
    by_src = {}
    for i, s in enumerate(segs[:-1]):
        k = next((k for k in sources if s["source"].endswith(k)), None)
        if k: by_src.setdefault(k, []).append((i, s))
    word = lambda t: (re.findall(r"[a-z0-9']+", t.lower()) or [""])[-1]
    for k, items in by_src.items():
        x = load_audio(sources[k])
        spans = []
        for _, s in items: spans += [(max(0, s["b"] - 1.4), s["b"]), (max(0, s["b"] - 1.4), s["b"] + 0.5)]
        texts = transcribe(x, spans)
        for n, (i, s) in enumerate(items):
            cut, full = texts[2 * n], texts[2 * n + 1]
            a, b = word(cut), word(full)
            # the full slice may add the next word: compare against the word in the same position
            fw = re.findall(r"[a-z0-9']+", full.lower()); cw = re.findall(r"[a-z0-9']+", cut.lower())
            if not cw or not fw or len(a) < 3: continue
            same_pos = fw[len(cw) - 1] if len(fw) >= len(cw) else b
            if same_pos != a and same_pos.startswith(a[:max(3, len(a) - 1)]) and len(same_pos) > len(a):
                flags.add("clipped-word", segs[i + 1]["t0"], "block", f"cut ends inside a word: the source says '{same_pos}', the cut keeps '{a}' ({s['id']} out {s['b']:.2f})")
