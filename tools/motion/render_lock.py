"""One HyperFrames render at a time across every session on this Mac (stdlib only).

Renders take 2-4 minutes of GPU each; several sessions rendering at once slow each other down and can stall the
laptop. `with render_lock(): ...` waits until no other render holds the lock. The lock is a directory created
atomically with mkdir at <workspace>/.state/render.lock, holding owner.json (pid, who, since). A lock older than
`stale_s` (default 20 min) or whose pid is gone is taken over.

    python3 tools/motion/render_lock.py status
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))

from tools.shared.paths import repo_root
from tools.shared.workspace_layout import is_split_mode, resolve_layout


import contextlib
import json
import os
import sys
import time
from pathlib import Path


def _lock_path() -> Path:
    if is_split_mode():
        return resolve_layout().state_dir / "render.lock"
    return repo_root() / ".state" / "render.lock"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _owner():
    try:
        return json.loads((_lock_path() / "owner.json").read_text())
    except (OSError, ValueError):
        return None


@contextlib.contextmanager
def render_lock(who: str = "", poll_s: float = 5, stale_s: float = 1200, log=print):
    lock = _lock_path()
    lock.parent.mkdir(parents=True, exist_ok=True)
    waited = 0.0
    while True:
        try:
            lock.mkdir()
            break
        except FileExistsError:
            o = _owner() or {}
            age = time.time() - float(o.get("since", time.time()))
            if age > stale_s or (o.get("pid") and not _alive(int(o["pid"]))):
                log(f"render lock: taking over a stale lock from {o.get('who', '?')} ({age:.0f} s old)")
                for f in lock.glob("*"):
                    f.unlink(missing_ok=True)
                lock.rmdir()
                continue
            if waited == 0:
                log(f"render lock: waiting for {o.get('who', 'another render')} ({age:.0f} s in)")
            time.sleep(poll_s)
            waited += poll_s
    (lock / "owner.json").write_text(json.dumps({"pid": os.getpid(), "who": who, "since": time.time()}))
    try:
        yield
    finally:
        (lock / "owner.json").unlink(missing_ok=True)
        try:
            lock.rmdir()
        except OSError:
            pass


if __name__ == "__main__":
    if sys.argv[1:] == ["status"]:
        o = _owner()
        print(json.dumps({"locked": _lock_path().exists(), "owner": o}))
