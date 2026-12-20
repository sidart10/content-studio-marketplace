#!/usr/bin/env python3
"""List (and optionally record) every 24h / 7d / 28d Performance Checkpoint (plus 72h for Instagram Trial Reels) that is due, across all live posts.

    checkpoints_due.py                         # read-only: what is due, missed, or already recorded
    checkpoints_due.py --run [--snapshot .state/treg/last-pull.json] [--include-paid]

One sweep replaces per-post scheduled tasks (Sid, 2026-10-18: "Why are we setting up a check for individual posts?
That's not healthy."). The daily post check runs it with --run right after daily_refresh.sh, passing that run's treg
pull as --snapshot so checkpoints cost no extra treg calls.

Rules:
- A post qualifies when releases.yaml has it live with a Release record (build_checkpoint.py needs both).
- A window is due when posted_at + window has passed and <VID>/publish/performance/<release_id>@<window>.json does
  not exist yet. Checkpoints are immutable, so a recorded window is never rebuilt.
- A window is measured only inside its grace period (24h: 2 days, 7d: 5 days, 28d: 14 days after it opens). Past that,
  an unrecorded window is reported as missed, never measured days late under the wrong name. Only the latest window
  inside its grace is recorded per post.
- Each checkpoint is built by build_checkpoint.py, which validates it; a failure is reported and the sweep goes on.
- An upload seen on the platform but not tied to a video yet (status unmatched, e.g. from a YouTube upload event,
  tools.posting.platform_events, #44) is listed as "waiting for a match" while its windows can still be measured, so
  its clock is visible from the publish time; once match_posts or the daily check ties it, its windows are due as usual.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import checkout_python_env
from tools.shared.venv import reexec_in_workspace_venv

reexec_in_workspace_venv("yaml")

from tools.analytics.checkpoints.build_checkpoint import WINDOWS, parse_utc  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402
try:
    from tools.workspace.moved_paths import current
except ImportError:  # clean public export without private archive move history
    def current(path: str | Path, root: Path) -> Path:
        p = Path(path)
        return p if p.is_absolute() else root / p

ORDER = ["24h", "7d", "28d"]
# Instagram Trial Reels also get a 72h checkpoint, the age a trial is judged at (Sid 2026-11-17: grab each trial
# reel's numbers and keep them; tools.analytics.checkpoints.trial_hooks reads the same age for hook tests).
TRIAL_ORDER = ["24h", "72h", "7d", "28d"]
GRACE = {"24h": timedelta(days=2), "72h": timedelta(days=2), "7d": timedelta(days=5), "28d": timedelta(days=14)}


def windows_for(row: dict) -> list:
    return TRIAL_ORDER if row.get("platform") == "instagram" and row.get("format") == "trial-reel" else ORDER


def load_rows(registry: Path) -> list:
    import yaml
    return (yaml.safe_load(registry.read_text(encoding="utf-8")) or {}).get("rows") or []


def unmatched_window(row: dict, now: datetime) -> dict | None:
    """An unmatched live post whose last window is still measurable: its clock runs, it only needs its video."""
    try:
        posted_at = parse_utc(str(row.get("posted_at")))
    except (TypeError, ValueError):
        return None
    wins = windows_for(row)
    if now > posted_at + WINDOWS[wins[-1]] + GRACE[wins[-1]]:
        return None
    opened = [w for w in wins if posted_at + WINDOWS[w] <= now]
    upcoming = next((w for w in wins if posted_at + WINDOWS[w] > now), None)
    return {"release_id": row.get("release_id"), "vid": row.get("vid"), "platform": row.get("platform"), "window": None,
            "missed": [], "waiting": "upload seen, not tied to a video yet", "posted_at": row.get("posted_at"),
            "opened": opened, "next_window": upcoming,
            "next_at": (posted_at + WINDOWS[upcoming]).isoformat() if upcoming else None}


def plan(rows: list, workspace: Path, now: datetime) -> list:
    out = []
    for row in rows:
        if isinstance(row, dict) and row.get("status") == "unmatched":
            waiting = unmatched_window(row, now)
            if waiting:
                out.append(waiting)
            continue
        if not isinstance(row, dict) or row.get("status") != "live":
            continue
        item = {"release_id": row.get("release_id"), "vid": row.get("vid"),
                "platform": row.get("platform"), "window": None, "missed": []}
        record = current(workspace / str(row.get("release_record") or ""), workspace.parent)
        if not row.get("release_record") or not record.is_file():
            out.append({**item, "blocked": "missing release receipt", "release_record": row.get("release_record")})
            continue
        try:
            release = json.loads(record.read_text(encoding="utf-8"))
            if not isinstance(release, dict) or release.get("release_id") != row.get("release_id"):
                raise ValueError("receipt identity does not match registry")
            posted = release.get("posted_at") or release.get("published_at") or row.get("posted_at")
            if not posted:
                raise ValueError("missing publication time")
            posted_at = parse_utc(str(posted))
        except (OSError, ValueError, TypeError) as exc:
            out.append({**item, "blocked": f"invalid release receipt: {exc}"})
            continue
        project = current(_projects_dir(workspace) / str(row.get("vid")), workspace.parent)
        perf = project / "publish/performance"
        open_ = [w for w in windows_for(row) if posted_at + WINDOWS[w] <= now and not (perf / f"{row['release_id']}@{w}.json").exists()]
        live = [w for w in open_ if now <= posted_at + WINDOWS[w] + GRACE[w]]
        missed = [w for w in open_ if w not in live[-1:]]
        if not live and not missed:
            continue
        out.append({"release_id": row["release_id"], "vid": row.get("vid"), "platform": row.get("platform"),
                    "window": live[-1] if live else None, "missed": missed})
    return out


def _projects_dir(workspace: Path) -> Path:
    if (workspace / "creator.json").is_file():
        return resolve_layout(workspace).projects_dir
    return workspace / "1-Projects"


def _workspace_for_registry(reg_resolved: Path) -> Path:
    for parent in reg_resolved.parents[:2]:
        if (parent / "creator.json").is_file():
            return resolve_layout(reg_resolved).workspace_root
    if len(reg_resolved.parents) >= 3:
        return reg_resolved.parents[2]
    return reg_resolved.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", type=Path, default=None)
    ap.add_argument("--run", action="store_true", help="record each due checkpoint with build_checkpoint.py")
    ap.add_argument("--snapshot", type=Path, help="pull_post_metrics.py output to reuse (no extra treg calls)")
    ap.add_argument("--include-paid", action="store_true")
    ap.add_argument("--now", help="ISO time to plan against (tests)")
    a = ap.parse_args()
    if a.registry is None:
        a.registry = resolve_layout().releases_path
    now = parse_utc(a.now) if a.now else datetime.now(timezone.utc)
    reg_resolved = a.registry.resolve()
    workspace = _workspace_for_registry(reg_resolved)
    todo = plan(load_rows(a.registry), workspace, now)
    results = []
    for item in todo:
        if item.get("blocked"):
            results.append({**item, "result": "blocked"})
            continue
        if item.get("waiting"):
            results.append({**item, "result": "waiting for a match"})
            continue
        if item["window"] is None:
            results.append({**item, "result": "missed only"})
            continue
        if not a.run:
            results.append({**item, "result": "due"})
            continue
        cmd = [sys.executable, "-m", "tools.analytics.checkpoints.build_checkpoint", "--release-id", item["release_id"],
               "--window", item["window"], "--registry", str(a.registry)]
        if a.snapshot and a.snapshot.is_file():
            cmd += ["--snapshot", str(a.snapshot)]
        if a.include_paid:
            cmd.append("--include-paid")
        proc = subprocess.run(cmd, capture_output=True, text=True, env=checkout_python_env())
        tail = (proc.stdout.strip().splitlines() or proc.stderr.strip().splitlines() or [""])[-1]
        results.append({**item, "result": "recorded" if proc.returncode == 0 else "failed", "detail": tail[:300]})
    ok = all(r["result"] not in {"failed", "blocked"} for r in results)
    print(json.dumps({"ok": ok, "now": now.isoformat(),
                      "count": len(results), "checkpoints": results}, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
