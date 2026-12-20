#!/usr/bin/env python3
"""Find and rank Short, Reel and Story moments in a finished long-form video, and inventory what it can reuse.

Local and deterministic: reads word timings, the on-screen graphics windows, chapters and (when the 7-day
check has run) the audience-retention curve. Writes moments.json and moments.md. Weights live in
../references/scoring.md; they are first guesses, so the agent reviews the ranking and Sid decides.

Clip rules (2026-10-21, methods restated from OpenShorts and AutoClip, both MIT; see ../references/scoring.md):
- a span that opens on a back-reference or mid-thought ("And...", "So...", "First, ..." straight on from the sentence
  before, not at a chapter or after a 1 s pause) gets an earlier-start variant (start moved back at most 20 s to where
  the idea begins, end unchanged) and the opening span itself is not ranked;
- a span never ends on a question that the next sentence answers (that question opens the next topic), on a setup
  line whose payoff comes next ("...and I can show you."), or on a chapter's first line; an "And/So/But" line that opens a new beat (chapter start or after a pause) opens clean;
- picks overlap each other by less than 25% of the shorter span;
- every candidate carries word-snapped handles (cut_in/cut_out: up to 0.35 s lead, 0.45 s tail, never into a
  neighbouring word) and a first_1_5s flag (face, visible_event or unknown) from the graphics plan;
- every pick has an empty `point` slot: the agent writes one plain line per candidate (same line = same point) and
  `dedup-points` keeps only the higher-scored candidate of each point, promoting reserves.

  python3 find_moments.py --words W.json --duration 751.9 --out-dir publish/derivatives \
      [--visuals graphics-plan.json] [--chapters chapters.md] [--retention retention.csv] [--top 10]
  python3 find_moments.py dedup-points --out-dir publish/derivatives --labels points.json
  python3 find_moments.py --self-test
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

WEIGHTS = {"standalone": 0.25, "hook": 0.25, "closure": 0.15, "visual": 0.10, "length": 0.15, "retention": 0.10}
MIN_S, MAX_S, IDEAL = 20.0, 100.0, (45.0, 90.0)   # shorts-pattern-analysis: <50 s 0.71x, 65-100 s better when each 20 s adds a reveal
STORY_MAX_S = 15.0
MAX_OVERLAP = 0.25        # OpenShorts clip_selection.dedupe_overlapping: 0.5 let the same punchline out twice
START_BACK_MAX_S = 20.0   # AutoClip boundaries.MAX_LEAD_SEC: how far a start may move back to where the idea begins
CLEAN_OPEN = 0.75         # score_standalone at or above this opens clean enough (a soft "so/and" is fine in Sid's voice)
NEXT_TOPIC_GAP_S = 2.0    # a closing question followed by speech within this gap opens the next topic
LEAD_S, TAIL_S = 0.35, 0.45   # OpenShorts snap_clip_to_words: handles into the silence, at most half the gap to a neighbour
FIRST_S = 1.5             # AutoClip what-drives-views finding 2: a face or a visible event by ~1.5 s
RESERVE = 5               # extra non-overlapping picks kept so dedup-points can refill the slate
FACE_KINDS = {"face", "a-roll", "aroll", "talking-head", "camera"}
# Openers that point back at something the viewer of a clip never saw.
BACKREF_STRONG = {"it", "this", "that", "these", "those", "they", "them", "which", "also", "then", "here", "there"}
BACKREF_SOFT = {"so", "and", "but", "because", "or", "now", "well", "anyway", "okay", "like"}
BACKREF_PHRASES = ("as i said", "like i said", "remember", "earlier", "we just", "i just said", "the other one",
                   "this one", "as we saw", "going back", "before that", "the same thing")
# Mid-thought openers: a connective that carries on the sentence before, or a step of a list announced earlier
# ("First, its own instructions."). They score as soft for standing alone but still get the earlier-start variant,
# unless the line opens a chapter or follows a real pause (a new beat).
MID_THOUGHT = {"and", "so", "but", "because", "or", "like"}
LIST_STEP = re.compile(r"\W*(first|second|third|next|finally|lastly)\s*,", re.I)
NEW_BEAT_PAUSE_S = 1.0
# Setup lines promise what comes next ("...and I can show you.", "Here's why.", a line ending on a colon); a span
# that ends on one cuts before the payoff. A longer "Here's how I like to edit my videos." is a complete line (in the
# memory video, Sid quoting what he tells the agent), so the head form only counts on short lines.
SETUP_TAIL = re.compile(r"\b(i can show you|i'll show you|i will show you|let me show you|show you how|here's how|"
                        r"here is how|look at this|check this out|watch this|take a look|like this|for example)\W*$", re.I)
SETUP_HEAD = re.compile(r"\W*(here's|here is|here are|this is how|let me show|let's look at|let's see)\b", re.I)
SETUP_HEAD_MAX_WORDS = 5
CONTRAST = {"not", "isn't", "doesn't", "don't", "never", "no", "nothing", "but", "instead", "actually", "wrong", "isn’t", "doesn’t"}
NARRATIVE = ("i was", "i had", "i asked", "i told", "i tried", "i spent", "for example", "the other day", "last week")


# ---------- inputs ----------

def load_words(path: Path) -> list[tuple[float, float, str]]:
    """An .srt (preferred when it was reconciled with the script), whisper.cpp JSON (transcription[].offsets in ms),
    or a plain list of {start, end, word} in seconds. SRT word times are spread evenly across each cue."""
    if path.suffix.lower() == ".srt":
        out = []
        for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
            m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)", block)
            if not m:
                continue
            g = [int(x) for x in m.groups()]
            a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
            b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
            text = " ".join(block[m.end():].split())
            toks = text.split()
            for k, t in enumerate(toks):
                out.append((a + (b - a) * k / len(toks), a + (b - a) * (k + 1) / len(toks), t))
        return out
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = []
    if isinstance(data, dict) and "transcription" in data:
        for s in data["transcription"]:
            t = s["text"].strip()
            if t:
                raw.append((s["offsets"]["from"] / 1000, s["offsets"]["to"] / 1000, t))
    else:
        raw = [(float(w["start"]), float(w["end"]), str(w["word"]).strip()) for w in data if str(w["word"]).strip()]
    words: list[tuple[float, float, str]] = []
    for a, b, t in raw:   # merge whisper sub-word pieces ("'s", "bots", ".") onto the previous word
        if words and (t.startswith("'") or t.startswith("’") or not re.match(r"[A-Za-z0-9\"(]", t)):
            wa, _, ws = words[-1]
            words[-1] = (wa, b, ws + t)
        else:
            words.append((a, b, t))
    return words


def load_visuals(path: Path | None) -> list[dict]:
    """A list of {name, kind, start, end} in seconds, or an edit graphics plan ({fps, pages, pops} with F/N frames)."""
    if not path:
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return [{"name": v["name"], "kind": v.get("kind", "graphic"), "start": float(v["start"]), "end": float(v["end"])}
                for v in data if str(v.get("kind", "graphic")).lower() not in FACE_KINDS]
    fps = float(data.get("fps") or 30000 / 1001)
    out = []
    for kind in ("pages", "pops"):
        for v in data.get(kind) or []:
            frames = v.get("out_frames") or v.get("N") or 0
            out.append({"name": v["name"], "kind": kind[:-1], "start": v["F"] / fps, "end": (v["F"] + frames) / fps})
    return sorted(out, key=lambda v: v["start"])


def load_aroll(path: Path | None) -> list[tuple[float, float]]:
    """Windows where the camera A-roll (Sid's face) plays: the edit graphics plan's `pieces` ({rec, n} in timeline
    frames), or list entries whose kind is face/a-roll/talking-head. Empty when the plan does not say."""
    if not path:
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return sorted((float(v["start"]), float(v["end"])) for v in data if str(v.get("kind", "")).lower() in FACE_KINDS)
    fps = float(data.get("fps") or 30000 / 1001)
    return sorted((p["rec"] / fps, (p["rec"] + p["n"]) / fps) for p in data.get("pieces") or [] if "rec" in p and "n" in p)


def load_chapters(path: Path | None) -> list[tuple[float, str]]:
    if not path:
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(\d+):(\d\d)(?::(\d\d))?\s+(.+)$", line.strip())
        if m:
            h, mm, ss = (0, int(m.group(1)), int(m.group(2))) if m.group(3) is None else (int(m.group(1)), int(m.group(2)), int(m.group(3)))
            out.append((h * 3600 + mm * 60 + ss, m.group(4).strip()))
    return out


def load_retention(path: Path | None) -> list[tuple[float, float]]:
    """CSV with a time column (seconds, or a 0-1 share of the video) and a retention column (relative or absolute)."""
    if not path:
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        parts = [p.strip() for p in line.split(",")]
        try:
            rows.append((float(parts[0]), float(parts[1])))
        except (ValueError, IndexError):
            continue
    return rows


# ---------- structure ----------

def sentences(words: list[tuple[float, float, str]]) -> list[dict]:
    """Sentences with their first and last word index (i0, i1) into `words`, for word-snapped handles."""
    out, cur, i0 = [], [], 0
    for i, w in enumerate(words):
        if not cur:
            i0 = i
        cur.append(w)
        nxt_gap = words[i + 1][0] - w[1] if i + 1 < len(words) else 9.0
        if re.search(r"[.?!][\"')]*$", w[2]) or nxt_gap >= 1.2:
            out.append({"start": cur[0][0], "end": cur[-1][1], "text": " ".join(x[2] for x in cur), "gap_after": nxt_gap,
                        "n": len(cur), "i0": i0, "i1": i})
            cur = []
    if cur:
        out.append({"start": cur[0][0], "end": cur[-1][1], "text": " ".join(x[2] for x in cur), "gap_after": 9.0,
                    "n": len(cur), "i0": i0, "i1": len(words) - 1})
    return out


def norm(t: str) -> list[str]:
    return [re.sub(r"[^a-z0-9'’]", "", w.lower()) for w in t.split()]


# ---------- scoring ----------

def score_standalone(first: str) -> tuple[float, str]:
    toks = [t for t in norm(first) if t]
    low = " ".join(toks)
    if not toks:
        return 0.0, "empty"
    if any(p in low for p in BACKREF_PHRASES):
        return 0.2, "refers back to earlier in the video"
    if toks[0] in BACKREF_STRONG:
        return 0.3, f"opens on '{toks[0]}', which points at something unseen"
    if toks[0] in BACKREF_SOFT:
        return 0.75, f"opens on '{toks[0]}' (trim or keep; usually fine in Sid's voice)"
    early = [t for t in toks[1:5] if t in {"it", "this", "they", "them", "those", "these"}]
    if early and len(toks) <= 8:
        return 0.55, f"'{early[0]}' early in a short line, with nothing it refers to yet"
    return 1.0, "opens clean"


def score_hook(first: str) -> tuple[float, list[str]]:
    toks = [t for t in norm(first) if t]
    why, s = [], 0.0
    if "?" in first:
        s += 0.35; why.append("question")
    if any(t in CONTRAST for t in toks):
        s += 0.3; why.append("contrast or negation")
    if any(re.search(r"\d", t) for t in toks):
        s += 0.2; why.append("number")
    if any(t in ("you", "your", "you're", "yourself") for t in toks):
        s += 0.15; why.append("speaks to the viewer")
    if len(toks) <= 14:
        s += 0.2; why.append("short first line")
    elif len(toks) > 25:
        s -= 0.2; why.append("long first line")
    return max(0.0, min(1.0, s)), why


def score_length(d: float) -> float:
    lo, hi = IDEAL
    if lo <= d <= hi:
        return 1.0
    if d < lo:
        return max(0.0, 0.4 + 0.6 * (d - MIN_S) / (lo - MIN_S))
    return max(0.0, 0.4 + 0.6 * (MAX_S - d) / (MAX_S - hi))


def coverage(a: float, b: float, visuals: list[dict]) -> tuple[float, list[str]]:
    covered, names = 0.0, []
    for v in visuals:
        o = min(b, v["end"]) - max(a, v["start"])
        if o > 0.3:
            covered += o
            names.append(v["name"])
    return min(1.0, covered / max(b - a, 1e-6)), names


def retention_score(a: float, b: float, curve: list[tuple[float, float]], duration: float) -> float | None:
    if not curve:
        return None
    if max(t for t, _ in curve) <= 1.0:   # share of the video
        curve = [(t * duration, r) for t, r in curve]
    inside = [r for t, r in curve if a <= t <= b]
    if not inside:
        return None
    mean_all = sum(r for _, r in curve) / len(curve)
    rel = (sum(inside) / len(inside)) / mean_all if mean_all else 1.0
    return max(0.0, min(1.0, 0.5 + (rel - 1.0)))   # 1.0 = held 50% better than average, 0.5 = average


def next_topic_question(sents: list[dict], j: int) -> bool:
    """Sentence j is a question that the following speech goes on to answer: it opens the next topic, so a span
    must not end on it (AutoClip boundaries._drop_trailing_question: end on the answer, not on the next question)."""
    s = sents[j]
    return bool(re.search(r"\?[\"')]*$", s["text"])) and j + 1 < len(sents) and sents[j + 1]["start"] - s["end"] < NEXT_TOPIC_GAP_S


def setup_line(sents: list[dict], j: int) -> bool:
    """Sentence j sets up what the next sentence delivers (a tail like "I can show you", a short "Here's why."
    line, or a colon at the end) and speech follows within NEXT_TOPIC_GAP_S: a span must not end on it."""
    s = sents[j]
    if j + 1 >= len(sents) or sents[j + 1]["start"] - s["end"] >= NEXT_TOPIC_GAP_S:
        return False
    t = s["text"].strip().replace("\u2019", "'")
    return (t.endswith(":") or bool(SETUP_TAIL.search(t))
            or (bool(SETUP_HEAD.match(t)) and len(t.split()) <= SETUP_HEAD_MAX_WORDS))


def mid_thought(sents: list[dict], i: int, chapters) -> str | None:
    """The opener when sentence i carries on the one before ('and', 'so', a list step); None at the first sentence,
    a chapter start or after a pause of NEW_BEAT_PAUSE_S or more, where the same word opens a new beat."""
    s = sents[i]
    if i == 0 or sents[i - 1]["gap_after"] >= NEW_BEAT_PAUSE_S or any(abs(t - s["start"]) <= 2.0 for t, _ in chapters):
        return None
    toks = [t for t in norm(s["text"]) if t]
    if toks and toks[0] in MID_THOUGHT:
        return toks[0]
    m = LIST_STEP.match(s["text"])
    return m.group(1).lower() if m else None


def idea_start(sents: list[dict], i: int, j: int, mid: list | None = None) -> int | None:
    """For a span i..j that opens on a back-reference or mid-thought: the nearest earlier sentence that opens clean
    and not mid-thought, at most START_BACK_MAX_S before sentence i and keeping the whole span within MAX_S. None
    when there is none."""
    for k in range(i - 1, -1, -1):
        if sents[i]["start"] - sents[k]["start"] > START_BACK_MAX_S or sents[j]["end"] - sents[k]["start"] > MAX_S:
            return None
        if score_standalone(sents[k]["text"])[0] >= CLEAN_OPEN and not (mid and mid[k]):
            return k
    return None


def handles(words: list[tuple[float, float, str]], i0: int, i1: int, duration: float) -> tuple[float, float]:
    """(cut_in, cut_out): a lead of up to LEAD_S before the first word and a tail of up to TAIL_S after the last,
    each at most half the silence to the neighbouring word, so no other word is cut in (OpenShorts snap_clip_to_words)."""
    ws, we = words[i0][0], words[i1][1]
    lead = LEAD_S if i0 == 0 else min(LEAD_S, max(0.0, ws - words[i0 - 1][1]) / 2)
    tail = TAIL_S if i1 + 1 >= len(words) else min(TAIL_S, max(0.0, words[i1 + 1][0] - we) / 2)
    return round(max(0.0, ws - lead), 3), round(min(duration or we + tail, we + tail), 3)


def first_seconds(t0: float, visuals: list[dict], aroll: list[tuple[float, float]]) -> tuple[str, str]:
    """What is on screen in the first FIRST_S of the Short: a sketch page drawing (visible_event), the camera A-roll
    (face), another graphic arriving (visible_event), or unknown when the plan does not say. A flag, not a filter;
    the face framer can replace `unknown` later."""
    t1 = t0 + FIRST_S

    def ov(a: float, b: float) -> float:
        return max(0.0, min(t1, b) - max(t0, a))
    page = next((v for v in visuals if v["kind"] == "page" and ov(v["start"], v["end"]) >= FIRST_S / 2), None)
    if page:
        return "visible_event", f"sketch page {page['name']} on screen"
    if sum(ov(a, b) for a, b in aroll) >= FIRST_S / 2:
        pop = next((v for v in visuals if ov(v["start"], v["end"]) > 0.3), None)
        return "face", "camera A-roll in the graphics plan" + (f", {pop['name']} on top" if pop else "")
    other = next((v for v in visuals if ov(v["start"], v["end"]) > 0.3), None)
    if other:
        return "visible_event", f"{other['kind']} {other['name']} arrives"
    return "unknown", "graphics plan does not say what is on screen" if visuals or aroll else "no graphics plan"


def build_candidates(sents: list[dict], visuals, curve, duration, chapters, words=None, aroll=None,
                     stats: dict | None = None) -> list[dict]:
    words, aroll = words or [], aroll or []
    stats = stats if stats is not None else {}
    stats.setdefault("dropped_trailing_question", 0)
    stats.setdefault("earlier_start_variants", 0)
    stats.setdefault("mid_thought_openers", 0)
    stats.setdefault("dropped_chapter_opener_end", 0)
    stats.setdefault("dropped_setup_end", 0)
    cands: dict[tuple[int, int], dict] = {}
    mid = [mid_thought(sents, i, chapters) for i in range(len(sents))]
    opens_chapter = [any(abs(t - x["start"]) <= 2.0 for t, _ in chapters) for x in sents]
    for i, s0 in enumerate(sents):
        stand, stand_why = score_standalone(s0["text"])
        if mid[i]:
            stand_why = f"opens mid-thought on '{mid[i]}' (carries on the sentence before)"
        elif stand == 0.75 and next(iter(norm(s0["text"])), "") in MID_THOUGHT:
            stand, stand_why = 1.0, "opens a new beat (chapter start or after a pause)"
        hook, hook_why = score_hook(s0["text"])
        for j in range(i, len(sents)):
            a, b = s0["start"], sents[j]["end"]
            d = b - a
            if d > MAX_S:
                break
            if d < MIN_S:
                continue
            if j > i and next_topic_question(sents, j):
                stats["dropped_trailing_question"] += 1   # i..j-1 is its own candidate: end on the answer
                continue
            if j > i and setup_line(sents, j):
                stats["dropped_setup_end"] += 1           # the payoff is the next sentence; end on it or before the setup
                continue
            if j > i and opens_chapter[j]:
                stats["dropped_chapter_opener_end"] += 1  # the chapter's first line starts the next idea, not this one
                continue
            last = sents[j]
            closure = (1.0 if re.search(r"[.!?][\"')]*$", last["text"]) else 0.5) * (1.0 if last["gap_after"] >= 0.3 else 0.7)
            vis, vis_names = coverage(a, b, visuals)
            ret = retention_score(a, b, curve, duration)
            parts = {"standalone": stand, "hook": hook, "closure": closure, "visual": vis, "length": score_length(d)}
            w = dict(WEIGHTS)
            if ret is None:
                w.pop("retention")
            else:
                parts["retention"] = ret
            total = sum(parts[k] * w[k] for k in w) / sum(w.values())
            chap = next((t for t, _ in chapters if abs(t - a) <= 2.0), None)
            if chap is not None:
                total = min(1.0, total + 0.03)
            c = {
                "id": f"s{i}-s{j}", "start": round(a, 2), "end": round(b, 2), "duration": round(d, 1), "score": round(total, 3),
                "parts": {k: round(v, 2) for k, v in parts.items()}, "hook_line": s0["text"], "last_line": last["text"],
                "why": {"standalone": stand_why, "hook": hook_why, "visuals": vis_names, "starts_at_chapter": chap is not None},
                "lane": "demo" if vis >= 0.7 else ("story" if vis <= 0.3 else "mixed (fix: push to 70% graphics or make it a face story)"),
                "transcript": " ".join(x["text"] for x in sents[i:j + 1]),
            }
            if words:
                c["first_word_start"], c["last_word_end"] = round(words[s0["i0"]][0], 3), round(words[last["i1"]][1], 3)
                c["cut_in"], c["cut_out"] = handles(words, s0["i0"], last["i1"], duration)
            c["first_1_5s"], c["first_1_5s_source"] = first_seconds(c.get("cut_in", a), visuals, aroll)
            cands[(i, j)] = c
    # Start earlier, never cut the payoff: a back-referencing or mid-thought opener points at its variant that starts
    # where the idea begins (same end). The variant is the i'..j span already scored above; the nearest original keeps
    # the link.
    for (i, j), c in cands.items():
        if c["parts"]["standalone"] >= CLEAN_OPEN and not mid[i]:
            continue
        k = idea_start(sents, i, j, mid)
        v = cands.get((k, j)) if k is not None else None
        if v is None:
            continue
        c["better_start"] = v["id"]
        if mid[i] and c["parts"]["standalone"] >= CLEAN_OPEN:
            stats["mid_thought_openers"] += 1
        if "variant_of" not in v or v["start_moved_s"] > c["start"] - v["start"]:
            if "variant_of" not in v:
                stats["earlier_start_variants"] += 1
            v["variant_of"], v["start_moved_s"] = c["id"], round(c["start"] - v["start"], 2)
    return list(cands.values())


def pick(cands: list[dict], top: int, max_overlap: float = MAX_OVERLAP) -> list[dict]:
    """Highest score first; skip a span that refers back when its earlier-start variant exists, and any span that
    overlaps a chosen one by max_overlap or more of the shorter span."""
    chosen = []
    for c in sorted(cands, key=lambda c: -c["score"]):
        if c.get("better_start"):
            continue
        if all(min(c["end"], k["end"]) - max(c["start"], k["start"]) < max_overlap * min(c["duration"], k["duration"]) for k in chosen):
            chosen.append(c)
        if len(chosen) >= top:
            break
    for n, c in enumerate(chosen, 1):
        c["rank"] = n
    return chosen


# ---------- inventory ----------

def inventory(sents, visuals, words, duration) -> dict:
    quotes = []
    for s in sents:
        n = len([t for t in norm(s["text"]) if t])
        stand, _ = score_standalone(s["text"])
        hook, why = score_hook(s["text"])
        if 6 <= n <= 20 and stand >= 0.75 and hook >= 0.3:
            quotes.append({"at": round(s["start"], 2), "line": s["text"], "signals": why})
    stories = []
    for i, s in enumerate(sents):
        if any(p in s["text"].lower() for p in NARRATIVE):
            j = i
            while j + 1 < len(sents) and sents[j + 1]["end"] - s["start"] < 70:
                j += 1
                if sents[j]["gap_after"] >= 1.0:
                    break
            stories.append({"start": round(s["start"], 2), "end": round(sents[j]["end"], 2), "opening": s["text"]})
    merged = []
    for st in stories:
        if merged and st["start"] <= merged[-1]["end"]:
            continue
        merged.append(st)
    return {
        "graphics": [{"name": v["name"], "kind": v["kind"], "start": round(v["start"], 2), "end": round(v["end"], 2),
                      "portrait_rerender": "possible if the page source exists under assets/motion/<name>/"} for v in visuals],
        "quotable_lines": quotes,
        "stories": merged,
        "speech_seconds": round(sum(b - a for a, b, _ in words), 1),
        "duration": duration,
    }


def story_clip(cands: list[dict]) -> dict | None:
    short = [c for c in cands if c["duration"] <= STORY_MAX_S + 0.5]
    if short:
        return max(short, key=lambda c: c["score"])
    return None


# ---------- output ----------

def mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


NOTES_HEAD = "## Agent notes"


def _cand_lines(c: dict) -> list[str]:
    head = f"### {c['rank']}. {mmss(c['start'])} to {mmss(c['end'])} ({c['duration']} s) `{c.get('id', '')}`"
    L = ["", head, "",
         f"- Hook: \"{c['hook_line']}\" ({', '.join(c['why']['hook']) or 'no hook signals'})",
         f"- Ends: \"{c['last_line']}\"",
         f"- Stands alone: {c['why']['standalone']}"]
    if c.get("variant_of"):
        L.append(f"- Start moved back {c['start_moved_s']} s from `{c['variant_of']}` so it opens where the idea begins (end unchanged)")
    if "cut_in" in c:
        L.append(f"- Cut: {mmss(c['cut_in'])} to {mmss(c['cut_out'])} (words {mmss(c['first_word_start'])} to {mmss(c['last_word_end'])})")
    L += [f"- First 1.5 s: {c.get('first_1_5s', 'unknown')} ({c.get('first_1_5s_source', '')})",
          f"- On screen: {', '.join(dict.fromkeys(c['why']['visuals'])) or 'A-roll only'}",
          f"- Point: {c.get('point') or '_(agent: one plain line; give two candidates the same line when they make the same point)_'}"]
    if c.get("same_point_as"):
        L.append(f"- Same point as `{c['same_point_as']}` (dropped)")
    L += [f"- Scores: {c['parts']}", "", f"> {c['transcript']}"]
    return L


def write_md(path: Path, result: dict, notes_tail: str | None = None) -> None:
    ranked, inv, story, inp = result["ranked"], result["inventory"], result["story_clip"], result["inputs"]
    reserve, dropped = result.get("reserve") or [], result.get("same_point_dropped") or []
    L = ["---", "type: derivatives-moments",
         "description: Ranked Short candidates, Story ideas and a reusable-asset inventory found by find-short-moments. A first-guess ranking; the agent's notes and Sid's picks decide.",
         "---", "", "# Moments", "",
         f"Source words: `{inp.get('words')}`. Graphics windows: `{inp.get('visuals') or 'none'}`. Retention: `{inp.get('retention') or 'not yet (re-rank after the 7-day check)'}`.", "",
         "## Ranked Short candidates", "",
         "| # | In-out | Length | Score | Lane | First 1.5 s | Hook line |", "|---|---|---|---|---|---|---|"]
    for c in ranked:
        L.append(f"| {c['rank']} | {mmss(c['start'])}-{mmss(c['end'])} | {c['duration']} s | {c['score']} | {c['lane'].split(' (')[0]} | {c.get('first_1_5s', 'unknown')} | {c['hook_line'][:90]} |")
    for c in ranked:
        L += _cand_lines(c)
    if reserve:
        L += ["", "## Reserve (refills the slate when dedup-points drops a same-point candidate)", "",
              "| # | Id | In-out | Score | Hook line |", "|---|---|---|---|---|"]
        L += [f"| {c['rank']} | `{c['id']}` | {mmss(c['start'])}-{mmss(c['end'])} | {c['score']} | {c['hook_line'][:90]} |" for c in reserve]
    if dropped:
        L += ["", "## Dropped as the same point", ""]
        L += [f"- `{c['id']}` {mmss(c['start'])}-{mmss(c['end'])} (score {c['score']}): same point as `{c['same_point_as']}`, \"{c.get('point', '')}\"" for c in dropped]
    L += ["", "## Story candidates (Instagram and Facebook Stories)", ""]
    if story:
        L.append(f"- Best clip of {STORY_MAX_S:.0f} s or less: {mmss(story['start'])}-{mmss(story['end'])}, \"{story['hook_line']}\"")
    else:
        L.append(f"- No standalone span of {STORY_MAX_S:.0f} s or less; trim the top candidate's opening sentence instead.")
    L.append("- Teaser frames: use the top quotable lines below, one idea per frame, plus a \"new video\" frame with the thumbnail.")
    L += ["", "## Quotable lines (cards, story frames, captions)", ""]
    L += [f"- {mmss(q['at'])} \"{q['line']}\" ({', '.join(q['signals'])})" for q in inv["quotable_lines"][:20]]
    L += ["", "## Stories told in the video", ""]
    L += [f"- {mmss(s['start'])}-{mmss(s['end'])}: \"{s['opening'][:100]}\"" for s in inv["stories"]] or ["- None detected."]
    L += ["", "## Graphics that can be reused (re-render in 9:16 from source)", "", "| Item | Kind | On screen |", "|---|---|---|"]
    L += [f"| {g['name']} | {g['kind']} | {mmss(g['start'])}-{mmss(g['end'])} |" for g in inv["graphics"]]
    L += [""] + (notes_tail.rstrip("\n").split("\n") if notes_tail else
                 [NOTES_HEAD, "", "_Write a short rationale per pick here, including where you disagree with the score. Sid picks._"]) + [""]
    path.write_text("\n".join(L), encoding="utf-8")


def run(args) -> dict:
    words = load_words(Path(args.words))
    visuals = load_visuals(Path(args.visuals) if args.visuals else None)
    aroll = load_aroll(Path(args.visuals) if args.visuals else None)
    chapters = load_chapters(Path(args.chapters) if args.chapters else None)
    curve = load_retention(Path(args.retention) if args.retention else None)
    duration = args.duration or (words[-1][1] if words else 0.0)
    words = [w for w in words if w[0] < duration]
    sents = sentences(words)
    stats: dict = {}
    cands = build_candidates(sents, visuals, curve, duration, chapters, words=words, aroll=aroll, stats=stats)
    chosen = pick(cands, args.top + RESERVE)
    for c in chosen:
        c["point"], c["same_point_as"] = "", None
    ranked, reserve = chosen[:args.top], chosen[args.top:]
    inv = inventory(sents, visuals, words, duration)
    story = story_clip(cands)
    result = {"schema_version": 2, "generator": "find-short-moments/find_moments.py", "weights": WEIGHTS,
              "rules": {"length_s": [MIN_S, MAX_S], "max_overlap": MAX_OVERLAP, "start_back_max_s": START_BACK_MAX_S,
                        "lead_s": LEAD_S, "tail_s": TAIL_S, "first_check_s": FIRST_S, **stats},
              "inputs": {"words": args.words, "visuals": args.visuals, "chapters": args.chapters, "retention": args.retention, "duration": duration},
              "ranked": ranked, "reserve": reserve, "same_point_dropped": [], "story_clip": story, "inventory": inv}
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "moments.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    write_md(out / "moments.md", result)
    return result


def _point_key(t: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", (t or "").lower().replace("’", "'")).split())


def dedup_points(out_dir: Path, labels_path: Path) -> dict:
    """Apply the agent's point labels to moments.json and drop lower-scored candidates that make the same point.

    labels: {"<id>": "one plain line"} or {"<id>": {"point": "...", "same_point_as": "<id>"}}. Two candidates make the
    same point when their lines match (case and punctuation ignored) or one names the other. A categorical call, not a
    score: OpenShorts found closed choices stable where continuous scores were not. Unlabelled candidates are kept.
    The slate is refilled from the reserve in score order; anything after the Agent notes heading in moments.md stays."""
    mpath = out_dir / "moments.json"
    res = json.loads(mpath.read_text(encoding="utf-8"))
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    n_slate = len(res["ranked"])
    pool = sorted(res["ranked"] + (res.get("reserve") or []), key=lambda c: -c["score"])
    ids = {c["id"] for c in pool}
    parent = {i: i for i in ids}

    def root(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    by_key: dict[str, str] = {}
    unknown = [k for k in labels if k not in ids]
    for c in pool:
        lab = labels.get(c["id"])
        if lab is None:
            continue
        point, same = (lab, None) if isinstance(lab, str) else (lab.get("point", ""), lab.get("same_point_as"))
        c["point"] = point
        key = _point_key(point)
        if key:
            if key in by_key:
                parent[root(c["id"])] = root(by_key[key])
            else:
                by_key[key] = c["id"]
        if same in ids:
            parent[root(c["id"])] = root(same)
    keeper: dict[str, str] = {}
    kept, dropped = [], list(res.get("same_point_dropped") or [])
    for c in pool:   # score order: the first of each group is its highest-scored candidate
        r = root(c["id"])
        if r in keeper:
            c["same_point_as"] = keeper[r]
            dropped.append(c)
        else:
            keeper[r] = c["id"]
            c["same_point_as"] = None
            kept.append(c)
    for n, c in enumerate(kept, 1):
        c["rank"] = n
    res["ranked"], res["reserve"], res["same_point_dropped"] = kept[:n_slate], kept[n_slate:], dropped
    res["dedup"] = {"labels": str(labels_path), "dropped": [c["id"] for c in dropped], "unknown_ids": unknown,
                    "unlabelled": [c["id"] for c in kept[:n_slate] if not c.get("point")]}
    mpath.write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    md = out_dir / "moments.md"
    tail = None
    if md.exists():
        text = md.read_text(encoding="utf-8")
        if NOTES_HEAD in text:
            tail = text[text.index(NOTES_HEAD):]
    write_md(md, res, tail)
    return res


def self_test() -> int:
    import tempfile
    lines = [
        ("Your AI agent is not learning anything about you.", 0.0),
        ("The model is frozen and shared by everyone.", 3.5),
        ("It was trained once, in a data center, months ago.", 7.0),
        ("What feels like memory is the app taking notes.", 11.0),
        ("Those notes go back in front of the model every time you send a message.", 14.5),
        ("That is the whole trick.", 19.5),
        ("So the next time it forgets, check whether the note was saved.", 23.0),
        ("This one is different because of the other thing.", 40.0),
        ("And that is why it matters.", 44.0),
    ]
    words = []
    for text, t0 in lines:
        toks = text.split()
        for k, tok in enumerate(toks):
            words.append({"start": t0 + 0.3 * k, "end": t0 + 0.3 * k + 0.25, "word": tok})
    with tempfile.TemporaryDirectory() as d:
        wp = Path(d) / "w.json"
        wp.write_text(json.dumps(words))
        vp = Path(d) / "v.json"
        vp.write_text(json.dumps([{"name": "page-a", "kind": "page", "start": 3.0, "end": 22.0}]))
        ns = argparse.Namespace(words=str(wp), visuals=str(vp), chapters=None, retention=None, duration=48.0, out_dir=d, top=5)
        res = run(ns)
        top = res["ranked"][0]
        assert top["start"] == 0.0, top
        assert top["hook_line"].startswith("Your AI agent"), top
        assert all(not c["hook_line"].startswith("This one") or c["score"] < top["score"] for c in res["ranked"])
        assert (Path(d) / "moments.md").read_text().count("## Ranked Short candidates") == 1
        assert any(q["line"].startswith("Your AI agent") for q in res["inventory"]["quotable_lines"])
    checks = self_test_clip_rules()
    print(json.dumps({"ok": True, "self_test": "passed", "clip_rules": checks}))
    return 0


def self_test_clip_rules() -> dict:
    """Synthetic SRT: overlap 0.25, an earlier-start variant for a back-reference opener, a trailing question dropped,
    handles that never reach a neighbouring word, the first-1.5 s flag, dedup-points, mid-thought openers, chapter-line
    ends and setup lines."""
    import tempfile
    lines = [
        (0.0, 3.0, "Most people think their AI model remembers them."),
        (3.4, 6.0, "The model itself never changes after training."),
        (6.3, 9.5, "It was trained once, months ago, in a data center."),
        (9.8, 12.5, "What feels like memory is the app writing notes."),
        (12.8, 16.5, "Those notes go back in front of the model with every message."),
        (16.8, 20.0, "That is why it can forget something you said yesterday."),
        (20.3, 22.0, "The note was never saved."),
        (22.3, 24.5, "Here is the part that surprised me."),
        (24.8, 29.5, "Two apps can share one model and remember completely different things about you."),
        (29.8, 33.0, "Your notes live in the app, not in the model."),
        (33.3, 36.0, "So what actually fixes a forgetful agent?"),
        (36.3, 39.5, "A notes file the agent reads before every task."),
        (39.8, 43.0, "You write it once and it travels with you."),
        (43.3, 45.0, "That is the whole trick."),
        (47.5, 51.0, "Next time it forgets, check whether the note was saved."),
    ]

    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"00:{ms // 60000:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    srt = "\n\n".join(f"{n}\n{ts(a)} --> {ts(b)}\n{text}" for n, (a, b, text) in enumerate(lines, 1)) + "\n"
    out = {}
    # 1. overlap: 10 s shared of a 40 s span is 25% and is skipped (the old 30% rule kept it); 8 s (20%) is kept.
    base = {"duration": 40.0, "hook_line": "", "parts": {"standalone": 1.0}}
    picked = pick([dict(base, id="A", start=0.0, end=40.0, score=0.9), dict(base, id="B", start=30.0, end=70.0, score=0.8),
                   dict(base, id="C", start=32.0, end=72.0, score=0.7)], 5)
    assert [c["id"] for c in picked] == ["A", "C"], picked
    out["overlap_0_25"] = "ok"
    with tempfile.TemporaryDirectory() as d:
        sp = Path(d) / "w.srt"
        sp.write_text(srt)
        vp = Path(d) / "v.json"
        vp.write_text(json.dumps([{"name": "a-roll", "kind": "a-roll", "start": 0.0, "end": 52.0},
                                  {"name": "page-two-apps", "kind": "page", "start": 24.6, "end": 30.0}]))
        words = load_words(sp)
        sents = sentences(words)
        stats: dict = {}
        cands = build_candidates(sents, load_visuals(vp), [], 52.0, [], words=words, aroll=load_aroll(vp), stats=stats)
        by_id = {c["id"]: c for c in cands}
        # 2. back-reference opener ("That is why", sentence 5) points at the span from sentence 3, same end.
        orig = by_id["s5-s11"]
        assert orig["better_start"] == "s3-s11", orig
        var = by_id["s3-s11"]
        assert var["variant_of"] == "s4-s11" and var["start_moved_s"] == 3.0, var   # nearest back-ref original wins
        assert by_id["s5-s13"]["better_start"] == "s3-s13" and by_id["s3-s13"]["end"] == by_id["s5-s13"]["end"]
        assert all(not c.get("better_start") for c in pick(cands, 20))
        out["earlier_start_variants"] = stats["earlier_start_variants"]
        # 3. no span ends on the question the next sentence answers; spans that end on the answer exist.
        assert not any(c["last_line"].startswith("So what actually fixes") for c in cands)
        assert any(c["last_line"].startswith("A notes file") for c in cands) and stats["dropped_trailing_question"] > 0
        out["dropped_trailing_question"] = stats["dropped_trailing_question"]
        # 4. handles stay inside the silence on each side; the long pause before the last line gives the full 0.35 s.
        for c in cands:
            i0 = next(k for k, w in enumerate(words) if abs(w[0] - c["first_word_start"]) < 1e-3)
            i1 = next(k for k, w in enumerate(words) if abs(w[1] - c["last_word_end"]) < 1e-3)
            assert i0 == 0 or c["cut_in"] >= words[i0 - 1][1] - 1e-6, c
            assert i1 + 1 == len(words) or c["cut_out"] <= words[i1 + 1][0] + 1e-6, c
            assert c["first_word_start"] - c["cut_in"] <= LEAD_S + 1e-6 and c["cut_out"] - c["last_word_end"] <= TAIL_S + 1e-6
        assert by_id["s3-s11"]["cut_in"] == 9.65 and by_id["s7-s13"]["cut_out"] == 45.45, (by_id["s3-s11"], by_id["s7-s13"])
        out["handles"] = "ok"
        # 5. first 1.5 s: page on screen = visible_event, camera A-roll = face, no plan = unknown.
        assert by_id["s8-s13"]["first_1_5s"] == "visible_event" and by_id["s3-s11"]["first_1_5s"] == "face"
        bare = build_candidates(sents, [], [], 52.0, [], words=words)
        assert {c["first_1_5s"] for c in bare} == {"unknown"}
        out["first_1_5s"] = "ok"
        # 6. dedup-points: same line = same point; the lower score drops, ranks renumber, notes survive.
        sp2 = Path(d) / "w2.srt"   # the same talk said twice: two spans that make one point
        sp2.write_text("\n\n".join(f"{n}\n{ts(a + off)} --> {ts(b + off)}\n{text}" for n, (a, b, text, off) in
                                   enumerate([(*x, 0.0) for x in lines] + [(*x, 55.0) for x in lines], 1)) + "\n")
        ns = argparse.Namespace(words=str(sp2), visuals=None, chapters=None, retention=None, duration=107.0, out_dir=d, top=2)
        res = run(ns)
        pool = res["ranked"] + res["reserve"]
        assert len(pool) >= 2 and all(c["point"] == "" for c in pool)
        hi, lo = pool[0], pool[1]
        md = Path(d) / "moments.md"
        md.write_text(md.read_text().replace("_Write a short rationale", "KEEP THIS NOTE. _Write a short rationale"))
        lp = Path(d) / "points.json"
        lp.write_text(json.dumps({hi["id"]: "Memory is notes the app keeps, not the model.",
                                  lo["id"]: "memory is notes the app keeps not the model"}))
        res2 = dedup_points(Path(d), lp)
        assert [c["id"] for c in res2["same_point_dropped"]] == [lo["id"]] and res2["same_point_dropped"][0]["same_point_as"] == hi["id"]
        assert res2["ranked"][0]["id"] == hi["id"] and [c["rank"] for c in res2["ranked"]] == list(range(1, len(res2["ranked"]) + 1))
        assert "KEEP THIS NOTE" in md.read_text() and "Dropped as the same point" in md.read_text()
        out["dedup_points"] = "ok"
        # 7. mid-thought openers ("And...", "First, ...") get the variant that starts where the idea begins; the same
        # word after a pause or at a chapter opens a new beat. "Next time" is not a list step.
        sp3 = Path(d) / "w3.srt"
        sp3.write_text("\n\n".join(f"{n}\n{ts(a)} --> {ts(b)}\n{text}" for n, (a, b, text) in enumerate([
            (0.0, 4.0, "Before your messages get there, the app fills the bottle in order."),
            (4.2, 6.0, "First, its own instructions."),
            (6.2, 10.0, "And you can go and read those instructions right now."),
            (10.2, 16.0, "They are public, and they get sent with every message you send."),
            (16.2, 22.0, "Then come your own notes, your files and the chat itself."),
            (22.2, 27.0, "That is everything the model sees."),
            (29.0, 33.0, "So why did it forget?"),
            (33.2, 40.0, "Because the note was never written down anywhere."),
            (40.2, 50.0, "The app only keeps what it decided to save.")], 1)) + "\n")
        words3 = load_words(sp3)
        sents3 = sentences(words3)
        assert [mid_thought(sents3, k, []) for k in range(len(sents3))] == [None, "first", "and", None, None, None, None, "because", None]
        assert mid_thought(sents3, 7, [(33.2, "Why it forgot")]) is None and LIST_STEP.match("Next time it forgets") is None
        stats3: dict = {}
        by3 = {c["id"]: c for c in build_candidates(sents3, [], [], 50.0, [], words=words3, stats=stats3)}
        assert by3["s2-s5"]["better_start"] == "s0-s5" and by3["s1-s5"]["better_start"] == "s0-s5", by3["s2-s5"]
        assert by3["s0-s5"]["variant_of"] == "s1-s5" and "mid-thought" in by3["s2-s5"]["why"]["standalone"]
        assert not by3["s6-s8"].get("better_start") and stats3["mid_thought_openers"] > 0
        assert by3["s6-s8"]["parts"]["standalone"] == 1.0 and by3["s2-s5"]["parts"]["standalone"] == 0.75   # new beat vs mid-thought
        out["mid_thought_openers"] = stats3["mid_thought_openers"]
        # 8. a span never ends on a chapter's first line; that line starts the next idea.
        st4: dict = {}
        with_ch = {c["id"] for c in build_candidates(sents3, [], [], 50.0, [(16.2, "Your own notes")], words=words3, stats=st4)}
        assert "s0-s4" in by3 and "s0-s4" not in with_ch and "s4-s8" in with_ch and st4["dropped_chapter_opener_end"] > 0
        out["dropped_chapter_opener_end"] = st4["dropped_chapter_opener_end"]
        # 9. setup lines: a tail promise, a short "Here's why." or a colon, with speech right after; a complete
        # "Here's how I like..." line, a setup with a long pause after it, and the last line are not setups.
        seq = [(0.0, 3.0, "Go and look right now, and I can show you."), (3.2, 5.0, "These are the instructions."),
               (5.2, 6.0, "Here’s why."), (6.2, 8.0, "The note was never saved."),
               (8.2, 10.0, "Here's how I like to edit my videos."), (10.2, 11.0, "Three things matter:"),
               (11.2, 12.0, "Speed."), (12.2, 13.0, "Watch this."), (16.0, 17.0, "And I can show you.")]
        ss = [{"start": a, "end": b, "text": t} for a, b, t in seq]
        assert [setup_line(ss, k) for k in range(len(ss))] == [True, False, True, False, False, True, False, False, False]
        out["setup_lines"] = "ok"
    return out


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "dedup-points":
        q = argparse.ArgumentParser(prog="find_moments.py dedup-points",
                                    description="Apply the agent's point labels and drop same-point candidates.")
        q.add_argument("--out-dir", required=True, help="folder holding moments.json and moments.md")
        q.add_argument("--labels", required=True, help='JSON: {"<id>": "one plain line"} or {"<id>": {"point", "same_point_as"}}')
        qa = q.parse_args(sys.argv[2:])
        res = dedup_points(Path(qa.out_dir), Path(qa.labels))
        print(json.dumps({"ok": True, "ranked": len(res["ranked"]), "dropped": res["dedup"]["dropped"],
                          "unlabelled": res["dedup"]["unlabelled"], "unknown_ids": res["dedup"]["unknown_ids"]}))
        return 0
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--words")
    p.add_argument("--visuals")
    p.add_argument("--chapters")
    p.add_argument("--retention")
    p.add_argument("--duration", type=float)
    p.add_argument("--out-dir")
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        return self_test()
    if not (a.words and a.out_dir):
        p.error("--words and --out-dir are required")
    res = run(a)
    print(json.dumps({"ok": True, "ranked": len(res["ranked"]), "out": a.out_dir}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
