#!/usr/bin/env python3
"""Build one immutable 24h / 72h (trial reels) / 7d / 28d Performance Checkpoint for a live post, with treg numbers, and validate it.

    build_checkpoint.py --release-id youtube-11ycbNzB-Lg --window 7d
                        [--manual ctr=4.1 --manual impressions=5200 --manual avd_seconds=212 --manual-source studio]
                        [--snapshot pull.json] [--include-paid] [--fixtures DIR] [--registry releases.yaml]
                        [--measured-at ISO] [--out PATH] [--dry-run]

Finds the post's row in releases.yaml and its Release JSON, refuses when the window is not yet due, then takes the
post's numbers from --snapshot (a publish-video pull_post_metrics.py output) or pulls them now through treg (X posts
only at 7d and 28d: X is metered at ~$0.10 per call; a 24h X checkpoint needs --snapshot or --manual). --manual k=v
(named by --manual-source) still adds or overrides numbers by hand; they are kept apart with their own source.

YouTube posts also get, from Sid's own Google OAuth client (youtube_performance.py, issue #45): the full 100-point
audience retention curve (metrics.retention, rows of [elapsed ratio, audienceWatchRatio, relativeRetentionPerformance]),
hold_3s and hold_30s, the script beats on the curve with each beat's loss, the biggest drop named by its beat, and
impressions and CTR from the Reporting API reach job when its reports cover the window. When the retention call fails
the build refuses rather than freeze a checkpoint without it (2026-11-17); --allow-missing-retention overrides.

Writes <workspace>/1-Projects/<VID>/publish/performance/<release_id>@<window>.json (never overwrites; a checkpoint is
immutable) only after validate_checkpoint.py passes on it. Prints the validator's result and the follow-up bank
commands (title, idea, thumbnail) to run once Sid has the CTR/AVD numbers this checkpoint lacks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import checkout_python_env, plugin_root
from typing import Any, Dict, Optional

PLUGIN = plugin_root()
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("yaml")

import yaml  # noqa: E402

from tools.shared.io import now_utc_z, parse_utc  # noqa: E402
from tools.shared.workspace_layout import resolve_layout  # noqa: E402
try:
    from tools.workspace.moved_paths import current
except ImportError:  # clean public export without private archive move history
    def current(path: str | Path, root: Path) -> Path:
        p = Path(path)
        return p if p.is_absolute() else root / p

WINDOWS = {"24h": timedelta(hours=24), "72h": timedelta(hours=72), "7d": timedelta(days=7), "28d": timedelta(days=28)}   # 72h: Instagram Trial Reels only (2026-11-17)
MANUAL_SOURCES = ("studio", "vidiq", "browser", "sid")


def _default_workspace() -> Path:
    return resolve_layout().workspace_root


def _default_registry() -> Path:
    return resolve_layout().releases_path


def __getattr__(name: str):
    if name == "WORKSPACE":
        return _default_workspace()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def fail(message: str, code: int = 1) -> int:
    print(json.dumps({"ok": False, "error": message}))
    return code


def parse_manual(pairs) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for pair in pairs or []:
        key, _, value = pair.partition("=")
        if not key or not value:
            raise ValueError(f"--manual expects key=value, got {pair!r}")
        try:
            out[key] = float(value) if "." in value else int(value)
        except ValueError:
            out[key] = value
    return out


def _workspace_for_registry(reg_resolved: Path) -> Path:
    for parent in reg_resolved.parents[:2]:
        if (parent / "creator.json").is_file():
            return resolve_layout(reg_resolved).workspace_root
    if len(reg_resolved.parents) >= 3:
        return reg_resolved.parents[2]
    return reg_resolved.parent


def _projects_dir(workspace: Path) -> Path:
    if (workspace / "creator.json").is_file():
        return resolve_layout(workspace).projects_dir
    return workspace / "1-Projects"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--window", required=True, choices=sorted(WINDOWS))
    parser.add_argument("--registry", type=Path, default=None)
    parser.add_argument("--snapshot", type=Path, help="pull_post_metrics.py output to read instead of calling treg")
    parser.add_argument("--manual", action="append", help="metric not in treg, e.g. ctr=4.1 (repeatable)")
    parser.add_argument("--manual-source", choices=MANUAL_SOURCES)
    parser.add_argument("--include-paid", action="store_true", help="let the treg pull use paid sources (capped)")
    parser.add_argument("--fixtures", type=Path, help="offline treg fixtures (evals)")
    parser.add_argument("--measured-at", help="override the measurement time (ISO 8601 with zone)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="build and validate, print, write nothing")
    parser.add_argument("--allow-missing-retention", action="store_true",
                        help="YouTube: record even when the retention call fails (the curve is then lost for this window)")
    args = parser.parse_args()

    try:
        manual = parse_manual(args.manual)
    except ValueError as exc:
        return fail(str(exc), 2)
    if manual and not args.manual_source:
        return fail("--manual needs --manual-source (where the numbers came from)", 2)

    if args.registry is None:
        args.registry = _default_registry()
    rows = (yaml.safe_load(args.registry.read_text(encoding="utf-8")) or {}).get("rows") or []
    row = next((r for r in rows if isinstance(r, dict) and r.get("release_id") == args.release_id), None)
    if row is None:
        return fail(f"{args.release_id} is not in {args.registry}")
    reg_resolved = args.registry.resolve()
    workspace = _workspace_for_registry(reg_resolved)
    release_path = current(workspace / str(row.get("release_record") or ""), workspace.parent)
    if not release_path.is_file():
        return fail(f"Release record missing: {row.get('release_record')}")
    release = json.loads(release_path.read_text(encoding="utf-8"))
    posted_at = parse_utc(str(release.get("posted_at") or release.get("published_at")))
    measured_at = args.measured_at or now_utc_z()
    if parse_utc(measured_at) < posted_at + WINDOWS[args.window]:
        due = (posted_at + WINDOWS[args.window]).isoformat()
        return fail(f"{args.window} checkpoint for {args.release_id} is not due until {due}")

    project = current(_projects_dir(workspace) / str(row["vid"]), workspace.parent)
    out = args.out or project / "publish/performance" / f"{args.release_id}@{args.window}.json"
    if out.exists() and not args.dry_run:
        return fail(f"{out} already exists; checkpoints are immutable")

    if args.snapshot:
        snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    else:
        command = [sys.executable, "-m", "tools.analytics.pull_post_metrics", "--registry", str(args.registry), "--release-id", args.release_id]
        if args.include_paid:
            command.append("--include-paid")
        if row.get("platform") == "x" and args.window in ("7d", "28d"):
            command.append("--include-x")  # Sid 2026-10-17: X (~$0.10/call) only at 7d/28d checkpoints
        if args.fixtures:
            command += ["--fixtures", str(args.fixtures)]
        proc = subprocess.run(command, capture_output=True, text=True, check=False, env=checkout_python_env())
        try:
            snapshot = json.loads(proc.stdout)
        except ValueError:
            return fail(f"treg pull failed: {proc.stderr.strip()[-300:] or proc.stdout[-300:]}")
    post = next((r for r in snapshot.get("results", []) if r.get("release_id") == args.release_id), None)
    if post is None and not manual:
        reasons = [s["reason"] for s in snapshot.get("skipped", []) if s.get("release_id") == args.release_id]
        return fail(f"no numbers for {args.release_id}: {'; '.join(reasons) or 'not in snapshot'}")

    metrics: Dict[str, Any] = dict(post["metrics"]) if post else {}
    # Keyed by provider: "treg" for most platforms, "youtube-api" for YouTube (Sid's own OAuth client, issue #45).
    sources: Dict[str, Any] = {post["source"].get("provider") or "treg": post["source"]} if post else {}
    if manual:
        metrics.update(manual)
        sources["manual"] = {"provider": args.manual_source, "fields": sorted(manual), "recorded_at": now_utc_z()}
    live_title = None
    if row.get("platform") == "youtube":
        # Retention curve, beats, holds and reach from Sid's own Google OAuth client (issue #45; treg's YouTube
        # connection broke 2026-10-23). The curve is the 100-point audienceWatchRatio by elapsed ratio.
        from tools.analytics.checkpoints import youtube_performance as ytp
        from tools.posting.platforms.youtube.comment_client import YouTubeError
        video_id = args.release_id.split("-", 1)[1]
        try:
            extra = ytp.checkpoint_metrics(video_id, posted_at.date().isoformat(), measured_at[:10])
        except YouTubeError as exc:
            # A checkpoint is immutable: writing it now would lose this window's curve for good. Refuse (the daily
            # sweep retries inside the grace period) unless the caller accepts a checkpoint without retention.
            if not args.allow_missing_retention:
                return fail(f"YouTube Analytics retention call failed ({str(exc)[:200]}); check `comment_client status` "
                            "(needs yt-analytics.readonly) and rerun, or pass --allow-missing-retention")
            extra = {"metrics": {}, "sources": {"retention_error": str(exc)[:200]}}
        metrics.update({k: v for k, v in extra["metrics"].items() if k not in manual})
        sources.update(extra["sources"])
        live_title = extra.get("title")
    checkpoint = {
        "schema_version": 1,
        "performance_id": f"{args.release_id}@{args.window}",
        "release_id": args.release_id,
        "release_sha256": hashlib.sha256(release_path.read_bytes()).hexdigest(),
        "release_record": row["release_record"],
        "vid": row.get("vid"),
        "platform": row.get("platform"),
        "form": row.get("form"),
        "url": row.get("url"),
        "checkpoint": args.window,
        "posted_at": release.get("posted_at") or release.get("published_at"),
        "measured_at": measured_at,
        # A 24h number read days later is not a 24h number; keep the lag visible to anyone comparing checkpoints.
        "hours_after_window": round((parse_utc(measured_at) - posted_at - WINDOWS[args.window]).total_seconds() / 3600, 1),
        "metrics": metrics,
        "sources": sources,
        # CTR and impressions come from the Reporting API reach job (youtube_performance reach-sync); --manual still wins.
        "missing": [k for k in ("ctr", "impressions", "avd_seconds", "retention") if k not in metrics]
                   if row.get("platform") == "youtube" else [],
        "immutable": True,
    }

    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp) / out.name
        candidate.write_text(json.dumps(checkpoint, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        proc = subprocess.run([sys.executable, "-m", "tools.analytics.checkpoints.validate_checkpoint", str(candidate), "--release", str(release_path),
                               "--registry", str(args.registry)], capture_output=True, text=True, check=False, env=checkout_python_env())
        try:
            verdict = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return fail(f"validator crashed: {proc.stderr.strip()[-300:]}")
        if not verdict.get("valid"):
            print(json.dumps({"ok": False, "validator": verdict, "checkpoint": checkpoint}, indent=2))
            return 1
        if not args.dry_run:
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(candidate), str(out))

    follow_up = []
    title_bank = None
    if row.get("platform") == "youtube" and "ctr" in metrics:
        # Issue #45: the title bank learns which titles get clicked. Only a real run writes it; a dry run or an
        # offline fixture run reports what it would write.
        title_bank = title_bank_checkpoint(workspace, row, args.window, checkpoint, live_title,
                                           write=not (args.dry_run or args.fixtures))
    if row.get("platform") == "youtube" and all(k in metrics for k in ("ctr", "views")):
        follow_up.append("idea_bank.py outcome --views/--ctr/--avd for the video's idea")
    if row.get("form") == "short" and args.window in ("7d", "28d") and metrics.get("views") is not None:
        # Promotion rule (Sid, 2026-10-18): a Short at 3x its platform's Shorts median is a long-form candidate.
        # Only a hint here; weekly_review.py --propose writes it to the idea bank as an agent idea, never a Sid decision.
        try:
            from tools.analytics import weekly_review
            usual = weekly_review.build(parse_utc(measured_at).date())["usual"].get(f"{row.get('platform')} short") or {}
        except Exception:  # the catalog may be missing in a fixture run; the hint just loses its number
            usual = {}
        if usual.get("median") and usual.get("posts", 0) >= weekly_review.MIN_GROUP:
            x = round(metrics["views"] / usual["median"], 2)
            if x >= weekly_review.PROMOTE_X:
                follow_up.append(f"Short at {x}x its usual ({metrics['views']} vs a median of {usual['median']:g} {row.get('platform')} Shorts): "
                                 "long-form candidate; weekly_review.py --propose adds it to the idea bank as an agent idea for Sid")
        else:
            follow_up.append("Short at its 7d/28d check: weekly_review.py lists it as a long-form candidate if it is at 3x its usual")
    print(json.dumps({"ok": True, "written": None if args.dry_run else str(out), "validator": verdict,
                      "hours_after_window": checkpoint["hours_after_window"],
                      "metrics": metrics, "missing": checkpoint["missing"], "title_bank": title_bank,
                      "follow_up": follow_up}, indent=2))
    return 0


TITLE_BANK_WINDOWS = ("24h", "7d", "28d")


def title_bank_checkpoint(workspace: Path, row: dict, window: str, checkpoint: dict, title: Optional[str],
                          write: bool) -> Optional[Dict[str, Any]]:
    """Append this checkpoint's CTR, views and average view share to the title bank's history (once per video,
    window and title). The bank stores CTR and AVD as fractions; the checkpoint stores CTR in percent."""
    m = checkpoint["metrics"]
    if window not in TITLE_BANK_WINDOWS or not row.get("vid") or not title or m.get("ctr") is None:
        return None
    history = (
        resolve_layout(workspace).banks_dir / "title-bank/history.jsonl"
        if (workspace / "creator.json").is_file() or (workspace.parent / "creator.json").is_file()
        else workspace / "4-Resources/title-bank/history.jsonl"
    )
    avd = (round(m["avd_seconds"] / m["duration_s"], 3)
           if m.get("avd_seconds") is not None and m.get("duration_s") else None)
    event = {"event": "checkpoint", "video": row["vid"], "checkpoint": window, "title": title,
             "ctr": round(m["ctr"] / 100, 4), "views": m.get("views"), "avd": avd,
             "impressions": m.get("impressions"),
             "note": f"from {checkpoint['performance_id']} (youtube-api reach report)"}
    if not history.exists():
        return {"written": False, "reason": f"no title bank at {history}", "event": event}
    seen = any(e.get("event") == "checkpoint" and e.get("video") == event["video"]
               and e.get("checkpoint") == window and e.get("title") == title
               for e in (json.loads(l) for l in history.read_text(encoding="utf-8").splitlines() if l.strip()))
    if seen:
        return {"written": False, "reason": "already in the title bank", "event": event}
    if not write:
        return {"written": False, "reason": "dry run or fixture run", "event": event}
    event = {"at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), **event}
    with history.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    return {"written": True, "event": event}


if __name__ == "__main__":
    raise SystemExit(main())
