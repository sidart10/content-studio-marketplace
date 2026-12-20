#!/usr/bin/env python3
"""The decision log (#48): an append-only record of asks, Sid's answers, corrections, blocks, status pings and the
agent's own decisions, written at the end of every turn on the Mac and in the cloud.

    python3 -m tools.workspace.decisions.log ingest <transcript.jsonl> [--session ID]   # what the Stop hook runs
    python3 -m tools.workspace.decisions.log show [--date YYYY-MM-DD] [--kind K] [--json]
    python3 -m tools.workspace.decisions.log decided --type T --what "..." (--commit SHA | --file PATH) [--why ...]
    python3 -m tools.workspace.decisions.log undo <decision-id> [--sid-said "..."]
    python3 -m tools.workspace.decisions.log export                                    # copy into the tracked log

Where it lives: `.state/decision-log/entries/<PT date>.jsonl` in the main checkout (a worktree session writes there
too, so nothing is lost when the worktree goes). Cloud sessions start from a fresh clone and leave nothing in
`.state`, so in the cloud the hook also writes the tracked copy under `<content-area>/agent/decision-log/<PT date>.jsonl`,
which the session's push carries; `export` does the same on the Mac. Studio's API
(#39) replaces both once it exists. Entries are never edited: an undo is a new entry, and ids are stable, so a
re-read of the same transcript adds nothing.

Fatigue: an answer of 4 words or fewer (a tapped label counts its words) after 3 or more asks in the 30 minutes up to
it, across every session, is `fatigue_suspect` and never earns autonomy.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools.workspace.decisions import autonomy  # noqa: E402
from tools.workspace.decisions.extract import SCHEMA, State, entries_from  # noqa: E402

try:
    from zoneinfo import ZoneInfo
    PT = ZoneInfo("America/Los_Angeles")
except Exception:  # noqa: BLE001 - no tz database: fall back to a fixed offset
    PT = timezone(timedelta(hours=-8))

from tools.shared.workspace_layout import resolve_layout  # noqa: E402

FATIGUE_ASKS, FATIGUE_WINDOW_MIN, FATIGUE_WORDS = 3, 30, 4


def _default_tracked() -> Path:
    return resolve_layout().releases_path.parent / "agent/decision-log"


def __getattr__(name: str):
    if name == "TRACKED":
        return _default_tracked()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def tracked_dir() -> Path:
    override = globals().get("TRACKED")
    if override is not None:
        return Path(override)
    return Path(os.environ["DECISION_LOG_TRACKED"]) if os.environ.get("DECISION_LOG_TRACKED") else _default_tracked()


def main_checkout(root: Path = ROOT) -> Path:
    """The main checkout, so a worktree session's log outlives its worktree."""
    git = root / ".git"
    if git.is_file():
        try:
            line = git.read_text(encoding="utf-8").strip()
            gitdir = Path(line.split(":", 1)[1].strip())
            if not gitdir.is_absolute():
                gitdir = (root / gitdir).resolve()
            if gitdir.parent.name == "worktrees" and gitdir.parent.parent.name == ".git":
                return gitdir.parent.parent.parent
        except (OSError, IndexError):
            pass
    return root


def state_dir() -> Path:
    override = os.environ.get("DECISION_LOG_DIR")
    return Path(override) if override else main_checkout() / ".state/decision-log"


def is_cloud() -> bool:
    return os.environ.get("CLAUDE_CODE_REMOTE", "").lower() in ("1", "true", "yes")


def parse_at(at: str) -> datetime:
    try:
        d = datetime.fromisoformat((at or "").replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def pt_date(at: str) -> str:
    return parse_at(at).astimezone(PT).date().isoformat()


def day_file(day: str, base: Path | None = None) -> Path:
    return (base or state_dir()) / "entries" / f"{day}.jsonl"


def read_day(day: str, base: Path | None = None) -> list[dict]:
    out = []
    try:
        with open(day_file(day, base), encoding="utf-8") as f:
            for line in f:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def read_entries(days: int | None = None, base: Path | None = None) -> list[dict]:
    folder = (base or state_dir()) / "entries"
    files = sorted(folder.glob("*.jsonl")) if folder.is_dir() else []
    if days is not None:
        cutoff = (datetime.now(PT).date() - timedelta(days=days)).isoformat()
        files = [f for f in files if f.stem >= cutoff]
    return [e for f in files for e in read_day(f.stem, base)]


def _append(entries: list[dict], folder: Path) -> int:
    by_day: dict[str, list[dict]] = {}
    for e in entries:
        by_day.setdefault(pt_date(e["at"]), []).append(e)
    added = 0
    for day, rows in by_day.items():
        path = folder / f"{day}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        seen = set()
        if path.is_file():
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        seen.add(json.loads(line).get("id"))
                    except ValueError:
                        continue
        new = [r for r in rows if r["id"] not in seen]
        if new:
            with open(path, "a", encoding="utf-8") as f:   # O_APPEND: whole lines from concurrent sessions don't mix
                f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new))
            added += len(new)
    return added


def append(entries: list[dict], base: Path | None = None) -> int:
    base = base or state_dir()
    added = _append(entries, base / "entries")
    if is_cloud() and entries:
        _append(entries, tracked_dir())
    return added


def flag_fatigue(batch: list[dict], base: Path | None = None) -> None:
    """Set asks_in_30min and fatigue_suspect on each answer in the batch, counting asks from every session."""
    answers = [e for e in batch if e["kind"] == "answer"]
    if not answers:
        return
    days = sorted({pt_date(e["at"]) for e in answers})
    first = (datetime.fromisoformat(days[0]) - timedelta(days=1)).date().isoformat()
    known = {e["id"]: e for d in [first] + days for e in read_day(d, base) if e.get("kind") == "ask"}
    known.update({e["id"]: e for e in batch if e["kind"] == "ask"})
    asks = [parse_at(e["at"]) for e in known.values()]
    for a in answers:
        t = parse_at(a["at"])
        n = sum(1 for x in asks if t - timedelta(minutes=FATIGUE_WINDOW_MIN) <= x <= t)
        a["asks_in_30min"] = n
        a["fatigue_suspect"] = bool(a.get("approval")) and n >= FATIGUE_ASKS and a.get("word_count", 99) <= FATIGUE_WORDS


def apply_overrides(batch: list[dict]) -> list[str]:
    """Sid's first override of a promoted type demotes it: a decline, another pick or a correction."""
    demoted = []
    for e in batch:
        t = e.get("decision_type")
        if not t or not e.get("counts_as_sid") or e.get("verdict") == "skipped":
            continue
        override = (e["kind"] == "answer" and (not e.get("approval") or e.get("correction"))) or e["kind"] == "correction"
        if override and autonomy.level(t) != "ask" and autonomy.demote(t, f"override: {e['kind']}", e.get("words", "")):
            demoted.append(t)
    return demoted


def ingest(transcript: Path, session: str | None = None, base: Path | None = None) -> dict:
    """Read the transcript from where the last run stopped; append the new entries. Safe to run any number of times."""
    base = base or state_dir()
    session = session or transcript.stem
    cursor_file = base / "cursors" / f"{session}.json"
    try:
        cur = json.loads(cursor_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cur = {}
    offset = cur.get("offset", 0)
    size = transcript.stat().st_size
    if size < offset:          # rewritten: read it all again; stable ids keep it from doubling
        offset, cur = 0, {}
    state = State(cur.get("state"))
    records = []
    with open(transcript, "rb") as f:
        f.seek(offset)
        for raw in f:
            if not raw.endswith(b"\n"):
                break          # a line still being written: next run
            offset += len(raw)
            if b'"type":"user"' not in raw and b'"type":"assistant"' not in raw \
                    and b'"type": "user"' not in raw and b'"type": "assistant"' not in raw:
                continue
            try:
                records.append(json.loads(raw))
            except ValueError:
                continue
    host = "cloud" if is_cloud() else "mac"
    batch = entries_from(records, session, host, state)
    flag_fatigue(batch, base)
    added = append(batch, base)
    demoted = apply_overrides(batch)
    cursor_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = cursor_file.with_suffix(".tmp")
    tmp.write_text(json.dumps({"offset": offset, "state": state.dump(),
                               "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}), encoding="utf-8")
    tmp.replace(cursor_file)
    return {"session": session, "records": len(records), "entries": len(batch), "added": added, "demoted": demoted}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_decided(dtype: str, what: str, *, commit: str | None = None, file: str | None = None, why: str = "",
                   session: str = "", base: Path | None = None, root: Path = ROOT) -> dict:
    """The agent decided something itself (a type at report or log). Record it before a file change (the file is
    backed up for the undo) or after a commit (the undo reverts it)."""
    import hashlib
    base = base or state_dir()
    if dtype in autonomy.HARD:
        raise ValueError(f"{dtype} is a hard rule: the agent never decides it")
    lv = autonomy.level(dtype)
    if lv == "ask":
        raise ValueError(f"{dtype} is at ask: ask Sid instead")
    if not (commit or file):
        raise ValueError("a decision needs an undo: --commit SHA or --file PATH")
    at = _now()
    did = hashlib.sha1(f"{dtype}:{what}:{at}".encode()).hexdigest()[:16]
    if commit:
        undo = {"kind": "git_revert", "commit": commit}
    else:
        path = (root / file).resolve()
        backup = base / "undo" / did / path.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        existed = path.is_file()
        if existed:
            shutil.copy2(path, backup)
        undo = {"kind": "restore_file", "path": str(path), "backup": str(backup) if existed else None}
    e = {"schema": SCHEMA, "id": did, "kind": "decided", "at": at, "session": session,
         "host": "cloud" if is_cloud() else "mac", "decision_type": dtype, "level": lv, "words": what[:600],
         "why": why[:600], "undo": undo, "counts_as_sid": False}
    append([e], base)
    return e


def undo(decision_id: str, sid_said: str = "", base: Path | None = None, root: Path = ROOT) -> dict:
    base = base or state_dir()
    entries = read_entries(base=base)
    target = next((e for e in entries if e.get("id") == decision_id and e.get("kind") == "decided"), None)
    if target is None:
        raise ValueError(f"no decided entry {decision_id}")
    if any(e.get("kind") == "undo" and e.get("of") == decision_id for e in entries):
        raise ValueError(f"{decision_id} was already undone")
    u = target["undo"]
    if u["kind"] == "git_revert":
        done = subprocess.run(["git", "revert", "--no-edit", u["commit"]], cwd=root, capture_output=True, text=True)
        if done.returncode:
            raise ValueError(f"git revert failed: {done.stderr.strip()[-300:]}")
    else:
        path = Path(u["path"])
        if u.get("backup"):
            shutil.copy2(u["backup"], path)
        elif path.exists():
            path.unlink()
    e = {"schema": SCHEMA, "id": f"undo-{decision_id}", "kind": "undo", "of": decision_id, "at": _now(),
         "session": "", "host": "cloud" if is_cloud() else "mac", "decision_type": target["decision_type"],
         "words": sid_said[:600], "counts_as_sid": True}
    append([e], base)
    demoted = autonomy.demote(target["decision_type"], "undo", sid_said)
    return {"undone": decision_id, "type": target["decision_type"], "demoted": demoted}


def export(base: Path | None = None) -> int:
    return _append(read_entries(base=base), tracked_dir())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("ingest")
    s.add_argument("transcript", type=Path)
    s.add_argument("--session")
    s = sub.add_parser("show")
    s.add_argument("--date")
    s.add_argument("--kind")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("decided")
    s.add_argument("--type", required=True)
    s.add_argument("--what", required=True)
    s.add_argument("--why", default="")
    s.add_argument("--commit")
    s.add_argument("--file")
    s.add_argument("--session", default=os.environ.get("CLAUDE_SESSION_ID", ""))
    s = sub.add_parser("undo")
    s.add_argument("id")
    s.add_argument("--sid-said", default="")
    sub.add_parser("export")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "ingest":
            print(json.dumps(ingest(a.transcript, a.session)))
        elif a.cmd == "show":
            rows = read_day(a.date) if a.date else read_entries(days=1)
            rows = [r for r in rows if not a.kind or r.get("kind") == a.kind]
            for r in rows:
                if a.json:
                    print(json.dumps(r, ensure_ascii=False))
                else:
                    flag = " FATIGUE?" if r.get("fatigue_suspect") else ""
                    sid = " (not Sid)" if r["kind"] in ("relayed", "block") and not r.get("counts_as_sid") else ""
                    print(f"{r['at'][:16]} {r['kind']:11} {r.get('decision_type') or '-':14}{flag}{sid} "
                          f"{(r.get('words') or '')[:110]}")
        elif a.cmd == "decided":
            print(json.dumps(record_decided(a.type, a.what, commit=a.commit, file=a.file, why=a.why, session=a.session)))
        elif a.cmd == "undo":
            print(json.dumps(undo(a.id, a.sid_said)))
        else:
            print(json.dumps({"exported": export(), "to": str(tracked_dir())}))
    except ValueError as exc:
        print(f"REFUSED: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
