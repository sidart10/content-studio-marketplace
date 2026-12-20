#!/usr/bin/env python3
"""Release receipts in git, so checkpoints run from a fresh cloud clone (#54).

Each live post's Release record (`<project>/exports/master/releases/<release_id>.json`, written by releases.py and
backfilled on 2026-11-18) is what checkpoints_due and build_checkpoint read first. They sat under git-ignored
`exports/`, so a cloud clone saw every live post as "missing release receipt" (132 of 132 blocked) and no checkpoint
could run with the Mac asleep. These receipts are small JSON (ids, urls, times, the master's hash), never media, so
they go into git; everything else under exports/ (masters, covers, captions, renders) stays ignored.

    python3 -m tools.posting.release_receipts status [--json]   # live rows: receipt tracked / ignored / missing
    python3 -m tools.posting.release_receipts fix-ignores [--apply]
                                    # rewrite the root and each project's managed .gitignore block so receipts are
                                    # not ignored (dry run without --apply); idempotent

After `fix-ignores --apply` on the Mac checkout, the nightly records backup stages the receipts
(`workspace/*/*/exports/master/releases/*.json`) with the other records.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import resolve_layout

def _root_dir() -> Path:
    override = globals().get("ROOT")
    if override is not None:
        return Path(override)
    layout = resolve_layout()
    return layout.workspace_root.parent if layout.mode == "embedded" else layout.workspace_root


def _reg_path() -> Path:
    override = globals().get("REG")
    return Path(override) if override is not None else resolve_layout().releases_path


def __getattr__(name: str):
    if name == "ROOT":
        return _root_dir()
    if name == "REG":
        return _reg_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


MARK = "# release receipts (#54): exports/master/releases/*.json are records, kept in git"

ROOT_OLD = "**/exports/"
ROOT_NEW = f"""{MARK}
**/exports/*
!workspace/*/*/exports/master/
workspace/*/*/exports/master/*
!workspace/*/*/exports/master/releases/
workspace/*/*/exports/master/releases/*
!workspace/*/*/exports/master/releases/*.json"""

PROJECT_NEW = f"""{MARK}
/exports/*
!/exports/master/
/exports/master/*
!/exports/master/releases/
/exports/master/releases/*
!/exports/master/releases/*.json"""
PROJECT_OLD = ("/exports/", "exports/")
BLOCKS = ("# BEGIN new-video-project managed media", "# BEGIN youtube-content-studio managed media")


def fix_root(text: str) -> str:
    if MARK in text:
        return text
    lines = text.split("\n")
    return "\n".join(ROOT_NEW if line.strip() == ROOT_OLD else line for line in lines)


def fix_project(text: str) -> str:
    """Only inside a managed media block; any other rule Sid or a project wrote is left alone."""
    if MARK in text:
        return text
    out, inside = [], False
    for line in text.split("\n"):
        if line.strip() in BLOCKS:
            inside = True
        elif line.strip().startswith("# END ") and inside:
            inside = False
        out.append(PROJECT_NEW if inside and line.strip() in PROJECT_OLD else line)
    return "\n".join(out)


def targets(root: Path | None = None) -> list[Path]:
    root = _root_dir() if root is None else Path(root)
    files = [root / ".gitignore"]
    for area in ("1-Projects", "5-Archive"):
        files += sorted((root / "workspace" / area).glob("*/.gitignore"))
    return [f for f in files if f.is_file()]


def fix_ignores(root: Path | None = None, apply: bool = False) -> dict:
    root = _root_dir() if root is None else Path(root)
    changed = []
    for f in targets(root):
        old = f.read_text(encoding="utf-8")
        new = fix_root(old) if f == root / ".gitignore" else fix_project(old)
        if new != old:
            changed.append(str(f.relative_to(root)))
            if apply:
                f.write_text(new, encoding="utf-8")
    return {"ok": True, "applied": apply, "changed": changed, "count": len(changed)}


def ignored(paths: list[str], root: Path) -> set[str]:
    if not paths:
        return set()
    proc = subprocess.run(["git", "check-ignore", "--stdin"], cwd=root, input="\n".join(paths), capture_output=True, text=True)
    return set(proc.stdout.split())


def tracked(paths: list[str], root: Path) -> set[str]:
    if not paths:
        return set()
    proc = subprocess.run(["git", "ls-files", "--", *paths], cwd=root, capture_output=True, text=True)
    return set(proc.stdout.split())


def status(root: Path | None = None, reg: Path | None = None) -> dict:
    import yaml
    try:
        from tools.workspace.moved_paths import current
    except ImportError:  # clean public export without private archive move history
        def current(path: str | Path, root: Path) -> Path:
            p = Path(path)
            return p if p.is_absolute() else root / p
    root_eff = _root_dir() if root is None else Path(root)
    try:
        layout = resolve_layout() if root is None else None
    except FileNotFoundError:
        layout = None
    if layout is not None:
        reg = reg or layout.releases_path
        receipt_base = layout.workspace_root if layout.mode == "split" else root_eff / "workspace"
    else:
        if reg is None:
            candidate = root_eff / "workspace" / "releases.yaml"
            reg = candidate if candidate.is_file() else root_eff / "releases.yaml"
        receipt_base = root_eff / "workspace" if (root_eff / "workspace").is_dir() else root_eff
    root = root_eff
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or []
    live = [r for r in rows if r.get("status") == "live"]
    paths, missing, no_record = [], [], []
    for r in live:
        if not r.get("release_record"):
            no_record.append(r.get("release_id"))
            continue
        p = current(receipt_base / r["release_record"], root)
        rel = str(p.relative_to(root)) if p.is_relative_to(root) else str(p)
        (paths if p.is_file() else missing).append(rel if p.is_file() else r.get("release_id"))
    ign, trk = ignored(paths, root), tracked(paths, root)
    c = Counter("tracked" if p in trk else "ignored" if p in ign else "untracked" for p in paths)
    return {"live": len(live), "receipts_here": len(paths), **c, "missing_here": len(missing),
            "no_release_record": no_record, "missing": missing[:20]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("status"); s.add_argument("--json", action="store_true")
    s = sp.add_parser("fix-ignores"); s.add_argument("--apply", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "fix-ignores":
        print(json.dumps(fix_ignores(apply=a.apply), indent=1))
        return 0
    from tools.shared.venv import reexec_in_workspace_venv
    reexec_in_workspace_venv("yaml")
    print(json.dumps(status(), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
