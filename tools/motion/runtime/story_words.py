"""Word cues for an Archive Story scenes spec, found by phrase instead of hand-counted indices.

A make_scenes.py writes every cue as "w:N" (word N of the narration's timeline-aligned.json) and every line as
w: [a, b]. Counting those by hand across 300+ words is where specs go wrong, so this finds them from the words
themselves, in order:

    from tools.motion.runtime.story_words import Words
    W = Words("assets/audio/part-1/master/timeline-aligned.json")
    a, b = W.span("He had two.")        # (12, 15), and the cursor moves past it
    W.at("two")                         # "w:14": the next "two" at or after the last span's start
    W.lines(a, b, chars=26)             # [(a, m), (m, b)]: greedy word wrap for bar lines

Matching ignores case and punctuation. First used on VID-2026-10-elon-2008-near-death (2026-10-22).
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import json
import re
from pathlib import Path


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9%$.]", "", s.lower()).strip(".")


class Words:
    def __init__(self, path: str | Path):
        data = json.loads(Path(path).read_text())
        self.words = [w["w"] for w in data["words"]]
        self.times = [(w["start"], w["end"]) for w in data["words"]]
        self.keys = [_norm(w) for w in self.words]
        self.cursor = 0
        self.last = 0

    def find(self, phrase: str, start: int | None = None) -> tuple[int, int]:
        toks = [_norm(t) for t in phrase.split() if _norm(t)]
        i0 = self.cursor if start is None else start
        for i in range(i0, len(self.keys) - len(toks) + 1):
            if self.keys[i:i + len(toks)] == toks:
                return i, i + len(toks)
        raise KeyError(f"phrase not found from word {i0}: {phrase!r}")

    def span(self, phrase: str) -> tuple[int, int]:
        """The next occurrence of phrase at or after the cursor; moves the cursor to its end."""
        a, b = self.find(phrase)
        self.last, self.cursor = a, b
        return a, b

    def at(self, phrase: str, start: int | None = None) -> str:
        """'w:N' for the first word of phrase, searching from the last span's start (or start)."""
        return f"w:{self.find(phrase, self.last if start is None else start)[0]}"

    def idx(self, phrase: str, start: int | None = None) -> int:
        return self.find(phrase, self.last if start is None else start)[0]

    def text(self, a: int, b: int) -> str:
        return " ".join(self.words[a:b])

    def lines(self, a: int, b: int, chars: int = 26) -> list[tuple[int, int]]:
        """Greedy wrap of words a..b-1 into runs of at most `chars` characters (a single long word stays alone)."""
        out, s, n = [], a, 0
        for i in range(a, b):
            add = len(self.words[i]) + (1 if i > s else 0)
            if i > s and n + add > chars:
                out.append((s, i))
                s, n = i, len(self.words[i])
            else:
                n += add
        out.append((s, b))
        return out
