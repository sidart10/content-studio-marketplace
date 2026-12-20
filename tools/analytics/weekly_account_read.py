#!/usr/bin/env python3
"""The weekly review's browser half (#38): account numbers only a signed-in browser shows, read by the Mac.

The weekly performance review runs in the cloud (studio-plugin/routines/weekly-performance-review.md) with the Mac
asleep. Most of the account funnel is free API reads there (Instagram insights through treg, YouTube Analytics through
Sid's own client). What only the platforms' own analytics pages show (LinkedIn followers and profile views, X profile
visits and follows, TikTok Studio profile views) goes to the Mac as one `browser-read` job in the Mac job queue
(tools.workspace.mac_jobs, runbook `weekly-account-read`). The desktop `mac-jobs` routine reads it whenever the Mac is
awake; the next Sunday's cloud run writes what it saw into the records and the review. So each review shows the
browser numbers from the latest finished read, with its read date, never numbers it guessed.

    W=tools/workspace/with-secrets.sh; A="python3 -m tools.analytics.weekly_account_read"
    $A plan --date 2026-11-29                 # the plan the Mac follows (stdout)
    $W $A queue --date 2026-11-29 [--dry-run] # cloud: queue this week's read (the same week twice is one job)
    $A validate FILE                          # Mac: check an output before `mac_jobs complete`
    $W $A apply [--dry-run]                   # cloud: write finished reads to performance-reviews/account-reads/,
                                              # mark them applied, print the review's markdown lines
    $A --self-test

Output (one JSON object, `schema: 1`):

    {"schema": 1, "runbook": "weekly-account-read", "date": "2026-11-29", "read_at": "2026-11-30T16:20:00Z",
     "platforms": {"linkedin": {"status": "read", "url": "https://www.linkedin.com/analytics/creator/audience/",
                                "numbers": {"followers": 1234, "profile_views_90d": 210}}, ...}}

`status` is `read`, `wall` (a sign-in or checkpoint page: never signed in past it) or `not_read`. A number the page
didn't show is left out (missing), never 0. Only each platform's own domain is accepted. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

ROOT = Path(__file__).resolve().parents[2]
RUNBOOK = "weekly-account-read"
OUT_DIR = ROOT / "workspace/4-Resources/performance-reviews/account-reads"
STATUSES = {"read", "wall", "not_read"}
# What the Mac reads on each platform's own analytics page, read only. Fields are what the page shows; a field the
# page doesn't show is left out.
PLAN = {
    "linkedin": {"domains": ["linkedin.com"],
                 "pages": ["https://www.linkedin.com/analytics/creator/audience/",
                           "https://www.linkedin.com/analytics/creator/content/",
                           "https://www.linkedin.com/me/profile-views/"],
                 "numbers": ["followers", "new_followers_7d", "impressions_7d", "members_reached_7d",
                             "profile_views_90d"]},
    "x": {"domains": ["x.com", "twitter.com"],
          "pages": ["https://x.com/i/account_analytics"],
          "numbers": ["followers", "impressions_28d", "engagements_28d", "profile_visits_28d", "new_follows_28d"]},
    "tiktok": {"domains": ["tiktok.com"],
               "pages": ["https://www.tiktok.com/tiktokstudio/analytics"],
               "numbers": ["followers", "video_views_7d", "profile_views_7d", "net_followers_7d"]},
}
LABELS = {"linkedin": "LinkedIn", "x": "X", "tiktok": "TikTok"}
# Signed changes may be negative; every other number is a count.
SIGNED = re.compile(r"^(net_|new_followers|follower_change)")


def plan(date: str) -> dict:
    return {"schema": 1, "runbook": RUNBOOK, "date": date,
            "rules": "Read only, in the in-app browser. Never sign in, type, follow, click a compose or settings "
                     "control, or accept terms. At a wall, record status wall and go on. A number the page doesn't "
                     "show is left out, never 0.",
            "platforms": {p: {"pages": v["pages"], "numbers": v["numbers"]} for p, v in PLAN.items()}}


def _own_domain(platform: str, url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return urlparse(url).scheme == "https" and any(host == d or host.endswith("." + d) for d in PLAN[platform]["domains"])


def validate(out: dict) -> list[str]:
    """Problems with a Mac output; an empty list means it can be applied."""
    errs = []
    if not isinstance(out, dict) or out.get("schema") != 1 or out.get("runbook") != RUNBOOK:
        return ["not a weekly-account-read output (schema 1)"]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(out.get("date") or "")):
        errs.append("date must be YYYY-MM-DD")
    plats = out.get("platforms")
    if not isinstance(plats, dict) or not plats:
        return errs + ["platforms is empty"]
    for p, v in plats.items():
        if p not in PLAN:
            errs.append(f"{p}: not a platform this read covers")
            continue
        if not isinstance(v, dict) or v.get("status") not in STATUSES:
            errs.append(f"{p}: status must be one of {sorted(STATUSES)}")
            continue
        url = v.get("url")
        if url is not None and not _own_domain(p, str(url)):
            errs.append(f"{p}: url {url!r} is not on {p}'s own domain")
        nums = v.get("numbers") or {}
        if not isinstance(nums, dict):
            errs.append(f"{p}: numbers must be an object")
            continue
        if v["status"] != "read" and nums:
            errs.append(f"{p}: numbers given with status {v['status']}")
        for k, n in nums.items():
            if k not in PLAN[p]["numbers"]:
                errs.append(f"{p}: {k} is not a number this read takes")
            elif not isinstance(n, int) or isinstance(n, bool) or (n < 0 and not SIGNED.match(k)):
                errs.append(f"{p}: {k} must be a whole number{'' if SIGNED.match(k) else ' of 0 or more'}")
        if len(json.dumps(v.get("note", ""))) > 400:
            errs.append(f"{p}: note is over 400 characters")
    return errs


def markdown(out: dict) -> list[str]:
    """The review's lines for one read: each platform's numbers as seen, a missing number left out."""
    lines = []
    for p, v in out["platforms"].items():
        name = LABELS.get(p, p)
        if v["status"] != "read":
            lines.append(f"- {name} (browser, read {out['date']}): not read ({v['status']})")
            continue
        nums = v.get("numbers") or {}
        shown = ", ".join(f"{k.replace('_', ' ')} {n:,}" for k, n in nums.items()) or "no numbers shown"
        missing = [k for k in PLAN[p]["numbers"] if k not in nums]
        lines.append(f"- {name} (browser, read {out['date']}): {shown}"
                     + (f"; missing: {', '.join(m.replace('_', ' ') for m in missing)}" if missing else ""))
    return lines


def queue(date: str, store=None, dry_run: bool = False, mirror_dir: Path | None = None) -> dict:
    try:
        from tools.workspace import mac_jobs
    except (ImportError, ModuleNotFoundError) as exc:
        raise RuntimeError("mac_jobs is not installed in this export") from exc
    params = {"date": date, "payload": plan(date)}
    if dry_run:
        jid = mac_jobs.job_id_for("browser-read", RUNBOOK, None, params, [])
        return {"ok": True, "dry_run": True, "job_id": jid, "would_queue": params}
    store = store or mac_jobs.StudioStore()
    kw = {"mirror_dir": mirror_dir} if mirror_dir else {}
    job, created = mac_jobs.enqueue(store, "browser-read", RUNBOOK, params, **kw)
    return {"ok": True, "job_id": job["job_id"], "created": created, "status": job.get("status")}


def apply(store=None, out_dir: Path = OUT_DIR, dry_run: bool = False, mirror_dir: Path | None = None) -> dict:
    try:
        from tools.workspace import mac_jobs
    except (ImportError, ModuleNotFoundError) as exc:
        raise RuntimeError("mac_jobs is not installed in this export") from exc
    store = store or mac_jobs.StudioStore()
    kw = {"mirror_dir": mirror_dir} if mirror_dir else {}
    done, lines = [], []
    for row in mac_jobs.outputs(store, RUNBOOK, unapplied=True, **kw):
        job, out = row["job"], row["output"]
        errs = [] if row["sha256_ok"] else ["output hash does not match"]
        errs += validate(out) if not errs else []
        if errs:
            done.append({"job_id": job["job_id"], "ok": False, "errors": errs[:10]})
            continue
        path = out_dir / f"{out['date']}.json"
        if not dry_run:
            out_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({**out, "job_id": job["job_id"]}, indent=1, ensure_ascii=False) + "\n",
                            encoding="utf-8")
            mac_jobs.mark_applied(store, job["job_id"], f"written to {path.name}", **kw)
        lines += markdown(out)
        done.append({"job_id": job["job_id"], "ok": True, "date": out["date"],
                     "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)})
    if not done:
        latest = sorted(out_dir.glob("*.json"))[-1:] if out_dir.is_dir() else []
        if latest:
            lines = markdown(json.loads(latest[0].read_text(encoding="utf-8")))
            lines = [ln + " (no newer read)" for ln in lines]
    return {"ok": all(d["ok"] for d in done), "dry_run": dry_run, "jobs": done, "markdown": lines,
            "waiting": mac_jobs.waiting(store)}


def self_test() -> int:
    good = {"schema": 1, "runbook": RUNBOOK, "date": "2026-11-29", "read_at": "2026-11-30T16:20:00Z",
            "platforms": {"linkedin": {"status": "read", "url": "https://www.linkedin.com/analytics/creator/audience/",
                                       "numbers": {"followers": 1234, "new_followers_7d": -2}},
                          "x": {"status": "wall", "url": "https://x.com/i/flow/login"},
                          "tiktok": {"status": "read", "numbers": {"profile_views_7d": 40}}}}
    checks = [
        ("a good output passes", validate(good) == []),
        ("an off-domain url fails", validate({**good, "platforms": {"x": {"status": "read",
                                              "url": "https://x.com.evil.example/a", "numbers": {}}}}) != []),
        ("a negative count fails", validate({**good, "platforms": {"tiktok": {"status": "read",
                                             "numbers": {"followers": -1}}}}) != []),
        ("an unknown field fails", validate({**good, "platforms": {"tiktok": {"status": "read",
                                             "numbers": {"likes": 1}}}}) != []),
        ("numbers behind a wall fail", validate({**good, "platforms": {"x": {"status": "wall",
                                                 "numbers": {"followers": 1}}}}) != []),
        ("missing numbers are listed, never 0", "missing: impressions 7d" in markdown(good)[0]
         and " 0" not in markdown(good)[0]),
        ("a wall is reported as not read", "not read (wall)" in markdown(good)[1]),
        ("the plan covers three platforms read only", set(plan("2026-11-29")["platforms"]) == set(PLAN)),
    ]
    failed = [n for n, ok in checks if not ok]
    print(json.dumps({"ok": not failed, "passed": len(checks) - len(failed), "failed": failed}))
    return 0 if not failed else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    s = sp.add_parser("plan"); s.add_argument("--date", required=True)
    s = sp.add_parser("queue"); s.add_argument("--date", required=True); s.add_argument("--dry-run", action="store_true")
    s = sp.add_parser("validate"); s.add_argument("file", type=Path)
    s = sp.add_parser("apply"); s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.cmd == "plan":
        print(json.dumps(plan(a.date), indent=1))
        return 0
    if a.cmd == "validate":
        errs = validate(json.loads(a.file.read_text(encoding="utf-8")))
        print(json.dumps({"ok": not errs, "errors": errs}))
        return 0 if not errs else 1
    if a.cmd in ("queue", "apply"):
        try:
            out = queue(a.date, dry_run=a.dry_run) if a.cmd == "queue" else apply(dry_run=a.dry_run)
        except Exception as e:  # noqa: BLE001 - a missing Studio key or an unreachable Studio is reported, not raised
            out = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
        print(json.dumps(out, ensure_ascii=False))
        return 0 if out.get("ok") else 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
