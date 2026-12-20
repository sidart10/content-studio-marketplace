"""Pure-stdlib notes ledger core for cut review surfaces (`cut_player`, `beat_review`, `beat_review_data`).

Stores per-project cut review notes and registered versions in `<project>/edit/notes-ledger.json`.
Zero third-party dependencies (stdlib only; no numpy or private editing packages).
"""
from __future__ import annotations

import json
import re
from pathlib import Path


def ledger_path(project: str | Path) -> Path:
    return Path(project) / "edit" / "notes-ledger.json"


def load(project: str | Path) -> dict:
    p = ledger_path(project)
    if not p.exists():
        return {"versions": {}, "watches": [], "notes": []}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def save(project: str | Path, d: dict) -> None:
    p = ledger_path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


def secs(at: str) -> float:
    parts = [float(x) for x in at.split(":")]
    return parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0]


def fmt(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def tl_segments(plan: dict) -> list[dict]:
    """Segments with timeline start/end, using per-segment frame rounding.
    The timeline rate is plan['fps'] when given, else 29.97."""
    t, out, fps = 0.0, [], float(plan.get("fps", 29.97))
    for s in plan["segments"]:
        d = round((s["source_out_s"] - s["source_in_s"]) * fps) / fps
        out.append(dict(id=s["segment_id"], source=s["source_id"], a=s["source_in_s"], b=s["source_in_s"] + d, t0=t, t1=t + d))
        t += d
    return out


def segments(plan_path: str | Path) -> list[dict]:
    with open(plan_path, encoding="utf-8") as fh:
        return tl_segments(json.load(fh))


def to_source(t: float, segs: list[dict]):
    s = next((s for s in segs if s["t0"] <= t < s["t1"]), None)
    return (s["source"], s["a"] + (t - s["t0"])) if s else None


def from_source(src, segs: list[dict]):
    if not src:
        return None
    source_id, st = src
    s = next((s for s in segs if s["source"] == source_id and s["a"] - 1e-6 <= st < s["b"]), None)
    if s:
        return s["t0"] + st - s["a"], False
    # cut out: report the nearest kept moment of the same source (the join that replaced it)
    near = [s for s in segs if s["source"] == source_id]
    if not near:
        return None
    s = min(near, key=lambda s: min(abs(s["a"] - st), abs(s["b"] - st)))
    return (s["t0"] if abs(s["a"] - st) < abs(s["b"] - st) else s["t1"]), True


def note_text(n: dict) -> str:
    """Read a note's text from either creator_said or legacy sid_said."""
    if n.get("creator_said") is not None:
        return str(n["creator_said"])
    return str(n.get("sid_said") or "")


def add_note(
    d: dict,
    v: str,
    at: str,
    said: str,
    kind: str = "speech",
    to: str | None = None,
    gone=None,
    present=None,
    max_pause=None,
    via: str | None = None,
    beat: str | None = None,
    cue: str | None = None,
) -> dict:
    """Append a review note; `to` makes it a range note (t..t_end). Used by the CLI, cut_player.py and
    beat_review.py. `beat` (a Short's scene id) and `cue` (a sound cue, 'sound@time') anchor what the note is on."""
    if v not in d["versions"]:
        raise SystemExit(f"register {v} first: notes_ledger.py PROJECT version {v} --plan ... --dialogue ...")
    nid = f"N{len(d['notes']) + 1:03d}"
    n = dict(
        id=nid,
        version=v,
        at=fmt(secs(at)),
        t=secs(at),
        kind=kind,
        creator_said=said,
        sid_said=said,
        gone=gone or [],
        present=present or [],
        max_pause=max_pause,
        status="open",
        history=[],
    )
    if to:
        if secs(to) <= secs(at):
            raise SystemExit("--to must be after --at")
        n.update(at_end=fmt(secs(to)), t_end=secs(to))
    if via:
        n["via"] = via
    if beat:
        n["beat"] = beat
    if cue:
        n["cue"] = cue
    d["notes"].append(n)
    return n


def open_notes(d: dict, version: str, same_version: bool = False) -> list[dict]:
    """Notes from versions before `version` that are not proved fixed (or deliberately kept) by `version`.
    same_version=True also counts open notes given on `version` itself."""
    order = lambda v: [int(x) if x.isdigit() else x for x in re.findall(r"\d+|[a-z]+", v.lower())]  # noqa: E731

    def counts(n: dict) -> bool:
        o, want = order(n["version"]), order(version)
        return o < want or (same_version and o == want)

    return [n for n in d["notes"] if counts(n) and n["status"] not in ("verified", "wontfix")]


def has_watch(project: str | Path, kind: str) -> dict | None:
    d = load(project)
    return next((w for w in reversed(d["watches"]) if w["kind"] == kind), None)
