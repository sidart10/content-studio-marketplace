#!/usr/bin/env python3
"""Combine the Mac's and the cloud's copies of the append-only record logs (each bank's history.jsonl, the spend ledger).

Both machines append to the same logs between syncs. Git calls that a conflict, so a records commit could not reach
main and the two copies drifted apart (2026-11-27 to 2026-12-13: Studio showed 16-day-old numbers). A log merges safely
when both sides still hold every line of the shared base. The result is every line of both copies, once: shared lines
keep their place, and the lines only one side has go between them in time order, each side's own order kept. If either
side changed or dropped a line of the base, nothing is merged and the conflict is reported. No line is ever rewritten.

A generated catalog beside a merged log (catalog.md, catalog.json) matches neither side's log any more: one side's copy
is taken, and the bank's own `catalog` command rebuilds it.

    python3 -m tools.workspace.merge_records resolve [--catalogs ours|theirs]
        # in a checkout stopped at a merge conflict: combine every conflicted log and stage it; take one side's copy of
        # the generated catalogs. Other conflicts are left for a person. Prints one JSON line.

`commit_records` calls `merged_tree` when a records push meets the other machine's records, with no checkout.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
UTC = datetime.timezone.utc
TIME_KEYS = ("at", "logged_at", "ts")
GENERATED = ("catalog.md", "catalog.json")


def _creator_tz() -> datetime.tzinfo:
    from tools.shared.workspace_layout import creator_profile
    try:
        tz_name = (creator_profile() or {}).get("timezone") or "UTC"
    except (FileNotFoundError, OSError, ValueError):
        tz_name = "UTC"
    try:
        return ZoneInfo(str(tz_name))
    except Exception:
        return UTC


def _rebuild_map() -> dict[str, str]:
    from tools.shared.workspace_layout import resolve_layout
    try:
        layout = resolve_layout()
        area_key = (
            layout.releases_path.parent.relative_to(ROOT).as_posix()
            if layout.mode == "embedded"
            else "releases"
        )
    except (FileNotFoundError, ValueError):
        area_key = "releases"
    return {
        area_key: "tools.posting.releases",
        "workspace/4-Resources/content-calendar": "tools.planning.calendar.content_calendar",
        "workspace/4-Resources/idea-bank": "tools.research.ideas.idea_bank",
        "workspace/4-Resources/learnings": "tools.analytics.learnings",
    }


def __getattr__(name: str):
    if name == "SID_TZ":
        return _creator_tz()
    if name == "REBUILD":
        return _rebuild_map()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


EPOCH = datetime.datetime.min.replace(tzinfo=UTC)


class NotAppendOnly(ValueError):
    """A side changed or dropped a line that was already in the log."""


def machine_zones() -> tuple[datetime.tzinfo, datetime.tzinfo]:
    """(this machine's zone, the other machine's). A stamp without a zone is local time where it was written."""
    here = datetime.datetime.now().astimezone().utcoffset()
    tz = _creator_tz()
    return (UTC, tz) if here == datetime.timedelta(0) else (tz, UTC)


def _times(lines: list[str], zone: datetime.tzinfo) -> list[datetime.datetime]:
    """When each line was written, in UTC. A line with no readable stamp keeps the time of the line before it."""
    out, last = [], EPOCH
    for line in lines:
        try:
            event = json.loads(line)
            raw = next(str(event[k]) for k in TIME_KEYS if event.get(k))
            t = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            last = (t if t.tzinfo else t.replace(tzinfo=zone)).astimezone(UTC)
        except (ValueError, TypeError, AttributeError, StopIteration):
            pass
        out.append(last)
    return out


def _numbered(lines: list[str]) -> list[tuple[str, int]]:
    """Each line with how many times it has already appeared, so the 2nd copy of a repeated line is its own thing."""
    seen: collections.Counter = collections.Counter()
    out = []
    for line in lines:
        out.append((line, seen[line]))
        seen[line] += 1
    return out


def _in_order(pairs: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """The longest run of (i, j) pairs, given sorted by i, whose j also rises: the shared lines both copies hold in
    the same order. Every j is different."""
    ends, at, before = [], [], []   # ends[k]: the smallest j that ends a rising run of k + 1 pairs; at[k]: its pair
    for n, (_, j) in enumerate(pairs):
        k = bisect.bisect_left(ends, j)
        before.append(at[k - 1] if k else -1)
        if k == len(ends):
            ends.append(j)
            at.append(n)
        else:
            ends[k], at[k] = j, n
    out, n = [], at[-1] if at else -1
    while n != -1:
        out.append(pairs[n])
        n = before[n]
    return out[::-1]


def merge_log(base: list[str], ours: list[str], theirs: list[str], ours_zone: datetime.tzinfo | None = None,
              theirs_zone: datetime.tzinfo = UTC) -> list[str]:
    """Every line of both copies, once. Lines the copies share keep their place; between them, the lines only one
    side has go in time order with each side's own order kept. A copy need not be `base` plus a tail: after one
    merge the other machine's lines sit among this machine's, and the next merge must still work. A line repeated in
    a log is matched copy for copy (the 2nd with the 2nd), so merging a copy that is merely behind adds nothing."""
    if ours_zone is None:
        ours_zone = _creator_tz()
    for side in (ours, theirs):
        if collections.Counter(base) - collections.Counter(side):
            raise NotAppendOnly("a side changed or dropped lines that were already in the log")
    place = {key: j for j, key in enumerate(_numbered(theirs))}
    shared = [(i, place[key]) for i, key in enumerate(_numbered(ours)) if key in place]
    anchors = _in_order(shared)
    crossed = {j for _, j in shared} - {j for _, j in anchors}   # shared but in another order: ours' place wins
    ta, tb = _times(ours, ours_zone), _times(theirs, theirs_zone)
    out, i, j = [], 0, 0
    for stop_a, stop_b in [*anchors, (len(ours), len(theirs))]:
        while i < stop_a or j < stop_b:
            if j < stop_b and j in crossed:
                j += 1
            elif j >= stop_b or (i < stop_a and ta[i] <= tb[j]):
                out.append(ours[i])
                i += 1
            else:
                out.append(theirs[j])
                j += 1
        if stop_a < len(ours):
            out.append(ours[stop_a])
        i, j = stop_a + 1, stop_b + 1
    return out


def _lines(text: str) -> list[str]:
    """Records are separated by a line feed only: a JSON string may hold U+2028 and the like, which splitlines breaks."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def merge_text(base: str, ours: str, theirs: str, ours_zone: datetime.tzinfo | None = None,
               theirs_zone: datetime.tzinfo = UTC) -> str:
    if ours_zone is None:
        ours_zone = _creator_tz()
    lines = merge_log(_lines(base), _lines(ours), _lines(theirs), ours_zone, theirs_zone)
    return "\n".join(lines) + ("\n" if lines else "")


def is_log(path: str) -> bool:
    return path.endswith(".jsonl")


def is_generated(path: str) -> bool:
    return Path(path).name in GENERATED


class GitError(RuntimeError):
    """A git command this tool depends on failed. Nothing may be reported as merged after one."""


def git(*args: str, root: Path, env: dict | None = None, stdin: str | None = None) -> subprocess.CompletedProcess:
    """Bytes in and out, decoded here, so no line ending inside a record is ever translated."""
    p = subprocess.run(["git", *args], cwd=root, capture_output=True, env={**os.environ, **env} if env else None,
                       input=None if stdin is None else stdin.encode("utf-8", "surrogateescape"))
    p.stdout, p.stderr = p.stdout.decode("utf-8", "surrogateescape"), p.stderr.decode("utf-8", "replace")
    return p


def must(*args: str, root: Path, env: dict | None = None, stdin: str | None = None) -> str:
    p = git(*args, root=root, env=env, stdin=stdin)
    if p.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])}: {(p.stderr or p.stdout).strip()[-200:]}")
    return p.stdout


def _at(ref: str, path: str, root: Path) -> tuple[str, str] | None:
    """(mode, text) of a file in a commit; None when the commit has no such file. A git failure raises: an unreadable
    base must never pass for an empty one."""
    entry = must("ls-tree", "-z", ref, "--", path, root=root).split("\0")[0]
    if not entry:
        return None
    mode, kind, sha = entry.split("\t")[0].split()
    return (mode, must("cat-file", "blob", sha, root=root)) if kind == "blob" else None


def merged_tree(root: Path, ours: str, theirs: str, ours_zone: datetime.tzinfo, theirs_zone: datetime.tzinfo,
                catalogs: str = "ours") -> dict:
    """Merge commit `theirs` into `ours` inside the object store (no checkout, like commit_records' scratch merge).
    Returns {"tree": <id>, "merged": [logs], "catalogs": [paths taken from one side, to rebuild]} or
    {"tree": None, "unresolved": [paths]} or {"tree": None, "error": ...}."""
    try:
        mt = git("merge-tree", "--write-tree", "--name-only", "--no-messages", "-z", ours, theirs, root=root)
        parts = [p for p in mt.stdout.split("\0") if p]
        if mt.returncode not in (0, 1) or not parts:
            raise GitError((mt.stderr or mt.stdout).strip()[-200:])
        tree, paths = parts[0], sorted(set(parts[1:]))
        if mt.returncode == 0:
            return {"tree": tree, "merged": [], "catalogs": []}
        base = must("merge-base", ours, theirs, root=root).strip()
        put, merged, taken, unresolved = {}, [], [], []
        for path in paths:
            a, b = _at(ours, path, root), _at(theirs, path, root)
            if a is None or b is None:
                unresolved.append(path)
            elif is_log(path):
                try:
                    put[path] = (a[0], merge_text((_at(base, path, root) or ("", ""))[1], a[1], b[1], ours_zone, theirs_zone))
                    merged.append(path)
                except NotAppendOnly:
                    unresolved.append(path)
            elif is_generated(path):
                put[path] = a if catalogs == "ours" else b
                taken.append(path)
            else:
                unresolved.append(path)
        if unresolved:
            return {"tree": None, "unresolved": unresolved}
        with tempfile.TemporaryDirectory() as tmp:
            env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
            must("read-tree", tree, root=root, env=env)
            for path, (mode, text) in put.items():
                blob = must("hash-object", "-w", "--stdin", root=root, stdin=text).strip()
                must("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}", root=root, env=env)
            return {"tree": must("write-tree", root=root, env=env).strip(), "merged": merged, "catalogs": taken}
    except GitError as exc:
        return {"tree": None, "unresolved": [], "error": str(exc)}


def resolve(root: Path = ROOT, catalogs: str = "theirs") -> dict:
    """In a checkout stopped at a merge conflict: combine each conflicted log and stage it, take one side's copy of the
    generated catalogs, leave everything else. Any git failure stops it with ok false."""
    here, there = machine_zones()
    merged, taken, left = [], [], []
    try:
        stages: dict = {}
        for entry in must("ls-files", "-u", "-z", root=root).split("\0"):
            if entry:
                meta, path = entry.split("\t", 1)
                _, sha, stage = meta.split()
                stages.setdefault(path, {})[int(stage)] = sha
        for path, shas in sorted(stages.items()):
            if 2 not in shas or 3 not in shas:
                left.append(path)
                continue
            base, ours, theirs = (must("cat-file", "blob", shas[n], root=root) if n in shas else "" for n in (1, 2, 3))
            if is_log(path):
                try:
                    text = merge_text(base, ours, theirs, here, there)
                except NotAppendOnly:
                    left.append(path)
                    continue
                merged.append(path)
            elif is_generated(path):
                text = ours if catalogs == "ours" else theirs
                taken.append(path)
            else:
                left.append(path)
                continue
            (root / path).write_bytes(text.encode("utf-8", "surrogateescape"))
            must("add", "--", path, root=root)
        still = sorted(p for p in must("diff", "--name-only", "--diff-filter=U", "-z", root=root).split("\0") if p)
    except GitError as exc:
        return {"ok": False, "error": str(exc), "merged": merged, "catalogs_taken": taken, "left": left}
    rebuild_map = _rebuild_map()
    rebuild = sorted({f"python3 -m {rebuild_map[d]} catalog" for d in {str(Path(p).parent) for p in merged + taken}
                      if d in rebuild_map})
    return {"ok": not still, "merged": merged, "catalogs_taken": taken, "catalogs_from": catalogs, "left": still,
            "rebuild_with": rebuild}


def rebuild(root: Path, paths: list[str]) -> list[str]:
    """Run the `catalog` command of each bank that owns one of `paths`, in the checkout at `root`. Returns the
    commands that failed."""
    failed = []
    rebuild_map = _rebuild_map()
    for bank in sorted({str(Path(p).parent) for p in paths}):
        if bank in rebuild_map:
            run = subprocess.run([sys.executable, "-m", rebuild_map[bank], "catalog"], cwd=root, capture_output=True)
            if run.returncode != 0:
                failed.append(f"python3 -m {rebuild_map[bank]} catalog")
    return failed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("resolve", help="combine the conflicted logs of a merge that stopped in this checkout")
    r.add_argument("--catalogs", choices=["ours", "theirs"], default="theirs",
                   help="whose generated catalog to keep until the bank's catalog command rebuilds it")
    a = ap.parse_args(argv)
    out = resolve(catalogs=a.catalogs)
    print(json.dumps(out))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
