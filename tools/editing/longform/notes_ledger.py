#!/usr/bin/env python3
"""Sid's notes ledger: every note he gives on a watched version, carried to the next version and proved fixed there.
Also records his two watches (the plain cut before graphics, and the finished video), which the gates read.

    notes_ledger.py PROJECT version vNN --plan EDIT_PLAN.json --dialogue DIALOGUE.wav [--render REVIEW.mp4]
    notes_ledger.py PROJECT watch vNN --kind plain|final --said "Sid's exact words"
    notes_ledger.py PROJECT add vNN --at 4:28 [--to 4:35] --said "the full word is missing" [--kind speech|picture|graphics|audio|grade|other]
                     [--gone "per se"] [--present "full"] [--max-pause 0.35]
    notes_ledger.py PROJECT fixed NOTE_ID --in vNN [--how "cut 'per se' (R26 out 615.93)"]
    notes_ledger.py PROJECT verify vNN          # map every note to vNN through source time, then check it there
    notes_ledger.py PROJECT accept NOTE_ID --in vNN --why "checked frames 11:05-11:08, no look-away"
    notes_ledger.py PROJECT status [vNN]        # exit 1 when a note is still open for vNN

The ledger lives at <project>/edit/notes-ledger.json. Why it exists: on the memory video a fix in v19 ("the harness just
the") created a new mid-sentence pause ("harness just [0.56 s] is") that Sid had to catch again, and notes lived only in chat.
- A note's time is in the version Sid watched. `verify` maps it through source time to the new version (a note whose
  source was cut out maps to "removed"), transcribes +-2.5 s there with whisper.cpp, and checks: words in --gone are no
  longer heard, words in --present are heard, and the longest pause within +-1 s of the spot is under --max-pause
  (0.35 s suits a mid-sentence pause; Sid's breaths are ~0.3 s).
  Backtest (memory video, Sid's v18 notes): v19 fails the "harness just" pause and v20 passes it; "gets full" stays open
  because whisper hears "gets fed" on the patched word, so it needs an ear and `accept`.
- Notes with no word or pause test (picture, graphics, grade) get a contact sheet of the mapped moment and stay
  "needs-look" until `accept` records what was checked. A note is never closed by assertion alone.
- `qa_gate.py` refuses a review copy or master of vNN while any note is open for it, and refuses graphics work until the
  plain watch is recorded.
Run with the workspace Python (.venv/bin/python): it needs numpy for the pause check.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from tools.review.cuts.notes_ledger import (  # noqa: E402, F401
    add_note,
    fmt,
    from_source,
    has_watch,
    ledger_path,
    load,
    note_text,
    open_notes,
    save,
    secs,
    segments,
    tl_segments,
    to_source,
)


def norm(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9']+", t.lower().replace("’", "'")))


def longest_pause(dialogue: str, t: float, half: float = 1.0) -> float:
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t - half):.3f}", "-t", f"{2 * half:.3f}", "-i", dialogue, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    if not len(x): return 0.0
    h = 160; n = len(x) // h; db = 20 * np.log10(np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)
    quiet = db < max(np.percentile(db, 10) + 15, -52)   # same speech gate as cut_qa.voiced_mask
    best = run = 0
    for q in quiet:
        run = run + 1 if q else 0; best = max(best, run)
    return round(best * 0.01, 2)


def cmd_version(a, d):
    d["versions"][a.v] = {k: v for k, v in dict(plan=a.plan, dialogue=a.dialogue, render=a.render).items() if v}
    print(f"registered {a.v}")


def cmd_watch(a, d):
    d["watches"].append(dict(version=a.v, kind=a.kind, date=datetime.date.today().isoformat(), sid_said=a.said))
    print(f"recorded Sid's {a.kind} watch of {a.v}")


def cmd_add(a, d):
    n = add_note(d, a.v, a.at, a.said, a.kind, a.to, a.gone, a.present, a.max_pause, beat=a.beat, cue=a.cue)
    print(f"{n['id']} added at {a.v} {n['at']}" + (f"-{n['at_end']}" if n.get("at_end") else ""))


def cmd_fixed(a, d):
    n = next(n for n in d["notes"] if n["id"] == a.id)
    n["status"] = "fixed"; n["fixed_in"] = a.v; n["history"].append(dict(event="fixed", version=a.v, how=a.how or ""))
    print(f"{a.id} marked fixed in {a.v}; run verify {a.v}")


def cmd_verify(a, d):
    from tools.editing.longform.slice_transcribe import transcribe
    V = d["versions"].get(a.v) or (_ for _ in ()).throw(SystemExit(f"register {a.v} first"))
    new = segments(V["plan"]); sheets = []
    for n in d["notes"]:
        if n["status"] in ("verified", "wontfix") or n["version"] == a.v: continue
        old = segments(d["versions"][n["version"]]["plan"])
        t = from_source(to_source(n["t"], old), new)
        rec = dict(event="verify", version=a.v, date=datetime.date.today().isoformat())
        if t is None:
            rec.update(result="unmapped", note="the noted moment is not in the new cut and has no nearby join"); n["history"].append(rec); continue
        t, removed = t; rec.update(at=fmt(t), removed=removed)
        heard = norm(transcribe(V["dialogue"], max(0, t - 2.5), 5.0)); rec["heard"] = heard
        ok, why = True, []
        for w in n["gone"]:
            if norm(w) in heard: ok = False; why.append(f"still hear '{w}'")
        for w in n["present"]:
            if norm(w) not in heard: ok = False; why.append(f"don't hear '{w}'")
        if n.get("max_pause"):
            p = longest_pause(V["dialogue"], t); rec["longest_pause_s"] = p
            if p > n["max_pause"]: ok = False; why.append(f"pause {p:.2f} s > {n['max_pause']} s")
        testable = bool(n["gone"] or n["present"] or n.get("max_pause"))
        if not testable:
            rec["result"] = "needs-look"
            if V.get("render"): sheets.append((n["id"], t))
        else:
            rec["result"] = "ok" if ok else "fail"; rec["why"] = "; ".join(why)
        n["history"].append(rec)
        n["status"] = "verified" if rec["result"] == "ok" else ("needs-look" if rec["result"] == "needs-look" else "open")
        n["verified_in"] = a.v if n["status"] == "verified" else n.get("verified_in")
        print(f"{n['id']} {n['version']} {n['at']} -> {a.v} {fmt(t)}{' (removed)' if removed else ''}: {rec['result']} {rec.get('why', '')}  [{heard[:70]}]")
    if sheets:
        from tools.editing.longform.contact_sheet import sheet
        out = ledger_path(a.project).parent / "verification" / f"notes-{a.v}"; out.mkdir(parents=True, exist_ok=True)
        for nid, t in sheets:
            sheet(V["render"], str(out / f"{nid}.png"), [max(0, t - 1.0), max(0, t - 0.5), t, t + 0.5, t + 1.0], cols=5, width=360)
        print(f"contact sheets for needs-look notes: {out}")


def cmd_accept(a, d):
    n = next(n for n in d["notes"] if n["id"] == a.id)
    n["status"] = "verified"; n["verified_in"] = a.v; n["history"].append(dict(event="accept", version=a.v, why=a.why, date=datetime.date.today().isoformat()))
    print(f"{a.id} verified in {a.v} by look: {a.why}")


def cmd_status(a, d):
    rows = d["notes"] if not a.v else [n for n in d["notes"] if n in open_notes(d, a.v) or n.get("verified_in") == a.v]
    for n in rows:
        print(f"{n['id']} {n['version']} {n['at']:>9} {n['status']:<11} {n['kind']:<8} {note_text(n)[:70]}")
    for w in d["watches"]: print(f"watch {w['kind']:<5} {w['version']} {w['date']} \"{note_text(w)[:60]}\"")
    if a.v and open_notes(d, a.v): print(f"{len(open_notes(d, a.v))} note(s) open for {a.v}"); sys.exit(1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project"); sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("version"); p.add_argument("v"); p.add_argument("--plan", required=True); p.add_argument("--dialogue", required=True); p.add_argument("--render")
    p = sub.add_parser("watch"); p.add_argument("v"); p.add_argument("--kind", choices=["plain", "final"], required=True); p.add_argument("--said", required=True)
    p = sub.add_parser("add"); p.add_argument("v"); p.add_argument("--at", required=True); p.add_argument("--to"); p.add_argument("--said", required=True)
    p.add_argument("--kind", default="speech", choices=["speech", "picture", "graphics", "audio", "grade", "other"])
    p.add_argument("--beat", help="a Short's scene id (video editor)"); p.add_argument("--cue", help='a sound cue, "sound@time"')
    p.add_argument("--gone", action="append"); p.add_argument("--present", action="append"); p.add_argument("--max-pause", type=float)
    p = sub.add_parser("fixed"); p.add_argument("id"); p.add_argument("--in", dest="v", required=True); p.add_argument("--how")
    p = sub.add_parser("verify"); p.add_argument("v")
    p = sub.add_parser("accept"); p.add_argument("id"); p.add_argument("--in", dest="v", required=True); p.add_argument("--why", required=True)
    p = sub.add_parser("status"); p.add_argument("v", nargs="?")
    a = ap.parse_args(); d = load(a.project)
    {"version": cmd_version, "watch": cmd_watch, "add": cmd_add, "fixed": cmd_fixed, "verify": cmd_verify, "accept": cmd_accept, "status": cmd_status}[a.cmd](a, d)
    if a.cmd != "status": save(a.project, d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
