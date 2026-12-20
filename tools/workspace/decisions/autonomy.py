#!/usr/bin/env python3
"""Autonomy per decision type (#48): ask, report or log.

    python3 -m tools.workspace.decisions.autonomy levels [--json]
    python3 -m tools.workspace.decisions.autonomy should-ask <type> <decision-id>     # exit 0 = ask Sid, 3 = go on
    python3 -m tools.workspace.decisions.autonomy set <type> <ask|report|log> --sid-said "<his words>"
    python3 -m tools.workspace.decisions.autonomy proposals [--json]                  # promotions a streak earned

- ask: the agent asks Sid. report: the agent decides and the decision shows on the 09:00 decided-for-you card with an
  undo. log: the agent decides and it is only logged (it still shows in the Agent tab).
- Every type starts at ask until Sid confirms the starting levels (the proposal is on ticket #48).
- Hard rules: publishing, new spend, locked scripts, likeness, deleting media and scope are always asked, whatever
  the file says; `set` refuses them.
- A promotion needs Sid's own words (`--sid-said`); the proposals list only suggests one after a streak of
  PROMOTE_STREAK approvals of that type in a row that were his (not relayed), not fatigue-suspect, and with no
  decline, pick of another option, correction or undo in between.
- His first override of a promoted type (a decline, another pick, a correction or an undo) demotes it to ask.
- Drift check: once a type is promoted, 1 in DRIFT_EVERY of its decisions is still asked, picked by the decision id's
  hash so the same decision always gets the same answer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from tools.shared.workspace_layout import resolve_layout

ROOT = Path(__file__).resolve().parents[3]


def _default_levels_file() -> Path:
    return resolve_layout().releases_path.parent / "agent/autonomy.json"


def __getattr__(name: str):
    if name == "LEVELS_FILE":
        return _default_levels_file()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def levels_file() -> Path:
    """AUTONOMY_FILE overrides the tracked file (tests, a dry run)."""
    import os
    override = globals().get("LEVELS_FILE")
    if override is not None:
        return Path(override)
    return Path(os.environ["AUTONOMY_FILE"]) if os.environ.get("AUTONOMY_FILE") else _default_levels_file()
LEVELS = ("ask", "report", "log")
PROMOTE_STREAK = 10
DRIFT_EVERY = 5

# (type, hard rule, pattern). Order matters: the hard rules are tried first, so an ask that names a cost is "spend"
# even when it is also a visual plan.
TYPES: list[tuple[str, bool, str, str]] = [
    ("publish", True, r"\b(publish|post(ing|ed|s)?\b(?! copy)|schedul|send it|upload|go live|trial reel|share to followers)",
     "Publishing, posting or scheduling anything"),
    ("spend", True, r"(\$\s?\d|\bbudget\b|\bcredits?\b|\bcost\b|\bpaid\b|\bbilled\b|\bspend\b|\bgenerat\w* (an? )?"
     r"(image|video|music|clip)|\bheygen\b|\belevenlabs\b|\bnarration run\b|\btwin (clip|render)|\bvoice clone\b|\d[\d,]* chars\b)",
     "New spend: paid generation, renders, provider credits"),
    ("locked_script", True, r"\b(lock(ed)?\b|re-?lock|reopen|script wording|change (the|a) line|rewrite)",
     "Locking a script or changing a locked script's wording"),
    ("likeness", True, r"\b(likeness|photo of (you|sid)|your face|headshot|ledger \"?yes)", "Images of Sid shown as usable"),
    ("delete_media", True, r"\b(delete|remove|overwrite|wipe|discard)\b.*\b(footage|media|photos?|videos?|clips?|audio|renders?|assets|"
     r"files?|recording)", "Deleting or overwriting media"),
    ("scope", True, r"\b(scope|restructure|reorder|series order|new (project|series|video)|start a project|"
     r"split (it|the series)|merge (the )?(parts|videos)|which (topic|video) (next|to make))",
     "Scope: new projects, series structure, what gets made"),
    ("hook_pick", False, r"\bhooks?\b", "Picking a hook"),
    ("title_pick", False, r"\btitles?\b", "Picking a title"),
    ("cover_pick", False, r"\b(cover|thumbnail)s?\b", "Picking a cover or thumbnail"),
    ("narration_take", False, r"\b(narration|take|read|voice|re-?read|pace|cadence)\b", "Which narration take or read"),
    ("music_pick", False, r"\b(music|song|track|bed|sfx|sound)\b", "Music and sound picks"),
    ("visual_plan", False, r"\b(visual plan|storyboard|look [a-f]\b|styleframe|graphics?|shot plan|layout|beat)",
     "Visual plan, graphics and layouts"),
    ("cut_review", False, r"\b(rough cut|cut|edit|re-?render|version|v\d\d)\b", "Cut review and re-renders"),
    ("post_copy", False, r"\b(caption|description|post copy|thread|linkedin|x post|tweet|carousel)\b",
     "Post copy and captions (drafts; posting stays a hard rule)"),
    ("research_angle", False, r"\b(angle|research|sources?|claim|evidence)\b", "Research and angle choices"),
    ("git", False, r"\b(commit|merge|push|branch|pull request|\bpr\b)", "Commits, merges and pushes"),
    ("tooling", False, r"\b(skill|hook|check|tool|script\.py|routine|install|config|setting)", "The agent's own tooling"),
    ("other", False, r".", "Anything else"),
]
HARD = {t for t, hard, _, _ in TYPES if hard}
_COMPILED = [(t, re.compile(p, re.I)) for t, _, p, _ in TYPES]


def classify_type(text: str) -> str:
    for t, pat in _COMPILED:
        if pat.search(text or ""):
            return t
    return "other"


def default_levels() -> dict:
    return {"schema": 1, "confirmed_by_sid": None,
            "note": "Every type starts at ask until Sid confirms the starting levels (proposal on ticket #48).",
            "types": {t: {"level": "ask", "hard": hard, "what": what, "history": []} for t, hard, _, what in TYPES}}


def load(path: Path | None = None) -> dict:
    path = path or levels_file()
    data = default_levels()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return data
    for t, row in (saved.get("types") or {}).items():
        if t in data["types"] and isinstance(row, dict):
            data["types"][t].update({k: row[k] for k in ("level", "history") if k in row})
    data["confirmed_by_sid"] = saved.get("confirmed_by_sid")
    for t in HARD:   # the hard rules win over anything written in the file
        data["types"][t]["level"] = "ask"
    return data


def save(data: dict, path: Path | None = None) -> None:
    path = path or levels_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def level(t: str, data: dict | None = None) -> str:
    data = data or load()
    if t in HARD:
        return "ask"
    return data["types"].get(t, {}).get("level", "ask")


def drift_sample(decision_id: str) -> bool:
    return int(hashlib.sha1(decision_id.encode()).hexdigest(), 16) % DRIFT_EVERY == 0


def should_ask(t: str, decision_id: str, data: dict | None = None) -> tuple[bool, str]:
    lv = level(t, data)
    if t in HARD:
        return True, f"{t} is a hard rule: always asked"
    if lv == "ask":
        return True, f"{t} is at ask"
    if drift_sample(decision_id):
        return True, f"drift check: 1 in {DRIFT_EVERY} {t} decisions is still asked"
    return False, f"{t} is at {lv}"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def set_level(t: str, new: str, sid_said: str, data: dict | None = None, path: Path | None = None) -> dict:
    if t not in {x for x, *_ in TYPES}:
        raise ValueError(f"unknown decision type {t}")
    if new not in LEVELS:
        raise ValueError(f"level must be one of {', '.join(LEVELS)}")
    if t in HARD and new != "ask":
        raise ValueError(f"{t} is a hard rule and is always asked")
    if new != "ask" and not (sid_said or "").strip():
        raise ValueError("a promotion needs Sid's own words (--sid-said)")
    data = data or load(path)
    row = data["types"][t]
    row["history"].append({"at": _now(), "from": row["level"], "to": new, "why": "sid", "sid_said": sid_said})
    row["level"] = new
    save(data, path)
    return row


def demote(t: str, why: str, words: str = "", data: dict | None = None, path: Path | None = None) -> bool:
    """Sid's first override of a promoted type puts it back to ask. Returns True when it changed."""
    data = data or load(path)
    row = data["types"].get(t)
    if not row or row["level"] == "ask":
        return False
    row["history"].append({"at": _now(), "from": row["level"], "to": "ask", "why": why, "sid_said": words[:300]})
    row["level"] = "ask"
    save(data, path)
    return True


def streaks(entries: list[dict]) -> dict:
    """Per type: the current run of earning approvals, and what broke the last one."""
    out: dict[str, dict] = {}
    for e in sorted(entries, key=lambda e: e.get("at", "")):
        t = e.get("decision_type")
        if not t or not e.get("counts_as_sid"):
            continue
        s = out.setdefault(t, {"streak": 0, "approvals": 0, "fatigue_excluded": 0, "broken_by": None})
        if e["kind"] == "answer":
            if e.get("verdict") == "skipped":
                continue                         # he answered with a message instead: neither earns nor breaks
            if e.get("approval") and not e.get("correction"):
                if e.get("fatigue_suspect"):
                    s["fatigue_excluded"] += 1   # neither earns nor breaks
                    continue
                s["streak"] += 1
                s["approvals"] += 1
            else:
                s["streak"], s["broken_by"] = 0, {"at": e["at"], "words": e.get("words", "")[:120]}
        elif e["kind"] in ("correction", "undo"):
            s["streak"], s["broken_by"] = 0, {"at": e["at"], "words": e.get("words", "")[:120]}
    return out


def proposals(entries: list[dict], data: dict | None = None) -> list[dict]:
    data = data or load()
    out = []
    for t, s in streaks(entries).items():
        if t in HARD or t == "other" or level(t, data) != "ask" or s["streak"] < PROMOTE_STREAK:
            continue
        out.append({"type": t, "to": "report", "streak": s["streak"], "fatigue_excluded": s["fatigue_excluded"],
                    "how": f"python3 -m tools.workspace.decisions.autonomy set {t} report --sid-said \"<his words>\""})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("levels")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("should-ask")
    s.add_argument("type")
    s.add_argument("decision_id")
    s = sub.add_parser("set")
    s.add_argument("type")
    s.add_argument("level", choices=LEVELS)
    s.add_argument("--sid-said", default="")
    s = sub.add_parser("proposals")
    s.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    data = load(a.file)
    if a.cmd == "levels":
        if a.json:
            print(json.dumps(data, indent=1))
        else:
            print(f"confirmed by Sid: {data['confirmed_by_sid'] or 'not yet'}")
            for t, row in data["types"].items():
                print(f"{t:15} {row['level']:7} {'hard rule' if row['hard'] else '':9} {row['what']}")
        return 0
    if a.cmd == "should-ask":
        ask, why = should_ask(a.type, a.decision_id, data)
        print(("ASK: " if ask else "GO ON: ") + why)
        return 0 if ask else 3
    if a.cmd == "set":
        try:
            row = set_level(a.type, a.level, a.sid_said, data, a.file)
        except ValueError as exc:
            print(f"REFUSED: {exc}")
            return 2
        print(f"{a.type} -> {row['level']}")
        return 0
    from tools.workspace.decisions.log import read_entries
    props = proposals(read_entries(), data)
    print(json.dumps(props, indent=1) if a.json else "\n".join(f"{p['type']}: {p['streak']} approvals in a row -> "
                                                             f"propose {p['to']}" for p in props) or "none")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    sys.exit(main())
