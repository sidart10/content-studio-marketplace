#!/usr/bin/env python3
"""Score a live X Article against the study it was written from: bookmarks per 1,000 views first, then bookmarks per
like and views per follower.

    article_scorecard.py POST_ID [--followers 540] [--write]
    article_scorecard.py --self-test

Reads the Article's Performance Checkpoints (24h / 7d / 28d, recorded by the daily sweep, checkpoints_due.py) from
<project>/publish/performance/<release_id>@<window>.json, finds the release through releases.yaml (its draft path
names the post), and compares each window with the medians in x-article-guide.md and x-article.md:
setup guides 3.1 bookmarks per like and 19.9 views per follower, how-to titles without code 2.5 and 8.0, essays 1.8
and 3.5, small accounts' Articles 0.30 views per follower. Followers aren't in a checkpoint: the count the daily
check recorded at or before posting (releases.py followers) is used unless --followers is given. --write stores the scorecard in post.yaml (`scorecard`), so the weekly review and the next
guide update read Sid's own numbers next to the study's. Judge by bookmarks and follows at Sid's size, not views.

Bookmarks per 1,000 views (added 2026-10-22) is read first: it says whether the people who saw it wanted to keep it,
whatever X did with the reach. The 160 AI-topic breakout Articles in the study (100+ likes) sit at a median of about 6
for every type (setup guide 6.05, how-to without code 6.61, other with code 5.58, essay 6.20). The @N01ennn field guide
("Turn Opus 5.5 Into a Studio", 823k views at 8.4k followers) had only 1.79: its 1,476 bookmarks came from reach (a hot
model in the title, a launch wave), not from an unusual save rate. One example, listed as such.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import plugin_root

HERE = Path(__file__).resolve().parent
PLUGIN = plugin_root()
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("yaml")
import yaml  # noqa: E402

from tools.shared.workspace_layout import resolve_layout


def _history_path() -> Path:
    return resolve_layout().releases_path.parent / "history.jsonl"


def __getattr__(name: str):
    layout = resolve_layout()
    if name == "ROOT":
        return layout.workspace_root
    if name == "WS":
        return layout.workspace_root
    if name == "POSTS":
        name_dir = "standalone-posts" if layout.mode == "split" else "PROJ-2026-10-standalone-posts"
        return layout.projects_dir / name_dir / "posts"
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
BENCH = {"setup guide": (3.1, 19.9), "how-to, no code": (2.5, 8.0), "essay": (1.8, 3.5)}
SMALL_ACCOUNT_VPF = 0.30
BPKV_BREAKOUT = 6.0          # bookmarks per 1,000 views, median of 160 AI-topic breakout Articles (all types ~5.6-6.6)
FIELD_GUIDE_EXAMPLE = {"bookmarks_per_1k_views": 1.79, "bookmarks_per_like": 2.7, "views_per_follower": 98.3,
                       "source": "@N01ennn 2026-10-07, one example"}


def x_followers(before: str | None = None) -> int | None:
    """Sid's X follower count from the daily check's records (releases history), the last one at or before `before`."""
    hist = _history_path()
    best = None
    if hist.is_file():
        for line in hist.open(encoding="utf-8"):
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("event") == "followers" and e.get("platform") == "x" and (not before or e.get("measured_at", "") <= before):
                best = e.get("count")
    return best


def releases_for(post_id: str) -> list[dict]:
    reg = resolve_layout().releases_path
    if not reg.is_file():
        return []
    rows = (yaml.safe_load(reg.read_text(encoding="utf-8")) or {}).get("rows") or []
    return [r for r in rows if post_id.lower() in str(r.get("draft") or "").lower() and r.get("status") == "live"]


def score(metrics: dict, followers: int | None) -> dict:
    likes, books = metrics.get("likes") or 0, metrics.get("bookmarks")
    views = metrics.get("impressions") or metrics.get("views")
    out = {"likes": likes, "bookmarks": books, "views": views,
           "bookmarks_per_1k_views": round(books / views * 1000, 2) if books is not None and views else None,
           "bookmarks_per_like": round(books / likes, 2) if books is not None and likes else None,
           "views_per_follower": round(views / followers, 2) if views and followers else None}
    bpl, vpf = out["bookmarks_per_like"], out["views_per_follower"]
    out["vs_study"] = {k: {"bookmarks_per_like": f"{bpl} vs {b}" if bpl is not None else None,
                           "views_per_follower": f"{vpf} vs {v}" if vpf is not None else None} for k, (b, v) in BENCH.items()}
    if out["bookmarks_per_1k_views"] is not None:
        out["save_rate"] = f"{out['bookmarks_per_1k_views']} vs {BPKV_BREAKOUT} bookmarks per 1,000 views (breakout median)"
    out["vs_field_guide_example"] = FIELD_GUIDE_EXAMPLE
    if vpf is not None:
        out["vs_small_accounts"] = f"{vpf} vs {SMALL_ACCOUNT_VPF} views per follower (accounts under 5k)"
    return out


def scorecard(post_id: str, followers: int | None) -> dict:
    card = {}
    for r in releases_for(post_id):
        perf = resolve_layout().projects_dir / str(r["vid"]) / "publish/performance"
        for w in ("24h", "7d", "28d"):
            f = perf / f"{r['release_id']}@{w}.json"
            if f.is_file():
                cp = json.loads(f.read_text(encoding="utf-8"))
                card[f"{r['release_id']}@{w}"] = {"measured_at": cp.get("measured_at"), **score(cp.get("metrics") or {}, followers)}
    return card


def self_test() -> int:
    s = score({"likes": 10, "bookmarks": 31, "impressions": 1990}, 100)
    checks = {"bookmarks per like": s["bookmarks_per_like"] == 3.1, "views per follower": s["views_per_follower"] == 19.9,
              "bookmarks per 1k views first": list(s)[3] == "bookmarks_per_1k_views" and s["bookmarks_per_1k_views"] == 15.58,
              "no views, no save rate": score({"likes": 2, "bookmarks": 1}, 10)["bookmarks_per_1k_views"] is None,
              "no followers, no vpf": score({"likes": 2, "bookmarks": 1}, None)["views_per_follower"] is None,
              "zero likes safe": score({"likes": 0, "bookmarks": 3}, 10)["bookmarks_per_like"] is None,
              "release lookup runs": isinstance(releases_for("POST-none"), list)}
    print(json.dumps({"ok": all(checks.values()), "checks": checks}, indent=1))
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("post", nargs="?")
    ap.add_argument("--followers", type=int)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.post:
        ap.error("POST_ID is required")
    rels = releases_for(a.post)
    if a.followers is None and rels:                 # the count the daily check recorded at or before posting
        a.followers = x_followers(str(rels[0].get("posted_at") or "")) or x_followers()
    card = scorecard(a.post, a.followers)
    report = {"post": a.post, "releases": [r["release_id"] for r in rels], "followers": a.followers, "scorecard": card,
              "note": None if card else "no checkpoint recorded yet (the daily sweep records 24h, 7d and 28d)"}
    if a.write and card:
        layout = resolve_layout()
        name_dir = "standalone-posts" if layout.mode == "split" else "PROJ-2026-10-standalone-posts"
        p = layout.projects_dir / name_dir / "posts" / a.post / "post.yaml"
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        data["scorecard"] = {"followers": a.followers, **card}
        p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8")
        report["written"] = str(p)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
