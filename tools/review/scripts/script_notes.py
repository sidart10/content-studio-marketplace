#!/usr/bin/env python3
"""Script notes: every review comment left on a script, carried to a closed state with evidence.

    script_notes.py PROJECT add --beat B2 --quote "Longer ones" --said "creator's exact words" [--kind wording] [--thread ID]
    script_notes.py PROJECT propose N001 --before "..." --after "..."     proposed edit in the thread
    script_notes.py PROJECT accept N001 --said "creator's exact words"    explicit approval (never recorded automatically)
    script_notes.py PROJECT decline N001 --said "creator's exact words"
    script_notes.py PROJECT answer N001 --text "..."                      a question answered in its thread
    script_notes.py PROJECT done N001 --sha NEW_SCRIPT_SHA256 [--how "..."]
    script_notes.py PROJECT status [--open]                               exit 1 when a note is still open

The ledger lives at <project>/reviews/script-notes.json.
A note is `done` only with the script's new SHA-256 from `script_doc.py apply` (or `answered` for a question).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.shared.hashing import sha256_file  # noqa: E402
from tools.shared.io import atomic_write_json, now_local_seconds  # noqa: E402

from tools.review import review_server  # noqa: E402
from tools.review.scripts.script_doc import script_path  # noqa: E402

KINDS = ["wording", "cut", "add", "fact", "question", "other"]
OPEN = ("open", "proposed", "accepted")


def note_text(n: dict) -> str:
    """Read a note's text from either creator_said or legacy sid_said."""
    if n.get("creator_said") is not None:
        return str(n["creator_said"])
    return str(n.get("sid_said") or "")


def ledger_path(project: str) -> Path:
    return Path(project) / "reviews" / "script-notes.json"


def load(project: str) -> dict:
    p = ledger_path(project)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"schema_version": 1, "surface": "script", "notes": []}


def find(d: dict, nid: str) -> dict:
    n = next((n for n in d["notes"] if n["id"] == nid), None)
    if n is None:
        raise SystemExit(f"no note {nid}")
    return n


def event(n: dict, name: str, by: str, **kw) -> None:
    n["history"].append(dict(at=now_local_seconds(), event=name, by=by, **kw))


def add_note(d: dict, project: str, beat: str, quote: str, said: str, kind: str = "wording", thread: str | None = None,
             via: str | None = None) -> dict:
    """Append a script review note. Used by the CLI and by script_review.py (the review page)."""
    if kind not in KINDS:
        raise SystemExit(f"kind must be one of {', '.join(KINDS)}")
    script = script_path(project)
    nid = f"N{len(d['notes']) + 1:03d}"
    n = dict(id=nid, surface="script", anchor=dict(beat=beat, quote=quote or "", script_sha256=sha256_file(script) if script.is_file() else None),
             creator_said=said, sid_said=said, kind=kind, status="open", thread=thread, history=[])
    if via:
        n["via"] = via
    event(n, "added", review_server.creator_actor(Path(project)))
    d["notes"].append(n)
    return n


def cmd_add(a, d):
    n = add_note(d, a.project, a.beat, a.quote, a.said, a.kind, a.thread)
    print(f"{n['id']} added on {a.beat}")


def cmd_propose(a, d):
    n = find(d, a.id)
    n["status"] = "proposed"; event(n, "proposed", "agent", before=a.before, after=a.after)
    print(f"{a.id} proposed")


def cmd_accept(a, d):
    n = find(d, a.id)
    proj = Path(a.project) if getattr(a, "project", None) else None
    actor = review_server.creator_actor(proj)
    n["status"] = "accepted"; event(n, "accepted", actor, creator_said=a.said, sid_said=a.said)
    print(f"{a.id} accepted")


def cmd_decline(a, d):
    n = find(d, a.id)
    proj = Path(a.project) if getattr(a, "project", None) else None
    actor = review_server.creator_actor(proj)
    n["status"] = "declined"; event(n, "declined", actor, creator_said=a.said, sid_said=a.said)
    print(f"{a.id} declined")


def cmd_answer(a, d):
    n = find(d, a.id)
    n["status"] = "answered"; event(n, "answered", "agent", text=a.text)
    print(f"{a.id} answered")


def cmd_done(a, d):
    n = find(d, a.id)
    if n["status"] != "accepted":
        raise SystemExit(f"{a.id} is {n['status']}; only an accepted note can be marked done")
    script = script_path(a.project)
    if sha256_file(script) != a.sha:
        raise SystemExit(f"--sha does not match {script.name} now; pass the new_sha256 that script_doc.py apply printed")
    n["status"] = "done"; event(n, "done", "agent", script_sha256=a.sha, how=a.how or "")
    print(f"{a.id} done")


def cmd_status(a, d):
    rows = [n for n in d["notes"] if not a.open or n["status"] in OPEN]
    for n in rows:
        print(f"{n['id']} {n['anchor']['beat']:<6} {n['status']:<9} {n['kind']:<8} {note_text(n)[:70]}")
    still = [n for n in d["notes"] if n["status"] in OPEN]
    print(f"{len(still)} open note(s)")
    if still:
        sys.exit(1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add"); p.add_argument("--beat", required=True); p.add_argument("--quote"); p.add_argument("--said", required=True)
    p.add_argument("--kind", default="wording", choices=KINDS); p.add_argument("--thread")
    p = sub.add_parser("propose"); p.add_argument("id"); p.add_argument("--before", required=True); p.add_argument("--after", required=True)
    for name in ("accept", "decline"):
        p = sub.add_parser(name); p.add_argument("id"); p.add_argument("--said", required=True)
    p = sub.add_parser("answer"); p.add_argument("id"); p.add_argument("--text", required=True)
    p = sub.add_parser("done"); p.add_argument("id"); p.add_argument("--sha", required=True); p.add_argument("--how")
    p = sub.add_parser("status"); p.add_argument("--open", action="store_true")
    a = ap.parse_args()
    d = load(a.project)
    dict(add=cmd_add, propose=cmd_propose, accept=cmd_accept, decline=cmd_decline, answer=cmd_answer, done=cmd_done, status=cmd_status)[a.cmd](a, d)
    if a.cmd != "status":
        atomic_write_json(ledger_path(a.project), d, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
