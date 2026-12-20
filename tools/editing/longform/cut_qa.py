#!/usr/bin/env python3
"""Automated cut QA: catch, before Sid watches, the classes of problem he had to catch by hand on the memory video.

    cut_qa.py --plan EDIT_PLAN.json --dialogue DIALOGUE.wav --out edit/verification/cut-qa-vNN \
        [--graphics GRAPHICS_PLAN.json] [--render REVIEW.mp4] [--audio-cues AUDIO_CUES.json] \
        [--verdicts workspace/4-Resources/media-library/sid-audio-verdicts.json] [--script script.md] \
        [--prev-plan PREVIOUS_EDIT_PLAN.json] [--words WORDS.json] [--deep] [--project VID_DIR]

Run it with the workspace Python (`.venv/bin/python`): it needs numpy, and Apple Vision (pyobjc) for the picture
checks. `--dialogue` is the assembled dialogue on the timeline (sample 0 = frame 0). Times are timeline seconds.

What it checks (each one maps to a note Sid had to give):
- joins: repeated words across a cut ("you'll hear it | you'll hear it", "because | And because"), a voiced fragment
  just before or after a cut ("keep st- | putting", "been | either it is lazy"), a pause at a cut in mid-sentence
  ("the harness, just [0.5 s] is", "work [0.35 s] on your behalf"), and long silent lead-in or tail (take starts);
- speech inside segments: mid-sentence pauses ("searches [0.36 s] your previous chats"), isolated short bursts
  (false starts like "s-"), words much quieter than their neighbours (a swallowed word), and with --deep a 3 s
  window repeat scan (repeats that full-length transcripts hide);
- picture at A-roll piece edges (with --render and --graphics): no face, head turned or gaze away, motion or hand
  spikes in the first/last half second (take starts, look-aways, hands coming in);
- graphics plan: A-roll flashes under 12 frames between pages, pops over pages, overlapping pages, pages that sit
  static for more than 2.5 s while Sid is talking;
- audio: room-hiss steps between 30 s windows, sound-effect peaks that land off their picture event, music tracks
  Sid rejected or never approved, loudness of the render;
- facts: on-screen facts in <project>/facts.json that have no source or check date (block), or rest on a secondary
  source Sid has not accepted (review; acceptance is recorded per fact as "accepted" with his words).
- tags (with --render): the render must be tagged Rec.709 1-1-1 (check_tags.py), or players show it washed out (block).
- more (cut_qa_checks.py): clipped s/sh endings at cuts, music not yet ducked on the first word after a cut, dialogue
  out of sync with the raw recording (--sources), a missing close, pages landing before their anchor word
  (<project>/edit/page-anchors.json), and with --prev-plan a mid-sentence pause at a join new since the previous version
  becomes a block (the v19 "harness just [pause] is" regression).
It also writes the join transcript sheet (every cut, +-3 s, for a read-through: swallowed or missing words show up
there, e.g. "when the context gets?") and a timestamp map to the previous version so Sid's notes can be translated.

Output: <out>/report.md, <out>/flags.json, <out>/sheets/*.png. "block" = fix before review (precise checks); "review" =
look or listen, then fix or note why it is fine; "listen" = the largest pauses and fragments, ranked. Pause and fragment
sizes measured the same on the approved v21 as on the flawed v17b, so they are a ranked listening list, never blockers.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
FPS = 30000 / 1001
SR = 16000
# whisper.cpp model; override with WHISPER_MODEL. Default: ~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin
MODEL = os.environ.get("WHISPER_MODEL", os.path.expanduser("~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin"))
REPEAT_OK = {"something", "tools", "now", "searches", "update", "context"}   # repeats in the script on purpose ("something, something saved"); extend per video
# a pause right after one of these words leaves a phrase hanging ("to work ... on your behalf", "putting more ... stuff"):
# those rank highest on the listening list
OPEN_WORDS = {"the", "a", "an", "to", "of", "in", "on", "at", "for", "with", "your", "my", "their", "our", "its", "and", "or", "but", "is", "are",
              "was", "just", "that", "this", "those", "these", "more", "very", "so", "keep", "can", "will", "has", "have", "it", "be", "work", "go"}
STANDALONE = {"so", "and", "but", "now", "first", "second", "third", "fourth", "yes", "no", "okay", "ok", "right", "well", "also", "or", "then"}


# ---------------------------------------------------------------- basics
def tl_segments(plan: dict) -> list[dict]:
    """Segments with timeline start/end, using Resolve's per-segment rounding (as the picture and the dialogue).
    The timeline rate is plan["fps"] when given (vlog timelines run at 30), else 29.97."""
    t, out, fps = 0.0, [], float(plan.get("fps", 29.97))
    for s in plan["segments"]:
        d = round((s["source_out_s"] - s["source_in_s"]) * fps) / fps
        out.append(dict(id=s["segment_id"], source=s["source_id"], a=s["source_in_s"], b=s["source_in_s"] + d, t0=t, t1=t + d)); t += d
    return out


def load_audio(path: str) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def frames_db(x: np.ndarray, hop_s: float = 0.01) -> np.ndarray:
    h = int(SR * hop_s); n = len(x) // h
    return 20 * np.log10(np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)


def whisper_words(wav16: str, out_prefix: str) -> list[tuple[float, float, str]]:
    subprocess.run(["whisper-cli", "-m", MODEL, "-f", wav16, "-ml", "1", "-sow", "-oj", "-of", out_prefix, "-np"], capture_output=True)
    d = json.load(open(out_prefix + ".json"))
    return [(s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000, s["text"].strip()) for s in d["transcription"] if s["text"].strip()]


CACHE: dict = {}


def batch_transcribe(x: np.ndarray, spans: list[tuple[float, float]], prompt: str | None = None) -> list[str]:
    """Transcribe many short slices with one whisper-cli run (model loaded once). Results are cached in
    <out>/transcript-cache.json, keyed by dialogue identity, slice and prompt, so threshold tuning reruns are fast."""
    key = lambda a, b: f"{CACHE.get('_id', '')}|{a:.2f}|{b:.2f}|{prompt or ''}"
    todo = [(a, b) for a, b in spans if key(a, b) not in CACHE]
    if todo: _batch_transcribe(x, todo, prompt, key)
    return [CACHE[key(a, b)] for a, b in spans]


def _batch_transcribe(x, spans, prompt, key):
    with tempfile.TemporaryDirectory() as d:
        args = []
        for i, (a, b) in enumerate(spans):
            seg = x[max(0, int(a * SR)): max(0, int(b * SR))]
            f = f"{d}/s{i:05d}.wav"
            pcm = (np.clip(seg, -1, 1) * 32767).astype("<i2").tobytes()
            with open(f, "wb") as fh:
                fh.write(b"RIFF" + (36 + len(pcm)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
                         + SR.to_bytes(4, "little") + (SR * 2).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" + len(pcm).to_bytes(4, "little") + pcm)
            args += ["-f", f]
        cmd = ["whisper-cli", "-m", MODEL, "-otxt", "-nt", "-np"] + (["--prompt", prompt] if prompt else []) + args
        subprocess.run(cmd, capture_output=True)
        for i, (a, b) in enumerate(spans):
            CACHE[key(a, b)] = " ".join(open(f"{d}/s{i:05d}.wav.txt").read().split()) if os.path.exists(f"{d}/s{i:05d}.wav.txt") else ""


ALIASES = {"hardness": "harness", "hardness's": "harness's", "cloud": "claude", "clawed": "claude", "agent.md": "agents.md"}   # whisper mis-hearings of Sid's terms


def norm_words(t: str) -> list[str]:
    return [ALIASES.get(w, w) for w in re.findall(r"[a-z0-9'](?:[a-z0-9'.]*[a-z0-9'])?", t.lower().replace("’", "'"))]   # keeps agents.md, drops sentence dots


SCRIPT_REPEATS: set = set()
# Footage vlogs (vlog_timeline_plan.py plans): photos, black and title cards are synthetic segments, and Whisper hears
# these words over wind, surf and black frames, so a repeat of one of them is a listen item there, not a block.
VLOG = False
SYNTHETIC_SOURCE = re.compile(r"^(photo|black|title|card|map|text)-")
AMBIENT_WORDS = {"you", "thank you", "thanks", "so", "yeah", "okay", "oh", "uh"}


def script_repeats(text: str) -> set:
    """n-grams (1-3 words) the locked script itself says twice within 10 words: intended repeats, never flagged."""
    w = norm_words(text); out = set()
    for n in (1, 2, 3):
        for i in range(len(w) - n):
            g = tuple(w[i:i + n])
            span = 4 if n == 1 else 10   # single words only when said almost back to back ("something, something saved")
            if g in {tuple(w[j:j + n]) for j in range(i + 1, min(len(w) - n + 1, i + span))}: out.add(" ".join(g))
    return out


def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


class Flags:
    def __init__(self): self.items = []
    def add(self, check: str, t: float, severity: str, what: str, **extra):
        self.items.append(dict(check=check, t=round(t, 2), at=fmt(t), severity=severity, what=what, **extra))


# ---------------------------------------------------------------- speech checks
def voiced_mask(db: np.ndarray) -> tuple[np.ndarray, float]:
    floor = float(np.percentile(db, 10)); thr = max(floor + 15, -52)
    return db > thr, thr


def runs(mask: np.ndarray, value: bool) -> list[tuple[int, int]]:
    out, i, n = [], 0, len(mask)
    while i < n:
        if mask[i] == value:
            j = i
            while j < n and mask[j] == value: j += 1
            out.append((i, j)); i = j
        else: i += 1
    return out


def check_joins(segs, x, db, voiced, words, flags, join_sheet):
    hop = 0.01; joins = [s["t0"] for s in segs[1:]]
    spans = []
    for J in joins: spans += [(J - 2.0, J), (J, J + 2.0), (J - 3.0, J + 3.0)]
    texts = batch_transcribe(x, spans)
    for k, J in enumerate(joins):
        left, right, both = texts[3 * k: 3 * k + 3]
        prev, nxt = segs[k], segs[k + 1]
        join_sheet.append(dict(t=round(J, 2), at=fmt(J), cut=f"{prev['id']} | {nxt['id']}", left=left, right=right, around=both))
        # 1) repeated words across the cut
        L, R = norm_words(left), norm_words(right)
        rep = None
        for n in (3, 2, 1):
            if len(L) >= n and len(R) >= n and L[-n:] == R[:n] and not (n == 1 and L[-1] in STANDALONE): rep = " ".join(L[-n:]); break
        if not rep and L:
            last = L[-1]
            if len(last) > 3 and last in R[:3] and last not in STANDALONE: rep = last
        Aw = norm_words(both)
        if not rep:
            for n in (3, 2):
                for i in range(len(Aw) - 2 * n + 1):
                    if Aw[i:i + n] == Aw[i + n:i + 2 * n] and not all(w in STANDALONE for w in Aw[i:i + n]) and " ".join(Aw[i:i + n]) not in REPEAT_OK:
                        rep = " ".join(Aw[i:i + n]); break
                if rep: break
        if rep and rep in SCRIPT_REPEATS: rep = None
        if rep and VLOG and rep in AMBIENT_WORDS:
            flags.add("join-repeat", J, "listen", f"'{rep}' heard twice around the cut; on a vlog Whisper often hears this over ambient sound, so listen before treating it as a repeat", left=left, right=right, around=both, cut=f"{prev['id']} | {nxt['id']}")
        elif rep: flags.add("join-repeat", J, "block", f"'{rep}' said twice around the cut", left=left, right=right, around=both, cut=f"{prev['id']} | {nxt['id']}")
        # a word right at the cut that the transcriber hears on one side alone but not in context is usually a fragment, a clipped
        # or swallowed word ("been, either it is lazy"; "the context gets fixed?" where Sid barely said "full")
        edge = [w for w in (L[-1:] + R[:1]) if w not in STANDALONE and len(w) > 2 and w not in Aw]
        if edge: flags.add("join-word", J, "review", f"'{' / '.join(edge)}' heard at the cut but not in context: fragment, clipped or swallowed word?", left=left, right=right, around=both, cut=f"{prev['id']} | {nxt['id']}")
        # 2) silence around the cut and voiced fragments at the edges
        j = int(J / hop)
        w0, w1 = max(0, j - 300), min(len(voiced), j + 300)
        lv = [r for r in runs(voiced[w0:j], True)]; rv = [r for r in runs(voiced[j:w1], True)]
        tail = (j - w0 - lv[-1][1]) * hop if lv else 3.0
        head = rv[0][0] * hop if rv else 3.0
        pause = tail + head
        prev_word = next((w for w in reversed(words) if w[1] <= J + 0.15 and w[0] < J), None)
        mid_sentence = prev_word is not None and not re.search(r"[.?!]$", prev_word[2])
        comma = prev_word is not None and prev_word[2].endswith(",")
        if mid_sentence and pause > (0.45 if comma else 0.3):
            flags.add("join-pause", J, "listen", f"{pause:.2f} s pause at a cut in mid-sentence (after '{prev_word[2]}')", size=pause, cut=f"{prev['id']} | {nxt['id']}", around=both)
        elif pause > 1.1:
            flags.add("join-pause", J, "review", f"{pause:.2f} s silence at a cut (take start or end?)", cut=f"{prev['id']} | {nxt['id']}", around=both)
        if lv:
            a0, a1 = lv[-1]; dur = (a1 - a0) * hop
            gap_before = (a0 - lv[-2][1]) * hop if len(lv) > 1 else (a0) * hop
            if 0.05 <= dur < 0.2 and gap_before >= 0.1 and (j - w0 - a1) * hop < 0.35:
                flags.add("join-fragment", J - (j - w0 - a1) * hop, "listen", f"{dur:.2f} s voiced fragment right before the cut", size=dur, left=left, cut=f"{prev['id']} | {nxt['id']}")
        if rv:
            a0, a1 = rv[0]; dur = (a1 - a0) * hop
            gap_after = (rv[1][0] - a1) * hop if len(rv) > 1 else (w1 - j - a1) * hop
            first = norm_words(right)[:1]
            if 0.05 <= dur < 0.3 and gap_after >= 0.18 and a0 * hop < 0.35 and not (first and first[0] in STANDALONE):
                flags.add("join-fragment", J + a0 * hop, "listen", f"{dur:.2f} s voiced fragment right after the cut, then a pause", size=dur, right=right, cut=f"{prev['id']} | {nxt['id']}")


def draw_join_pictures(F, join_sheet, segs, render, x, words, sheets, listen_top=30):
    """One cut_view.py picture per flagged join (every block and review flag at a join, and join flags in the top of the
    listen list): sheets/join-<t>.png with frames, waveform, silences, words and the cut line, set as the flag's "sheet"
    and the join row's "sheet". A picture that fails to draw is logged and skipped; it never fails the QA run."""
    try:
        import tools.editing.longform.cut_view as cut_view
    except Exception as ex:
        print(f"cut_view unavailable, no join pictures: {ex}", file=sys.stderr); return
    at = {j["cut"]: j for j in join_sheet}; by_id = {s["id"]: s for s in segs}; picked, n_listen = {}, 0
    for f in F:
        if f["severity"] == "listen":
            n_listen += 1
            if n_listen > listen_top: continue
        if f.get("cut") in at: picked.setdefault(f["cut"], []).append(f)
    for cut, fs in picked.items():
        j = at[cut]; l_id, _, r_id = cut.partition(" | "); L, R = by_id.get(l_id), by_id.get(r_id)
        p = Path(sheets) / cut_view.sheet_name(j["t"])
        try:
            cut_view.draw_join(render, j["t"], p, words=words, samples=x, sr=SR, left_id=l_id, right_id=r_id, transcribe=False,
                               left_src=f"{L['a']:.2f}-{L['b']:.2f}" if L else None, right_src=f"{R['a']:.2f}-{R['b']:.2f}" if R else None,
                               note="; ".join(f"{g['severity']}: {g['what']}" for g in fs[:2]))
        except Exception as ex:
            print(f"join picture at {j['at']} not drawn: {ex}", file=sys.stderr); continue
        j["sheet"] = str(p)
        for g in fs:
            g.setdefault("sheet", str(p))


def check_speech(segs, x, db, voiced, words, flags, deep, script_text):
    hop = 0.01
    for sg in segs:
        v = voiced[int(sg["t0"] / hop): int(sg["t1"] / hop)]
        if SYNTHETIC_SOURCE.match(str(sg.get("source") or "")):   # a photo hold or a card is silent on purpose
            continue
        if sg["t1"] - sg["t0"] >= 0.5 and len(v) and v.mean() < 0.12:
            flags.add("silent-segment", sg["t0"], "block", f"{sg['id']} is {sg['t1'] - sg['t0']:.2f} s of near-silence (a pause or click kept as its own clip)")
    joins = [s["t0"] for s in segs[1:]]
    near_join = lambda t: any(abs(t - J) < 0.4 for J in joins)
    # mid-sentence pauses inside segments: silences measured on the audio (whisper spreads word times across pauses),
    # then the word before the silence decides whether it is mid-sentence (no . ? !) or after a comma
    for s0, s1 in runs(~voiced, True):
        sil = (s1 - s0) * hop; t = s0 * hop
        # only silences that span a cut belong to the join check; one that starts just after a cut's first word
        # ("harness | just [0.56 s] is", v19) is a pause inside the new piece
        if sil <= 0.33 or sil > 2.5 or any(t - 0.05 <= J <= t + sil + 0.05 for J in joins): continue
        prev = next((w for w in reversed(words) if w[0] < t - 0.05), None)
        if prev is None or re.search(r"[.?!]$", prev[2]): continue
        lim = 0.45 if prev[2].endswith(",") else 0.33
        if sil > lim:
            nxt = next((w for w in words if w[0] >= t + sil - 0.3), None)
            flags.add("pause", t, "listen", f"{sil:.2f} s pause in mid-sentence ('{prev[2]} ... {nxt[2] if nxt else ''}')", size=sil)
    # isolated short bursts (false starts)
    for s0, s1 in runs(voiced, True):
        dur = (s1 - s0) * hop
        if dur >= 0.22: continue
        before = s0 - max([e for _, e in runs(voiced[max(0, s0 - 60):s0], True)] or [0]) if s0 > 60 else 60
        lead = 0
        k = s0 - 1
        while k >= 0 and not voiced[k] and lead < 60: lead += 1; k -= 1
        trail = 0; k = s1
        while k < len(voiced) and not voiced[k] and trail < 60: trail += 1; k += 1
        t = s0 * hop
        if lead * hop >= 0.2 and trail * hop >= 0.2 and not near_join(t):
            wd = next((w[2] for w in words if w[0] - 0.2 <= t <= w[1] + 0.2), "")
            if norm_words(wd)[:1] and norm_words(wd)[0] in STANDALONE: continue
            flags.add("false-start", t, "listen", f"{dur:.2f} s isolated sound between pauses (false start?) near '{wd}'", size=0.3 - dur)
    # (a 'quiet word' rule was tried and dropped: on the memory video it fired as often on the approved cut as on the flawed one;
    #  swallowed words show up in the join transcript sheet and as 'join-word' flags instead)
    if deep:
        dur = len(x) / SR; spans = [(t, min(dur, t + 3.0)) for t in np.arange(0, dur - 0.5, 1.5)]
        texts = batch_transcribe(x, spans, prompt="Um, so so, the the, I I mean, because because, it it")
        sw = set(); sc = norm_words(script_text) if script_text else []
        sc_pairs = {(a, b) for a, b in zip(sc, sc[1:]) if a == b}
        for (a, b), t in zip(spans, texts):
            w = norm_words(t)
            for i in range(len(w) - 1):
                if w[i] == w[i + 1] and w[i] not in {"very", "that", "had"} and (w[i], w[i]) not in sc_pairs:
                    key = (round(a / 3), w[i])
                    if key in sw: break
                    sw.add(key); flags.add("repeat-scan", a, "review", f"'{w[i]} {w[i]}' heard in a 3 s window: {t}"); break


# ---------------------------------------------------------------- picture checks
def grab(video: str, t: float, w: int = 640) -> str:
    f = tempfile.mktemp(suffix=".png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-vf", f"scale={w}:-2", f], check=True)
    return f


def face(path: str):
    """Face features from Apple Vision landmarks via tools.shared.vision, in face-box units."""
    from tools.shared import vision

    res = vision.detect_faces(Path(path), landmarks=True)
    if res.status != "ok" or not res.items:
        return None
    item = res.items[0]
    bb = item["vision_bbox"]
    return dict(
        cx=item.get("cx", bb[0] + bb[2] / 2),
        cy=item.get("cy", bb[1] + bb[3] / 2),
        w=bb[2],
        turn=item.get("turn"),
        gx=item.get("gx"),
        gy=item.get("gy"),
    )


def motion(video: str, t0: float, t1: float) -> list[float]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", video, "-vf", "scale=96:54,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    n = 96 * 54; fr = np.frombuffer(raw, np.uint8)[: len(raw) // n * n].reshape(-1, n).astype(np.float32)
    return [float(np.abs(fr[i + 1] - fr[i]).mean()) for i in range(len(fr) - 1)]


def check_picture(G, video, flags, sheets_dir, windows=None):
    """Each visible A-roll clip edge (first and last half second) is compared with the middle of the same clip:
    head turn, gaze and face position from landmarks, and frame-to-frame motion (hands, reaching, settling).
    Frame differences across the cut itself are excluded."""
    from tools.shared import vision

    pieces = G["pieces"]; cover = [(p["F"], p["F"] + p["out_frames"]) for p in G["pages"]]
    covered = lambda f: any(a <= f < b for a, b in cover)
    if not vision.vision_available():
        flags.add("picture", 0, "review", "Apple Vision (pyobjc) not available: run with the workspace .venv Python for face checks"); return
    from tools.editing.longform.contact_sheet import sheet as cs
    for p in pieces:
        f0, f1 = p["rec"], p["rec"] + p["n"]
        if p["n"] < 30: continue
        mid = (f0 + f1) / 2 / FPS
        if windows and not any(w0 - 1 <= f0 / FPS <= w1 + 1 or w0 - 1 <= f1 / FPS <= w1 + 1 for w0, w1 in windows): continue
        base = [face(grab(video, mid + d)) for d in (-0.4, 0.0, 0.4)]
        base = [b for b in base if b]
        mm = motion(video, mid - 0.5, mid + 0.5)[1:-1]
        base_m = float(np.median(mm)) if mm else 1.0
        for side, fa, fb in (("start", f0 + 1, min(f1, f0 + 16)), ("end", max(f0, f1 - 16), f1 - 1)):
            vis = [f for f in range(fa, fb) if not covered(f)]
            if len(vis) < 6: continue
            a, b = vis[0] / FPS, (vis[-1] + 1) / FPS
            m = motion(video, a + 0.02, b - 0.02)[1:-1]
            fs = [face(grab(video, t)) for t in (a + 0.05, (a + b) / 2, b - 0.05)]
            problems = []
            if sum(f is None for f in fs) >= 2 and base: problems.append("face lost")
            if base:
                def dev(k): 
                    v = [f[k] for f in fs if f and f.get(k) is not None]; r = [f[k] for f in base if f.get(k) is not None]
                    return max(abs(x - float(np.median(r))) for x in v) if v and r else 0
                if dev("turn") > 0.09: problems.append(f"head turned ({dev('turn'):.2f})")
                if dev("gx") > 0.2 or dev("gy") > 0.25: problems.append("eyes away from where they are mid-clip")
                if dev("cx") > 0.06 or dev("cy") > 0.06: problems.append("face moves in frame")
            if m and max(m) > max(5.0, 3.5 * base_m): problems.append(f"motion {max(m):.1f} vs {base_m:.1f} mid-clip (hands or movement)")
            if problems:
                t = a if side == "start" else b
                sheet = sheets_dir / f"edge-{p['seg']}-{side}-{t:.2f}.png"
                cs(video, str(sheet), [round(x, 2) for x in np.linspace(a, b, 6)], cols=6, width=240)
                flags.add("aroll-edge", t, "review", f"{side} of {p['seg']}: " + "; ".join(problems), sheet=str(sheet))


def check_plan(G, x, voiced, flags, project):
    pages = sorted(G["pages"], key=lambda p: p["F"]); pops = G.get("pops", [])
    for p, q in zip(pages, pages[1:]):
        gap = q["F"] - (p["F"] + p["out_frames"])
        if gap < 0: flags.add("page-overlap", q["F"] / FPS, "block", f"{p['name']} runs {-gap} frames into {q['name']}")
        elif 0 < gap < 12: flags.add("aroll-flash", (p["F"] + p["out_frames"]) / FPS, "block", f"{gap}-frame A-roll flash between {p['name']} and {q['name']}")
    for q in pops:
        for p in pages:
            if q["F"] < p["F"] + p["out_frames"] and p["F"] < q["F"] + q["N"]:
                flags.add("pop-over-page", max(q["F"], p["F"]) / FPS, "block", f"pop {q['name']} is on screen with page {p['name']}")
    hop = 0.01
    for p in pages:
        src = p.get("out") or p.get("src")
        if not src: continue
        src = src if os.path.isabs(src) else str(Path(project or ".") / src)
        if not os.path.exists(src): continue
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf", "scale=96:54,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        n = 96 * 54; fr = np.frombuffer(raw, np.uint8)[: len(raw) // n * n].reshape(-1, n).astype(np.int16)
        still = np.r_[False, np.abs(np.diff(fr, axis=0)).max(1) <= 6]
        for a, b in runs(still, True):
            if (b - a) / FPS <= 2.5: continue
            t0, t1 = (p["F"] + a) / FPS, (p["F"] + b) / FPS
            talk = voiced[int(t0 / hop): int(t1 / hop)].mean() if t1 > t0 else 0
            if talk > 0.5 and b < len(fr) - 3:
                flags.add("static-page", t0, "review", f"{p['name']} holds still for {t1 - t0:.1f} s while Sid talks")


def check_audio(x, db, voiced, A, G, verdicts, render, flags):
    hop = 0.01
    # room hiss per 30 s: level of the quietest frames, 1-8 kHz
    h = int(SR * 0.03); n = len(x) // h; fr = x[: n * h].reshape(n, h); fdb = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) + 1e-9)
    win = int(30 / 0.03); levels = []
    fq = np.fft.rfftfreq(h, 1 / SR); band = (fq > 1000) & (fq < 8000)
    for s in range(0, n - win // 2, win):
        idx = np.arange(s, min(n, s + win)); q = idx[fdb[idx] <= np.percentile(fdb[idx], 12)]
        if float(np.median(fdb[q])) < -80:   # the quietest frames are digital silence (a black card), not room tone
            continue
        P = np.mean(np.abs(np.fft.rfft(fr[q] * np.hanning(h), axis=1)) ** 2, axis=0)
        levels.append((s * 0.03, max(-100.0, 10 * np.log10(P[band].mean() + 1e-20))))
    for (t0, l0), (t1, l1) in zip(levels, levels[1:]):
        if abs(l1 - l0) > 7: flags.add("hiss-step", t1, "review", f"room hiss changes {l1 - l0:+.1f} dB at this 30 s boundary (fan or AC?)")
    if A:
        kit_peaks = {}
        from tools.editing.longform.sfx_peaks import measure
        for k, f in A.get("sfx_files", {}).items():
            path = f if os.path.isabs(f) else str(Path(A.get("_project", ".")) / f)
            if os.path.exists(path): kit_peaks[k] = measure(path)["peak_s"]
        events = []
        if G:
            for p in G["pages"]:
                events.append((p["F"] + (p.get("dissolve_hold", 0) + 4 if p.get("after_page") else 0), p["name"]))
                events.append((p["F"] + p.get("out_frames", p.get("N", 0)), p["name"] + " end"))
            for q in G.get("pops", []): events.append((q["F"] + 3, q["name"]))
        for c in A.get("cues", []):
            pk = kit_peaks.get(c["kind"])
            if pk is None or not events: continue
            land = c["frame"] + pk * FPS
            ev = min(events, key=lambda e: abs(e[0] - land))
            if abs(land - ev[0]) > 3:
                flags.add("sfx-timing", land / FPS, "review" if abs(land - ev[0]) < 6 else "block",
                          f"{c['kind']} peaks {land - ev[0]:+.0f} frames from {ev[1]}'s visual change")
        music = A.get("music", {})
        seq = music.get("sequence", [])
        V = (verdicts or {}).get("music", {})
        for item in seq:
            name = item[0] if isinstance(item, (list, tuple)) else item
            v = V.get(name)
            t = item[1] if isinstance(item, (list, tuple)) and len(item) > 1 else 0
            if v is None: flags.add("music", t, "review", f"music '{name}' has no verdict from Sid yet")
            elif v.get("verdict") != "approved": flags.add("music", t, "block", f"music '{name}' was rejected: \"{v.get('sid_said', '')}\"")
    if render:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", render, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r); pk = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)
        if m:
            I = float(m[-1])
            if abs(I + 14) > 1.0: flags.add("loudness", 0, "review", f"render is {I:.1f} LUFS (master target -14; review copies are often -13 before mastering)")


def check_facts(project, flags):
    f = Path(project) / "facts.json" if project else None
    if not f or not f.exists():
        flags.add("facts", 0, "review", "no facts.json: list every number, model name or limit drawn on screen with its source and check date"); return
    for x in json.load(open(f)).get("facts", []):
        if not x.get("source") or not x.get("checked"): flags.add("facts", x.get("t", 0), "block", f"on-screen fact '{x.get('text')}' has no source or check date")
        elif x.get("first_party") is False and not x.get("accepted"): flags.add("facts", x.get("t", 0), "review", f"on-screen fact '{x.get('text')}' rests on a secondary source; confirm or accept: {x.get('note', '')[:80]}")


def check_tags(render, flags, out=None):
    """The review render must carry the Rec.709 tags (1-1-1); a 1-2-1 or untagged file plays washed out (block).
    Writes <out>/tags.json, which qa_gate.py reads for the master."""
    if not render: return
    import tools.editing.longform.check_tags as CT
    rep = CT.check_many([render])
    if out: json.dump(rep, open(Path(out) / "tags.json", "w"), indent=1)
    for r in rep["files"]:
        if not r["ok"]: flags.add("tags", 0, "block", r["message"])


def timestamp_map(segs, prev_segs):
    rows = []
    if not prev_segs: return rows
    for t in np.arange(0, segs[-1]["t1"], 30.0):
        s = next((s for s in segs if s["t0"] <= t < s["t1"]), None)
        if not s: continue
        src = s["a"] + (t - s["t0"])
        p = next((p for p in prev_segs if p["source"] == s["source"] and p["a"] - 1e-6 <= src < p["b"]), None)
        rows.append((fmt(t), fmt(p["t0"] + src - p["a"]) if p else "(new)"))
    return rows


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", required=True); ap.add_argument("--dialogue", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--graphics"); ap.add_argument("--render"); ap.add_argument("--audio-cues"); ap.add_argument("--verdicts"); ap.add_argument("--script")
    ap.add_argument("--prev-plan"); ap.add_argument("--words"); ap.add_argument("--deep", action="store_true"); ap.add_argument("--project")
    ap.add_argument("--picture-windows", default="", help="only check A-roll edges inside these timeline windows, e.g. 660-670,725-745")
    ap.add_argument("--skip", default="", help="comma list of check groups to skip: joins,speech,endings,truncation,picture,plan,anchors,audio,sync,close,facts,tags")
    ap.add_argument("--sources", default="", help="raw source audio for the A/V sync check, as id-suffix=path pairs separated by commas")
    ap.add_argument("--anchors", help="page anchors JSON (default <project>/edit/page-anchors.json)")
    a = ap.parse_args()
    out = Path(a.out); (out / "sheets").mkdir(parents=True, exist_ok=True); skip = set(a.skip.split(","))
    global FPS
    plan = json.load(open(a.plan)); segs = tl_segments(plan)
    if "fps" in plan:
        FPS = float(plan["fps"])
    global VLOG
    VLOG = str(plan.get("schema", "")).startswith("vlog-timeline-plan")
    cache_f = out / "transcript-cache.json"
    if cache_f.exists(): CACHE.update(json.load(open(cache_f)))
    st = os.stat(a.dialogue); CACHE["_id"] = f"{Path(a.dialogue).name}:{st.st_size}:{int(st.st_mtime)}"
    x = load_audio(a.dialogue); db = frames_db(x); voiced, thr = voiced_mask(db)
    if a.words and os.path.exists(a.words):
        d = json.load(open(a.words)); words = [(s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000, s["text"].strip()) for s in d["transcription"] if s["text"].strip()]
    else:
        with tempfile.TemporaryDirectory() as d:
            w16 = f"{d}/a.wav"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.dialogue, "-ar", "16000", "-ac", "1", w16], check=True)
            words = whisper_words(w16, f"{d}/w")
        json.dump(dict(transcription=[dict(offsets=dict(**{"from": int(s * 1000), "to": int(e * 1000)}), text=" " + t) for s, e, t in words]), open(out / "words.json", "w"))
    # merge whisper sub-word tokens ("'m", "bots") into the previous word
    merged = []
    for s, e, t in words:
        if merged and (t.startswith("'") or not re.match(r"[A-Za-z0-9\"(]", t)): ms, me, mt = merged[-1]; merged[-1] = (ms, e, mt + t)
        else: merged.append((s, e, t))
    words = merged
    G = json.load(open(a.graphics)) if a.graphics else None
    A = json.load(open(a.audio_cues)) if a.audio_cues else None
    if A is not None: A["_project"] = a.project or "."
    verdicts = json.load(open(a.verdicts)) if a.verdicts else None
    script_text = open(a.script).read() if a.script else ""
    flags, join_sheet = Flags(), []
    SCRIPT_REPEATS.update(script_repeats(script_text) if script_text else set())
    if "joins" not in skip: check_joins(segs, x, db, voiced, words, flags, join_sheet)
    if "speech" not in skip: check_speech(segs, x, db, voiced, words, flags, a.deep, script_text)
    if G and a.render and "picture" not in skip: check_picture(G, a.render, flags, out / "sheets", [tuple(map(float, w.split("-"))) for w in a.picture_windows.split(",") if w] or None)
    if G and "plan" not in skip: check_plan(G, x, voiced, flags, a.project)
    if "audio" not in skip: check_audio(x, db, voiced, A, G, verdicts, a.render, flags)
    if "facts" not in skip: check_facts(a.project, flags)
    if "tags" not in skip: check_tags(a.render, flags, out)
    import tools.editing.longform.cut_qa_checks as X
    if "endings" not in skip: X.check_word_endings(segs, x, words, flags, vlog=VLOG)
    if "audio" not in skip: X.check_duck(A, a.project, segs, voiced, flags)
    srcs = dict(p.split("=", 1) for p in a.sources.split(",") if "=" in p)
    if "truncation" not in skip: X.check_truncation(segs, srcs, batch_transcribe, flags, load_audio)
    if "sync" not in skip: X.check_sync(segs, x, dict(p.split("=", 1) for p in a.sources.split(",") if "=" in p), flags)
    if script_text and "close" not in skip: X.check_close(x, script_text, batch_transcribe, flags)
    if G and "anchors" not in skip: X.check_anchors(G, words, a.anchors or (str(Path(a.project) / "edit" / "page-anchors.json") if a.project else None), flags)
    if a.prev_plan: X.promote_changed(flags, X.changed_joins(segs, tl_segments(json.load(open(a.prev_plan)))), x, batch_transcribe, Path(a.prev_plan).stem)
    json.dump(CACHE, open(cache_f, "w"))
    tmap = timestamp_map(segs, tl_segments(json.load(open(a.prev_plan))) if a.prev_plan else None)
    order = {"block": 0, "review": 1, "listen": 2}
    def rank(f):
        w = re.findall(r"after '([^']+)'|\('([^' .]+)", f["what"]); last = next((x for g in w for x in g if x), "")
        k = (norm_words(last) or [""])[-1]
        return f.get("size", 0) * (1.6 if f["check"].startswith("join") else 1.0) * (1.8 if k in OPEN_WORDS else 1.0)
    for f in flags.items:
        if f["severity"] == "listen": f["rank_score"] = round(rank(f), 3)
    listen = sorted([f for f in flags.items if f["severity"] == "listen"], key=lambda f: -f["rank_score"])
    F = sorted([f for f in flags.items if f["severity"] != "listen"], key=lambda f: (order[f["severity"]], f["t"])) + listen
    if "joins" not in skip: draw_join_pictures(F, join_sheet, segs, a.render, x, words, out / "sheets")
    json.dump(dict(plan=a.plan, dialogue=a.dialogue, render=a.render, flags=F, joins=join_sheet, timestamp_map=tmap), open(out / "flags.json", "w"), indent=1)
    blocks = sum(f["severity"] == "block" for f in F); reviews = sum(f["severity"] == "review" for f in F)
    md = ["---", "type: report", f"description: Automated cut QA for {Path(a.plan).name}: {blocks} block, {reviews} review, {len(F) - blocks - reviews} listen.", "---", "",
          f"# Cut QA: {Path(a.plan).name}", "", f"{len(segs)} segments, {segs[-1]['t1']:.1f} s. {blocks} block, {reviews} review, {len(F) - blocks - reviews} listen. "
          "Block = fix before Sid watches. Review = look or listen, then fix or note why it is fine. Listen = the largest pauses and fragments, "
          "ranked (top 30 shown and strung together in listen-reel.wav, ~2 min; all in flags.json): sound alone cannot tell a natural pause from an odd one, so hear these before Sid's watch.", "", "| At | Check | Severity | What |", "|---|---|---|---|"]
    LISTEN_TOP = 30
    shown_listen = 0
    for f in F:
        if f["severity"] == "listen":
            shown_listen += 1
            if shown_listen > LISTEN_TOP: continue
        rel = Path(f["sheet"]).relative_to(out) if f.get("sheet") else None
        extra = (f" [join picture]({rel})" if rel.name.startswith("join-") else f" ![]({rel})") if rel else ""
        md.append(f"| {f['at']} | {f['check']} | {f['severity']} | {f['what'].replace('|', '/')}{extra} |")
    md += ["", "## Join transcript sheet", "", "Read every cut once: missing or swallowed words, odd grammar and restarts show up here. Flagged joins link their "
           "picture (cut_view.py: frames, waveform, silences, words and the cut line, +-1.5 s); look at it before listening.", "", "| At | Cut | Around the cut (+-3 s) |", "|---|---|---|"]
    pic = lambda j: f" [picture]({Path(j['sheet']).relative_to(out)})" if j.get("sheet") else ""
    md += [f"| {j['at']} | {j['cut']} | {j['around'].replace('|', '/')}{pic(j)} |" for j in join_sheet]
    if tmap: md += ["", "## Timestamp map (this version -> previous version)", "", "| This | Previous |", "|---|---|"] + [f"| {a_} | {b_} |" for a_, b_ in tmap]
    (out / "report.md").write_text("\n".join(md) + "\n")
    # listen reel: the top listening moments, +-1.5 s each, a short beep between them, in rank order
    top = [f for f in F if f["severity"] == "listen"][:30]
    if top:
        beep = (0.15 * np.sin(2 * np.pi * 1000 * np.arange(int(0.12 * SR)) / SR)).astype(np.float32); gap = np.zeros(int(0.25 * SR), np.float32)
        parts, idx, pos = [], [], 0.0
        for i, f in enumerate(top, 1):
            seg = x[max(0, int((f["t"] - 1.5) * SR)): int((f["t"] + 1.5) * SR)]
            idx.append(f"{i:2d}. reel {pos:6.1f} s  -> video {f['at']}  {f['what']}")
            parts += [seg, gap, beep, gap]; pos += (len(seg) + 2 * len(gap) + len(beep)) / SR
        reel = np.concatenate(parts); pcm = (np.clip(reel, -1, 1) * 32767).astype("<i2").tobytes()
        with open(out / "listen-reel.wav", "wb") as fh:
            fh.write(b"RIFF" + (36 + len(pcm)).to_bytes(4, "little") + b"WAVEfmt " + (16).to_bytes(4, "little") + (1).to_bytes(2, "little") + (1).to_bytes(2, "little")
                     + SR.to_bytes(4, "little") + (SR * 2).to_bytes(4, "little") + (2).to_bytes(2, "little") + (16).to_bytes(2, "little") + b"data" + len(pcm).to_bytes(4, "little") + pcm)
        (out / "listen-reel.txt").write_text("\n".join(idx) + "\n")
    print(json.dumps(dict(block=blocks, review=reviews, listen=len(F) - blocks - reviews, report=str(out / "report.md"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
