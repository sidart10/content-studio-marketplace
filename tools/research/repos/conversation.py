"""Sort what people say about a repo: people who used it, launch-day promo waves, recaps and discussion.

A promo wave is three or more accounts posting near-identical copy within a few days, none of them reporting use.
Lesson from the first three repos (series hub, 2026-11-23): these are common at launch and must not be read as
reactions. A post that reports use stays "used_it" even if its wording matches a wave.
"""
from __future__ import annotations

import re
from datetime import datetime

USED = re.compile(
    r"\b(i|we)(?:'ve| have| just)? (?:tried|tested|installed|ran|run|used|use|am using|been using|set (?:it )?up|"
    r"switched|replaced|built|benchmarked)\b|"
    r"\b(works (?:great|well|fine|for me)|doesn'?t work|didn'?t work|not working|stopped working|"
    r"crash(?:es|ed)?|(?:got|get|getting|throws?) (?:an? |this )?error|traceback|segfault|hangs?|freez(?:es|ing)|on my (?:m\d|mac|machine|laptop|pc)|"
    r"took (?:about |around )?\d+ ?(?:s|sec|seconds|min|minutes)|in my (?:testing|experience))\b", re.I)
HYPE = re.compile(
    r"(🤯|🔥|🚀|game ?changer|just killed|this is insane|insane|you need this|must[- ]have|100% free|"
    r"completely free|goodbye|rip |bookmark this|everyone is sleeping on|blowing up|went viral)", re.I)
URL = re.compile(r"https?://\S+")
HANDLE = re.compile(r"[@#]\w+")
WORD = re.compile(r"[a-z0-9]+")
WAVE_SIMILARITY = 0.5
WAVE_MIN_AUTHORS = 3
WAVE_SPAN_DAYS = 4


def tokens(text: str) -> list[str]:
    return WORD.findall(HANDLE.sub(" ", URL.sub(" ", text.lower())))


def shingles(text: str, n: int = 3) -> set[tuple]:
    words = tokens(text)
    if len(words) < n:
        return {tuple(words)} if words else set()
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def similarity(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _when(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def find_waves(items: list[dict]) -> list[list[int]]:
    """Clusters (indexes into items) of near-identical posts by different authors."""
    marks = [shingles(i.get("text", "")) for i in items]
    parent = list(range(len(items)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        if len(marks[i]) < 4:
            continue
        for j in range(i + 1, len(items)):
            if items[i].get("author") == items[j].get("author") or len(marks[j]) < 4:
                continue
            if similarity(marks[i], marks[j]) >= WAVE_SIMILARITY:
                parent[root(j)] = root(i)
    groups: dict[int, list[int]] = {}
    for i in range(len(items)):
        groups.setdefault(root(i), []).append(i)
    waves = []
    for members in groups.values():
        authors = {items[i].get("author") for i in members}
        if len(authors) < WAVE_MIN_AUTHORS:
            continue
        times = sorted(t for t in (_when(items[i].get("created", "")) for i in members) if t)
        if times and (times[-1] - times[0]).days > WAVE_SPAN_DAYS:
            continue
        waves.append(sorted(members))
    return waves


def is_recap(text: str, description: str) -> bool:
    """Restates the repo's own pitch, with hype or no first-hand detail."""
    if not description:
        return False
    return similarity(shingles(text, 2), shingles(description, 2)) >= 0.3


def classify(items: list[dict], description: str = "") -> dict:
    """Label every non-issue item and summarise waves. Issues are reports from people who ran it (or tried to)."""
    social = [i for i in items if i.get("source") != "github_issues"]
    waves = find_waves(social)
    in_wave = {idx: n for n, members in enumerate(waves) for idx in members}
    for idx, item in enumerate(social):
        text = item.get("text", "")
        used = bool(USED.search(text))
        item["hype"] = bool(HYPE.search(text))
        if item.get("maintainer"):
            item["label"] = "maintainer"
        elif used:
            item["label"] = "used_it"
        elif idx in in_wave:
            item["label"] = "promo_wave"
        elif item["hype"] or is_recap(text, description):
            item["label"] = "recap"
        else:
            item["label"] = "discussion"
        if idx in in_wave:
            item["wave"] = in_wave[idx]
    for item in items:
        if item.get("source") == "github_issues":
            item["label"] = "maintainer" if item.get("maintainer") else "used_it"
    wave_rows = []
    for n, members in enumerate(waves):
        rows = [social[i] for i in members]
        times = sorted(t for t in (_when(r.get("created", "")) for r in rows) if t)
        wave_rows.append({
            "wave": n, "posts": len(rows), "authors": len({r.get("author") for r in rows}),
            "sources": sorted({r.get("source") for r in rows}),
            "from": times[0].date().isoformat() if times else "", "to": times[-1].date().isoformat() if times else "",
            "reporting_use": sum(1 for r in rows if r.get("label") == "used_it"),
            "sample": rows[0].get("text", "")[:240], "urls": [r.get("url") for r in rows][:10],
        })
    counts: dict[str, int] = {}
    for item in items:
        counts[item.get("label", "discussion")] = counts.get(item.get("label", "discussion"), 0) + 1
    return {"waves": wave_rows, "counts": counts}
