#!/usr/bin/env python3
"""The edit gates. A review copy or master of edit version vNN may be rendered only when:
  1. cut_qa.py has run on vNN and every "block" flag is fixed or waived with a reason;
  2. the independent cut reviewer's report exists (edit/verification/cut-review-vNN.md, studio-plugin/agents/cut-reviewer.md);
  3. every note Sid gave on an earlier version is verified in vNN (edit/notes-ledger.json, notes_ledger.py);
  and, for the master only, 4. Sid's final watch is recorded in the ledger, and the review render's colour tags
  (cut-qa-vNN/tags.json from check_tags.py) read Rec.709 1-1-1.
Graphics placement (episode_pipeline.py graphics) needs Sid's plain-cut watch recorded first.

    qa_gate.py PROJECT VERSION [--master]   -> exit 0 and "ok ..." when clear, exit 1 and the reasons when not
    qa_gate.py PROJECT --graphics           -> may graphics be placed yet?

Used by episode_pipeline.py (graphics and master steps) and the Claude Code hook tools/workspace/hooks/edit_guard.py.
Standard library only, Python 3.9+ (the hook runs on system python3).

Report:  <project>/edit/verification/cut-qa-<version>/flags.json   (cut_qa.py --out edit/verification/cut-qa-<version>)
Waivers: <project>/edit/verification/cut-qa-<version>/waivers.json, {"<check>@<at>": "why it is fine"}. A waiver is a
         written reason, not a skip.
Legacy:  <project>/edit/verification/gates.json {"legacy_up_to": "v23b", "why": "..."} exempts versions up to and including
         that one from gates 2-4 and the graphics gate (they were made before those gates existed); gate 1 always applies.
"""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import json
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)


def vkey(v: str) -> list:
    return [int(x) if x.isdigit() else x for x in re.findall(r"\d+|[a-z]+", v.lower().lstrip("v"))]


def qa_dir(project: str, version: str) -> str:
    return os.path.join(project, "edit", "verification", f"cut-qa-{version}")


def legacy(project: str, version: str | None = None) -> str | None:
    f = os.path.join(project, "edit", "verification", "gates.json")
    if not os.path.exists(f): return None
    g = json.load(open(f)); up = g.get("legacy_up_to")
    if not up: return None
    if version is None or vkey(version) <= vkey(up): return g.get("why", "legacy version")
    return None


def check_cut_qa(project: str, version: str) -> tuple[bool, str]:
    d = qa_dir(project, version); f = os.path.join(d, "flags.json")
    if not os.path.exists(f):
        return False, (f"no cut QA report for {version} ({os.path.relpath(f, project)} missing). Run cut_qa.py "
                       f"(or episode_pipeline.py CONFIG qa) with --out edit/verification/cut-qa-{version} first.")
    try:
        flags = json.load(open(f)).get("flags", [])
    except Exception as e:
        return False, f"cut QA report for {version} is unreadable ({e}); re-run cut_qa.py."
    w = os.path.join(d, "waivers.json")
    waivers = json.load(open(w)) if os.path.exists(w) else {}
    open_blocks = [x for x in flags if x.get("severity") == "block" and not str(waivers.get(f"{x.get('check')}@{x.get('at')}", "")).strip()]
    if open_blocks:
        lines = "; ".join(f"{x.get('at')} {x.get('check')}: {x.get('what', '')[:90]}" for x in open_blocks[:8])
        more = f" (+{len(open_blocks) - 8} more)" if len(open_blocks) > 8 else ""
        return False, (f"cut QA for {version} has {len(open_blocks)} open block flag(s): {lines}{more}. Fix them and re-run cut_qa.py, "
                       f"or add a reason per flag to {os.path.relpath(w, project)} as {{\"check@at\": \"why it is fine\"}}.")
    reviews = sum(x.get("severity") == "review" for x in flags)
    return True, f"cut QA clear ({len(waivers)} waived, {reviews} review notes)"


def check(project: str, version: str, master: bool = False) -> tuple[bool, str]:
    ok, msg = check_cut_qa(project, version)
    if not ok: return False, msg
    msgs = [msg]
    why = legacy(project, version)
    if why:
        return True, f"ok: {version}: {msg}; reviewer, notes and watch gates exempt (legacy: {why})."
    rev = os.path.join(project, "edit", "verification", f"cut-review-{version}.md")
    if not os.path.exists(rev):
        return False, (f"no independent cut review for {version} ({os.path.relpath(rev, project)} missing). Run the cut-reviewer "
                       f"subagent (studio-plugin/agents/cut-reviewer.md) on the review render and cut QA report first.")
    msgs.append("cut review present")
    from tools.editing.longform.notes_ledger import load, open_notes, has_watch
    d = load(project)
    still = open_notes(d, version, same_version=master)
    if still:
        lines = "; ".join(f"{n['id']} ({n['version']} {n['at']}, {n['status']}): {n['sid_said'][:60]}" for n in still[:6])
        tail = (" A master also needs every note on this version itself answered: fix it in a new version, or, if Sid "
                "decides to keep it, record his words with `notes_ledger.py PROJECT accept ID --in VERSION --why \"...\"`."
                if master else "")
        return False, (f"{len(still)} of Sid's notes are not verified in {version}: {lines}. Run notes_ledger.py PROJECT verify "
                       f"{version}, fix what fails, and `accept` look-only notes with what was checked.{tail}")
    msgs.append(f"{sum(1 for n in d['notes'] if n['status'] == 'verified')} notes verified")
    if master:
        gc = os.path.join(project, "edit", "verification", f"grade-check-{version}", "grade-check.json")
        if os.path.exists(gc) and any(f.get("severity") == "block" for f in json.load(open(gc)).get("flags", [])):
            return False, f"the grade check for {version} has a block (skin warmer or more saturated than the camera recorded): see {os.path.relpath(gc, project)}"
        ok_t, msg_t = tags_check(project, version)
        if not ok_t: return False, msg_t
        msgs.append(msg_t)
        w = has_watch(project, "final")
        if not w:
            return False, ("Sid's final watch is not recorded. He watches the finished review copy; record it with "
                           "notes_ledger.py PROJECT watch vNN --kind final --said \"his words\", add his notes, fix and verify them.")
        msgs.append(f"final watch of {w['version']} recorded")
    return True, "ok: " + version + ": " + "; ".join(msgs) + "."


def tags_check(project: str, version: str) -> tuple[bool, str]:
    """The master gate reads the colour tags cut_qa.py measured on the review render (cut-qa-vNN/tags.json, written
    by check_tags.py). Any file not tagged 1-1-1 (Rec.709) blocks the master: it would play washed out. A version
    checked before the tags check existed has no tags.json; that is noted, not blocked."""
    f = os.path.join(qa_dir(project, version), "tags.json")
    if not os.path.exists(f):
        return True, "colour tags not checked (no tags.json; run cut_qa.py with --render)"
    try:
        rep = json.load(open(f))
    except (OSError, ValueError) as e:
        return False, f"colour tag report for {version} is unreadable ({e}); re-run cut_qa.py with --render."
    bad = [r for r in rep.get("files", []) if not r.get("ok")]
    if bad or not rep.get("files"):
        return False, ("the render for " + version + " is not tagged Rec.709 1-1-1: "
                       + "; ".join(r.get("message", "")[:140] for r in bad) + " Fix the render tags (lib/resolve_build/render.py "
                       "TAGS) and re-render, then re-run cut_qa.py.")
    return True, "colour tags 1-1-1"


VERSIONED = re.compile(r"(?:^|[-_])(v\d+[a-z0-9]*)(?=[-_.])", re.I)


def version_of(name: str) -> str | None:
    """The edit version in a file name (rough-cut-v26c.mp4 -> v26c, haiku--short-v5-clean.mp4 -> v5), or None."""
    m = VERSIONED.search(name)
    return m.group(1).lower() if m else None


def is_short(project: str) -> bool:
    try:
        manifest = open(os.path.join(project, "content-manifest.yaml"), encoding="utf-8").read()
    except OSError:
        return False
    return bool(re.search(r'^format:\s*"?youtube-short"?\s*$', manifest, re.M))


def short_check(project: str, version: str) -> tuple[bool, str]:
    """A Short's cut needs that version's verify report (compose-editorial-short/verify_short_render.py) or Short QA
    report (edit-vertical-short/qa_short_cut.py) to exist and pass, in exports/review/ or exports/master/."""
    for folder in ("exports/review", "exports/master"):
        d = os.path.join(project, folder)
        for name in (os.listdir(d) if os.path.isdir(d) else []):
            if not name.endswith((".verify.json", ".qa.json")) or not re.search(rf"(?:^|[-_]){re.escape(version)}(?=[-_.])", name, re.I):
                continue
            try:
                rep = json.load(open(os.path.join(d, name)))
            except (OSError, ValueError):
                continue
            if not rep.get("failures") and not rep.get("failed") and rep.get("result", "pass") == "pass":
                return True, f"ok: {version}: Short check {name} passes."
    return False, (f"Short review gate: no passing verify report for {version}. Run compose-editorial-short/scripts/"
                   f"verify_short_render.py (or edit-vertical-short/scripts/qa_short_cut.py) on the {version} cut first.")


def graphics_ok(project: str) -> tuple[bool, str]:
    why = legacy(project)
    if why: return True, f"ok: graphics gate exempt (legacy: {why})."
    from tools.editing.longform.notes_ledger import has_watch
    w = has_watch(project, "plain")
    if not w:
        return False, ("Sid has not watched the plain A-roll cut yet. Graphics are timed to the cut, so his notes would move them: "
                       "send him the plain cut, then record notes_ledger.py PROJECT watch vNN --kind plain --said \"...\".")
    return True, f"ok: Sid's plain watch of {w['version']} is recorded ({w['date']})."


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--graphics" in sys.argv and len(args) == 1:
        ok, msg = graphics_ok(args[0])
    elif len(args) == 2:
        ok, msg = check(args[0], args[1], master="--master" in sys.argv)
    else:
        print(__doc__); sys.exit(2)
    print(msg); sys.exit(0 if ok else 1)
