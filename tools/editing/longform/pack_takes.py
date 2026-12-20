#!/usr/bin/env python3
"""Pack local take transcripts into timed phrase lines, one section per take, for choosing RETAKEs.

    pack_takes.py TRANSCRIPT.json [MORE.json | DIR ...] [-o takes-packed.md] [--gap 0.5] [--json]
                  [--media-root DIR ...] [--no-audio]
    pack_takes.py edit/transcripts/source/ -o edit/takes-packed.md
    pack_takes.py --self-test

Each take becomes `## <take> (duration, N phrases)` followed by lines `[012.34-015.67] text` in source seconds.
A phrase breaks wherever the gap between two words is 0.5 s or more, so two attempts at the same line sit on
separate, timed lines and the better one can be picked (and marked RETAKE in transcript-edit.md) from text alone,
then confirmed by ear with slice_transcribe.py / audio_envelope.py and by eye with cut_view.py.

Reads the local transcripts this skill already makes (never calls a transcription service):
- normalised source transcripts (`edit/transcripts/source/*.json`: {"words": [{"text", "start_s", "end_s"}]}, whisper
  token pieces where a piece without a leading space continues the previous word: " chat" "b" "ots" -> "chatbots");
- raw whisper.cpp JSON (`{"transcription": [{"offsets": {"from", "to"}, "text", "tokens"}]}`), word-level as
  cut_qa.py / slice_transcribe.py write it (`-ml 1 -sow`, words.json) or segment-level (expanded through its tokens);
- word lists with start/end seconds ({"words": [{"text", "start", "end", "type"}]}).
Whisper stretches a word over the silence before it (" So" 0.00-16.56 s); a word longer than 1.2 s is taken to start
0.5 s before its end, so the pause shows up as a break.

Whisper word times also close most pauses (each word ends where the next starts), so on a real take the word gaps
alone leave whole retake runs on one line. When the take's media can be found (the transcript's `source_path`,
looked up from the transcript's project folder and any --media-root, e.g. the SSD archive copy of the project), the
pauses are measured on the audio instead (10 ms frames, quiet = 15 dB over the take's floor, as cut_qa.py): each
stretch of sound between pauses of --gap or more is one line, with its measured start and end, holding the words
whisper placed nearest it. Lines from word times only show `~` after the times. Media is only read.

Grouping method adapted from video-use `helpers/pack_transcripts.py` (group_into_phrases), MIT License,
Copyright (c) 2026 Browser Use. Their Scribe (paid) transcription input is not used here.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

GAP_S = 0.5            # phrase break (video-use default)
LONG_WORD_S = 1.2      # longer than this = whisper absorbed a pause into the word
LONG_WORD_KEEP_S = 0.5
PUNCT = re.compile(r"^[^\w\"(\[]")


# ---------------------------------------------------------------- reading transcripts
def _pieces_from_whisper_cpp(d: dict) -> list[tuple[float, float, str]]:
    out = []
    for seg in d.get("transcription", []):
        text = seg.get("text", "")
        if not text.strip():
            continue
        if len(text.split()) <= 1 or not seg.get("tokens"):
            o = seg["offsets"]; out.append((o["from"] / 1000, o["to"] / 1000, text))
            continue
        for tok in seg["tokens"]:
            t = tok.get("text", "")
            if not t.strip() or t.strip().startswith("[_"):
                continue
            o = tok["offsets"]; out.append((o["from"] / 1000, o["to"] / 1000, t))
    return out


def _pieces_from_word_list(words: list) -> list[tuple[float, float, str]]:
    out = []
    for w in words:
        if isinstance(w, (list, tuple)):
            s, e, t = float(w[0]), float(w[1]), str(w[2]); out.append((s, e, t)); continue
        kind = w.get("type", "word")
        if kind == "spacing":
            continue
        s = w.get("start_s", w.get("start")); e = w.get("end_s", w.get("end", s)); t = w.get("text") or w.get("word") or ""
        if s is None or not str(t).strip():
            continue
        if kind == "audio_event" and not t.strip().startswith("("):
            t = f" ({t.strip()})"
        out.append((float(s), float(e if e is not None else s), str(t)))
    return out


def merge_pieces(pieces: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Join sub-word pieces into words. Whisper pieces: a piece without a leading space continues the previous word.
    Lists of whole words (no leading spaces anywhere): only apostrophe and punctuation pieces are joined."""
    whisper_style = any(t[:1] == " " for _, _, t in pieces)
    words: list[tuple[float, float, str]] = []
    for s, e, t in pieces:
        bare = t.strip()
        if not bare:
            continue
        cont = (t[:1] != " ") if whisper_style else (bare.startswith("'") or bool(PUNCT.match(bare)))
        if words and cont:
            ws, we, wt = words[-1]; words[-1] = (ws, max(we, e), wt + bare)
        else:
            words.append((s, e, bare))
    return words


def load_words(path: str | Path) -> list[tuple[float, float, str]]:
    """Whole words (start_s, end_s, text) from any local transcript format listed in the module docstring."""
    d = json.loads(Path(path).read_text())
    if isinstance(d, list):
        pieces = _pieces_from_word_list(d)
    elif "transcription" in d:
        pieces = _pieces_from_whisper_cpp(d)
    elif "words" in d:
        pieces = _pieces_from_word_list(d["words"])
    else:
        raise ValueError(f"{path}: no 'words' or 'transcription' list")
    return merge_pieces(sorted(pieces, key=lambda p: p[0]))


def tidy_words(words: list[tuple[float, float, str]]) -> list[tuple[float, float, str]]:
    """Shorten words whisper stretched over a preceding pause (start moved to end - 0.5 s)."""
    return [((max(s, e - LONG_WORD_KEEP_S) if e - s > LONG_WORD_S else s), e, t) for s, e, t in words]


# ---------------------------------------------------------------- audio pauses
def audio_islands(media: str | Path, gap: float = GAP_S, sr: int = 16000, hop_s: float = 0.01) -> list[tuple[float, float]]:
    """Speech islands of a take: the sound between quiet runs of `gap` seconds or more, measured like cut_qa.py's voiced
    mask (quiet = at most 15 dB over the take's 10th-percentile floor, and at most -52 dB). Islands under 0.05 s (clicks)
    are dropped. Needs numpy (workspace venv); without it, pack() falls back to word times."""
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(media), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32); h = int(sr * hop_s); n = len(x) // h
    if n == 0:
        return []
    db = 20 * np.log10(np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)
    quiet = db <= max(float(np.percentile(db, 10)) + 15, -52)
    pauses, i = [(0, 0)], 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if (j - i) * hop_s >= gap or i == 0 or j == n:
                pauses.append((i, j))
            i = j
        else:
            i += 1
    pauses.append((n, n))
    return [(round(a * hop_s, 2), round(b * hop_s, 2)) for (_, a), (b, _) in zip(pauses, pauses[1:]) if (b - a) * hop_s >= 0.05]


def find_media(transcript: Path, roots: list[str]) -> Path | None:
    """The take's media: `source_path` from the transcript, relative to the transcript's project folder (any parent)
    or to a --media-root."""
    try:
        d = json.loads(transcript.read_text())
    except Exception:
        return None
    rel = d.get("source_path") if isinstance(d, dict) else None
    if not rel:
        return None
    if Path(rel).is_absolute():
        return Path(rel) if Path(rel).exists() else None
    for base in [*transcript.resolve().parents, *map(Path, roots)]:
        if (base / rel).exists():
            return base / rel
    return None


# ---------------------------------------------------------------- phrases
def group_phrases(words: list[tuple[float, float, str]], gap: float = GAP_S, islands: list[tuple[float, float]] | None = None) -> list[dict]:
    """Phrases of a take. Without audio: break wherever the gap between words is >= gap seconds (after shortening words
    whisper stretched over a pause, tidy_words). With the take's speech islands (audio_islands): one line per island
    that has words, its edges measured; each word joins the island nearest its start + 0.1 s (a stretched word: its
    end - 0.4 s). That anchor put the fewest edge words on the wrong side of a pause on the memory video's takes (41 of
    316 lines on the windowed full read, against 74 for the word middle), so read a line's first and last word with care."""
    if not words:
        return []
    if islands:
        lines: dict[int, list[str]] = {}
        for s_, e, t in words:
            c = (s_ if e - s_ <= LONG_WORD_S else e - LONG_WORD_KEEP_S) + 0.1
            k = min(range(len(islands)), key=lambda i: 0 if islands[i][0] <= c <= islands[i][1] else min(abs(islands[i][0] - c), abs(islands[i][1] - c)))
            lines.setdefault(k, []).append(t)
        return [dict(start=islands[k][0], end=islands[k][1], text=" ".join(ts), measured=True) for k, ts in sorted(lines.items())]
    words = tidy_words(words)
    out, cur = [], [words[0]]
    for w in words[1:]:
        if w[0] - max(x[1] for x in cur) >= gap:
            out.append(cur); cur = []
        cur.append(w)
    out.append(cur)
    return [dict(start=round(p[0][0], 2), end=round(p[-1][1], 2), text=" ".join(w[2] for w in p), measured=False) for p in out]


def fmt_dur(s: float) -> str:
    return f"{s:.1f}s" if s < 60 else f"{int(s // 60)}m {s % 60:04.1f}s"


def take_name(path: Path) -> str:
    try:
        d = json.loads(path.read_text())
        if isinstance(d, dict) and d.get("source_id"):
            return str(d["source_id"])
    except Exception:
        pass
    return path.stem


def pack(paths: list[Path], gap: float = GAP_S, media_roots: list[str] | None = None, use_audio: bool = True) -> list[dict]:
    takes = []
    for p in paths:
        try:
            words = load_words(p)
        except Exception as ex:   # transcription plans, ledgers and other JSON in the folder
            print(f"skip {p.name}: {ex}", file=sys.stderr); continue
        if not words:
            print(f"skip {p.name}: no words", file=sys.stderr); continue
        media = find_media(p, media_roots or []) if use_audio else None
        islands = None
        if media:
            try:
                islands = audio_islands(media, gap)
            except Exception as ex:
                print(f"{p.name}: pauses not measured ({ex}); using word times", file=sys.stderr)
        ph = group_phrases(words, gap, islands)
        takes.append(dict(take=take_name(p), file=str(p), media=str(media) if islands else None,
                          duration_s=round(ph[-1]["end"] - ph[0]["start"], 2) if ph else 0.0, phrases=ph))
    return takes


def to_markdown(takes: list[dict], gap: float = GAP_S) -> str:
    md = ["---", "type: transcript",
          f"description: Packed take transcripts, {len(takes)} take(s), phrases broken on pauses of {gap:g} s or more, for picking retakes.",
          "tags: [edit, transcript, retakes]", "---", "", "# Takes, packed", "",
          f"Source seconds. A new line starts after any pause of {gap:g} s or more (measured on the take's audio where it was found). "
          "`~` = line edges from whisper word times only (run early, close pauses). Confirm a pick by ear before marking it RETAKE.", ""]
    for t in takes:
        md += [f"## {t['take']} ({fmt_dur(t['duration_s'])}, {len(t['phrases'])} phrases)", ""]
        md += [f"pauses measured on {Path(t['media']).name}" if t.get("media") else "no media found: word times only (pass --media-root)", ""]
        md += [f"[{p['start']:06.2f}-{p['end']:06.2f}]{'' if p.get('measured') else '~'} {p['text']}" for p in t["phrases"]]
        md.append("")
    return "\n".join(md)


def expand(inputs: list[str]) -> list[Path]:
    out = []
    for i in inputs:
        p = Path(i)
        out += sorted(p.glob("*.json")) if p.is_dir() else [p]
    return out


# ---------------------------------------------------------------- self-test
def self_test() -> int:
    ok = True
    def check(name, cond, extra=""):
        nonlocal ok; ok &= bool(cond); print(("ok   " if cond else "FAIL ") + name + (f"  ({extra})" if extra and not cond else ""))
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        # 1) normalised whisper pieces: stretched first word, sub-word pieces, a 0.6 s gap, a 0.4 s gap
        norm = dict(source_id="take-a", words=[dict(text=" So", start_s=0, end_s=16.56), dict(text=" the", start_s=16.56, end_s=16.7),
                    dict(text=" chat", start_s=16.7, end_s=17.0), dict(text="b", start_s=17.0, end_s=17.1), dict(text="ots", start_s=17.1, end_s=17.3),
                    dict(text=".", start_s=17.3, end_s=17.4), dict(text=" Again", start_s=18.0, end_s=18.3), dict(text=" the", start_s=18.7, end_s=18.8),
                    dict(text=" chatbots", start_s=18.8, end_s=19.3)])
        (d / "a.json").write_text(json.dumps(norm))
        # 2) whisper.cpp word-level (-ml 1 -sow), as cut_qa.py writes words.json
        wc = dict(transcription=[dict(offsets={"from": f, "to": t}, text=x) for f, t, x in
                                 [(1000, 1300, " Hello"), (1300, 1600, " world"), (2300, 2600, " hello"), (2600, 2700, " again")]])
        (d / "b.json").write_text(json.dumps(wc))
        # 3) whisper.cpp segment-level with tokens
        seg = dict(transcription=[dict(offsets={"from": 0, "to": 2000}, text=" I'm here",
                                       tokens=[dict(text="[_BEG_]", offsets={"from": 0, "to": 0}), dict(text=" I", offsets={"from": 100, "to": 200}),
                                               dict(text="'m", offsets={"from": 200, "to": 300}), dict(text=" here", offsets={"from": 900, "to": 1200})])])
        (d / "c.json").write_text(json.dumps(seg))
        # 4) word list with start/end and spacing entries (no leading spaces)
        sc = dict(words=[dict(text="One", start=0.0, end=0.3, type="word"), dict(text=" ", start=0.3, end=0.9, type="spacing"),
                         dict(text="two", start=0.9, end=1.2, type="word"), dict(text=",", start=1.2, end=1.2, type="word")])
        (d / "e.json").write_text(json.dumps(sc))
        (d / "plan.json").write_text(json.dumps(dict(calls=[])))
        a = load_words(d / "a.json")
        check("pieces merge into 'chatbots.'", any(t == "chatbots." for _, _, t in a))
        ta = pack([d / "a.json"])[0]
        check("take name from source_id", ta["take"] == "take-a")
        check("stretched first word does not swallow the pause", ta["phrases"][0]["start"] == 16.06)
        check("0.6 s gap breaks, 0.4 s gap does not", [p["text"] for p in ta["phrases"]] == ["So the chatbots.", "Again the chatbots"])
        tb = pack([d / "b.json"])[0]
        check("whisper.cpp words: 0.7 s gap breaks", [(p["start"], p["end"], p["text"]) for p in tb["phrases"]] == [(1.0, 1.6, "Hello world"), (2.3, 2.7, "hello again")])
        tc = pack([d / "c.json"])[0]
        check("segment tokens expand, [_BEG_] dropped, I'm joined", [p["text"] for p in tc["phrases"]] == ["I'm", "here"])
        te = pack([d / "e.json"])[0]
        check("start/end words: spacing ignored, comma joined", [p["text"] for p in te["phrases"]] == ["One", "two,"])
        takes = pack(expand([str(d)]))
        check("directory: non-transcript JSON skipped", len(takes) == 4)
        md = to_markdown(takes)
        check("markdown header and line format", "## take-a (3.2s, 2 phrases)" in md and "[016.06-017.40]~ So the chatbots." in md)
        # 5) whisper closes the pauses (each word ends where the next starts); the take's audio has a 0.8 s pause after
        #    "two", a 0.3 s one after "three", 0.7 s lead-in and 1 s tail
        try:
            import numpy  # noqa: F401
            (d / "media").mkdir()
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "aevalsrc='0.3*sin(2*PI*300*t)*(between(t\\,0.7\\,2.0)+between(t\\,2.8\\,4.0)+between(t\\,4.3\\,5.0))':s=16000:d=6",
                            str(d / "media" / "take.wav")], check=True)
            (d / "takes").mkdir()
            (d / "takes" / "f.json").write_text(json.dumps(dict(source_id="take-f", source_path="take.wav", words=[
                dict(text=" one", start_s=0.5, end_s=1.2), dict(text=" two", start_s=1.2, end_s=2.6),
                dict(text=" three", start_s=2.6, end_s=3.4), dict(text=" four.", start_s=3.4, end_s=4.5)])))
            tf = pack([d / "takes" / "f.json"])[0]
            check("no media found under the transcript's folders: word times only", tf["media"] is None and not any(p_["measured"] for p_ in tf["phrases"]))
            tf = pack([d / "takes" / "f.json"], media_roots=[str(d / "media")])[0]
            got = [(p_["start"], p_["end"], p_["text"], p_["measured"]) for p_ in tf["phrases"]]
            check("audio pause breaks the line; edges are the measured speech edges", got == [(0.7, 2.0, "one two", True), (2.8, 5.0, "three four.", True)], f"{got}")
            check("--no-audio keeps word times", not any(p_["measured"] for p_ in pack([d / "takes" / "f.json"], media_roots=[str(d / "media")], use_audio=False)[0]["phrases"]))
        except ImportError:
            print("skip audio pauses: numpy not available (run with the workspace venv)")
    print("self-test", "passed" if ok else "FAILED")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", help="transcript JSON files or folders of them")
    ap.add_argument("-o", "--out", help="write markdown here (default: stdout)")
    ap.add_argument("--gap", type=float, default=GAP_S, help="pause that starts a new phrase, seconds (default 0.5)")
    ap.add_argument("--json", action="store_true", help="print the takes as JSON instead of markdown")
    ap.add_argument("--media-root", action="append", default=[], help="another folder the transcripts' source_path can be found under (repeatable)")
    ap.add_argument("--no-audio", action="store_true", help="break on word gaps only; do not read the take media")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.inputs:
        ap.error("give transcript files or folders (or --self-test)")
    takes = pack(expand(a.inputs), a.gap, a.media_root, not a.no_audio)
    text = json.dumps(dict(gap_s=a.gap, takes=takes), indent=1) if a.json else to_markdown(takes, a.gap)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(text + "\n")
        print(json.dumps(dict(out=a.out, takes=len(takes), phrases=sum(len(t["phrases"]) for t in takes))))
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
