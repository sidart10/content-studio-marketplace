#!/usr/bin/env python3
"""Record a video's lifecycle phase. The only writer of a manifest's top-level `phase:` line (the thumbnail_guard
hook denies hand edits to it): stages record themselves, so the manifest can't drift behind what happened.

  phase.py status  <VID-project>
  phase.py advance <VID-project> --to <phase> --by <skill> [--sid-said "his words"] [--evidence <path>] [--dry-run]
  phase.py reconcile <VID-project> [--dry-run]

advance   moves one step forward on the canonical lifecycle (validate_episode.py LIFECYCLE_PHASES), and only when
          `validate_episode.py --stage <target's stage>` passes for the project as it is. It writes `phase:`, appends a
          `phase_history` entry (from, to, at, by, evidence hash, Sid's words) and one line in the project's memory.md.
          The skill that finishes a stage calls it; nothing else edits `phase:`.
reconcile is for a video that is already live (rows in `releases.yaml`) while its
          manifest still says an earlier phase. It moves the phase to `published` in one step and records
          `reconciled_from: releases.yaml`, the release ids, and `gates_not_recorded`: the exact gate errors open at
          that moment (code -> count). No approval is invented; the validator reports those errors as
          `gate_not_recorded_before_publish` warnings and fails on anything new.

The older receipt-bound `validate_episode.py --transition-request` stays available as a stricter check.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

from tools.pipeline import validate_episode as ve
import yaml  # noqa: E402

VALIDATOR = Path(__file__).resolve().with_name("validate_episode.py")
LIVE_PHASES = ("published", "measurement", "archived")
# Shorts have no timing authority or integration pass (validate_episode.py validate_short), so their lifecycle steps over them.
SHORT_SKIP = ("timing_ready", "integration_review", "integration_approved")


def approved(manifest: dict, key: str) -> bool:
    return str((manifest.get("approvals") or {}).get(key) or "").strip().strip('"').lower().startswith("approved")


# The fact that defines each phase, checked on top of the stage validation (which only starts some checks later).
REQUIRES = {
    "angle_approved": (lambda m, p: approved(m, "topic_and_angle"), "approvals.topic_and_angle must record Sid's approval"),
    "script_locked": (lambda m, p: (m.get("script") or {}).get("locked") is True, "script.locked must be true (the writer locks it on Sid's approval)"),
    "integration_approved": (lambda m, p: approved(m, "integration_pass"), "approvals.integration_pass must record Sid's approval"),
    "rough_cut_approved": (lambda m, p: approved(m, "rough_cut"), "approvals.rough_cut must record Sid's approval"),
    "publish_ready": (lambda m, p: approved(m, "packaging"), "approvals.packaging must record Sid's approval"),
    "published": (lambda m, p: any(r.get("vid") == p.name and r.get("status") == "live" for r in
                                   (ve.load_yaml(ve.find_releases(p)).get("rows") or [] if ve.find_releases(p) else []) if isinstance(r, dict)),
                  "a live row for this video in releases.yaml (releases.py record, then verify)"),
}


def lifecycle(manifest: dict) -> list[str]:
    if str(manifest.get("format", "")).strip('"') == "youtube-short":
        return [p for p in ve.LIFECYCLE_PHASES if p not in SHORT_SKIP]
    return list(ve.LIFECYCLE_PHASES)


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def canonical(phase: object) -> str:
    name = ve.PHASE_ALIASES.get(str(phase), str(phase))
    return name if name in ve.LIFECYCLE_PHASES else "research"


def validate(project: Path, stage: str) -> dict:
    done = subprocess.run([sys.executable, str(VALIDATOR), str(project), "--stage", stage], capture_output=True, text=True)
    try:
        return json.loads(done.stdout)
    except json.JSONDecodeError:
        sys.exit(f"validate_episode.py failed: {done.stderr[-400:]}")


def write_phase(project: Path, new_phase: str, entry: dict, memory_line: str, dry: bool) -> None:
    path = project / "content-manifest.yaml"
    text = path.read_text(encoding="utf-8")
    if not re.search(r"^phase:.*$", text, re.M):
        sys.exit("the manifest has no top-level phase: line")
    text = re.sub(r"^phase:.*$", f"phase: {new_phase}", text, count=1, flags=re.M)
    item = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=1000)
    m = re.search(r"^phase_history:\s*(\[\])?\s*$", text, re.M)
    if m and m.group(1):            # phase_history: []
        text = text[: m.start()] + "phase_history:\n" + item + text[m.end() + 1:]
    elif m:                          # append after the last line of the existing block
        end = m.end()
        nxt = re.search(r"^(?![ -]|#|$).", text[end + 1:], re.M)
        cut = end + 1 + (nxt.start() if nxt else len(text) - end - 1)
        text = text[:cut].rstrip("\n") + "\n" + item + ("\n" if nxt else "") + text[cut:]
    else:                            # first entry: right after the phase line
        text = re.sub(r"^(phase:.*\n)", lambda mm: mm.group(1) + "phase_history:\n" + item, text, count=1, flags=re.M)
    check = yaml.safe_load(text)
    if check.get("phase") != new_phase or (check.get("phase_history") or [])[-1].get("to") != new_phase:
        sys.exit("refused: the manifest would not round-trip; nothing written")
    if dry:
        print(json.dumps({"would_write": {"phase": new_phase, "phase_history_entry": entry, "memory": memory_line}}, indent=1, ensure_ascii=False))
        return
    path.write_text(text, encoding="utf-8")
    memory = project / "memory.md"
    if memory.is_file():
        with memory.open("a", encoding="utf-8") as f:
            f.write(f"\n- {entry['at'][:10]} phase {entry['from']} -> {entry['to']} ({entry['by']}). {memory_line}\n")
    print(json.dumps({"phase": new_phase, "phase_history_entry": entry}, ensure_ascii=False))
    refresh_board()


def refresh_board() -> None:
    """Push the new phase to the shared board (tools/workspace/board_sync.py), detached and silent: the phase is
    already recorded, and a machine without the vercel CLI simply skips it."""
    if not shutil.which("vercel"):
        return
    try:
        subprocess.Popen([sys.executable, "-m", "tools.workspace.board_sync", "--only", "projects"],
                         cwd=Path(__file__).resolve().parents[2], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def _resolve_project(arg: Path) -> Path:
    if arg.is_dir():
        return arg.resolve()
    from tools.shared.paths import project_dir

    return project_dir(str(arg)).resolve()


def c_status(a) -> int:
    project = _resolve_project(a.project)
    manifest = ve.load_yaml(project / "content-manifest.yaml")
    print(json.dumps({"phase": manifest.get("phase"), "canonical": canonical(manifest.get("phase")),
                      "phase_history": manifest.get("phase_history") or []}, indent=1, ensure_ascii=False, default=str))
    return 0


def c_advance(a) -> int:
    project = _resolve_project(a.project)
    manifest = ve.load_yaml(project / "content-manifest.yaml")
    current = canonical(manifest.get("phase"))
    steps = lifecycle(manifest)
    if a.to not in steps:
        sys.exit(f"--to must be a phase on this video's lifecycle: {', '.join(steps)}")
    if current not in steps:   # a Short sitting on a long-form-only phase moves on from the one before it
        current = next(p for p in reversed(ve.LIFECYCLE_PHASES[: ve.LIFECYCLE_PHASES.index(current) + 1]) if p in steps)
    here, there = steps.index(current), steps.index(a.to)
    if there != here + 1:
        sys.exit(f"refused: {current} -> {a.to} is not the next step (next is {steps[min(here + 1, len(steps) - 1)]}). "
                 "Advance one step at a time; a live video whose manifest fell behind uses `phase.py reconcile`.")
    need = REQUIRES.get(a.to)
    if need and not need[0](manifest, project):
        sys.exit(f"refused: {a.to} needs {need[1]}.")
    stage = ve.PHASE_TO_STAGE[a.to]
    report = validate(project, stage)
    if report.get("errors"):
        codes = Counter(e["code"] for e in report["errors"])
        sys.exit(f"refused: validate_episode.py --stage {stage} has {len(report['errors'])} error(s): {dict(codes)}. Fix them first.")
    entry = {"from": str(manifest.get("phase")), "to": a.to, "at": now(), "by": a.by}
    if a.evidence:
        ev = Path(a.evidence) if Path(a.evidence).is_absolute() else project / a.evidence
        if not ev.is_file():
            sys.exit(f"no such evidence file: {a.evidence}")
        entry["evidence"] = {"path": str(ev.relative_to(project)) if ev.is_relative_to(project) else str(ev),
                             "sha256": hashlib.sha256(ev.read_bytes()).hexdigest()}
    if a.sid_said:
        entry["sid_said"] = a.sid_said
    write_phase(project, a.to, entry, f"Validated at the {stage} stage." + (f' Sid: "{a.sid_said}"' if a.sid_said else ""), a.dry_run)
    return 0


def c_reconcile(a) -> int:
    project = _resolve_project(a.project)
    manifest = ve.load_yaml(project / "content-manifest.yaml")
    if str(manifest.get("phase")) in LIVE_PHASES:
        sys.exit(f"nothing to reconcile: phase is already {manifest.get('phase')}")
    releases = ve.find_releases(project)
    rows = [r for r in (ve.load_yaml(releases).get("rows") or []) if isinstance(r, dict) and r.get("vid") == project.name] if releases else []
    from tools.pipeline.project_view import video_is_live
    live = video_is_live(rows, project.name)   # the video itself, not a carousel or text post made from it
    if not live:
        sys.exit("refused: releases.yaml has no live row of the video itself (form short, long or reel), so there is no evidence it was published. "
                 "Use `phase.py advance` through the stages instead.")
    report = validate(project, "publish")
    gates = dict(Counter(e["code"] for e in report.get("errors") or []))
    entry = {"from": str(manifest.get("phase")), "to": "published", "at": now(), "by": "phase.py reconcile",
             "reconciled_from": "releases.yaml", "release_ids": [r["release_id"] for r in live], "gates_not_recorded": gates}
    note = (f"Reconciled from {len(live)} live post(s) in releases.yaml; {sum(gates.values())} gate error(s) were open when it went live "
            f"and are kept as history, not approvals: {', '.join(sorted(gates)) or 'none'}.")
    write_phase(project, "published", entry, note, a.dry_run)
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("status"); s.add_argument("project", type=Path)
    s = sp.add_parser("advance"); s.add_argument("project", type=Path); s.add_argument("--to", required=True); s.add_argument("--by", required=True)
    s.add_argument("--sid-said"); s.add_argument("--evidence"); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("reconcile"); s.add_argument("project", type=Path); s.add_argument("--dry-run", action="store_true")
    a = p.parse_args()
    return {"status": c_status, "advance": c_advance, "reconcile": c_reconcile}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
