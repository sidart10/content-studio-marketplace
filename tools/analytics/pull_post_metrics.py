#!/usr/bin/env python3
"""Pull current numbers for live posts in releases.yaml (rows live or unmatched) through treg, one record per post with its provenance.

    pull_post_metrics.py [--platform youtube|instagram|tiktok|x|linkedin ...] [--release-id ID ...]
                         [--include-paid] [--include-x] [--out snapshot.json] [--record]
                         [--fixtures DIR] [--dry-run]

Free by default:
  youtube    Sid's own Google OAuth client, not treg (issue #45, 2026-11-20; treg's YouTube connection broke on
             2026-10-23): Data API videos (views, likes, comments; 50 ids per call, 1 unit of his 10k/day) plus
             Analytics API v2 reports (watch time, average view duration and percentage, subscribers gained, shares
             since the first post), via tools/posting/platforms/youtube/analytics_client.py. YOUTUBE_API_FIXTURES
             replays recorded answers. When the quota is spent, --include-paid falls back to treg.youtube.video.detail
             (views/likes only).
  instagram  your posts (`instagram.user.posts`, matched by shortcode) + per-post `instagram.media.insights`:
             views, reach, saves, shares, likes, comments, total interactions, reels average watch time.
  tiktok     your videos (`tiktok.user.videos`, paged until every wanted id is found): views, likes, comments, shares.
Paid, under lib/treg's caps (the shared monthly cap, $25 since 2026-10-18, in references/treg-budget.json and a daily cap):
  linkedin   with --include-paid: anyapi.linkedin.post per post URL (~$0.0012): reactions and comments only;
             LinkedIn impressions stay with the browser check.
  x          only with --include-x: x.get-posts-by-ids with public_metrics, one call for all posts (treg meters
             ~$0.10). Sid, 2026-10-17: X runs only at the 7d and 28d checkpoints, never in the daily pull, so
             build_checkpoint.py is what passes --include-x.

Prints (and with --out writes) {retrieved_at, results[], skipped[], unrecorded_live[], spend_usd}. Each result has
release_id, vid, platform, form, url, metrics{...} and source{provider: treg, endpoint, call_id, retrieved_at,
cost_usd}; YouTube results add analytics_source. YouTube CTR and impressions come from the Reporting API reach job
(youtube_performance.py reach-sync); build_checkpoint.py adds them and the retention curve. --record saves the pull into the
published-content bank: `releases.py metrics-import` appends one `treg` metrics event per post (counts, the extra numbers
and the call provenance) to 2-Areas/content-creation/history.jsonl, which the releases catalog and the calendar read.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence
import urllib.parse

from tools.posting.platforms.instagram import client as ig_client
from tools.posting.platforms.linkedin.publish import linkedin_headers
from tools.posting.platforms.tiktok.publish import tiktok_request
from tools.posting.platforms.x.client import x_request
from tools.posting.platforms.youtube.analytics_client import analytics_youtube
from tools.posting.shared.context import (
    SUPPORTED_PLATFORMS,
    load_registry_releases,
    open_direct_context,
    resolve_project_dir,
)
from tools.posting.shared.transport import active_transport
from tools.shared.creator_context import ConfigError
from tools.shared.http_safety import HttpSafetyError, http_request
from tools.shared.io import atomic_write_json, now_utc_z, parse_utc
from tools.shared.paths import checkout_python_env, plugin_root
from tools.shared.workspace_layout import resolve_layout

PLATFORMS = ("youtube", "instagram", "tiktok", "x", "linkedin")
_X_BATCH_LIMIT = 100
_PROJECT_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_IG_BASE_METRICS = "views,reach,likes,comments,shares,saved,total_interactions"
_IG_REELS_METRICS = f"{_IG_BASE_METRICS},ig_reels_avg_watch_time"
PAID = {"x", "linkedin"}
CHECKPOINT_ONLY = {"x"}  # Sid 2026-10-17: X only at 7d/28d checkpoints
X_CALL_USD = 0.10
LINKEDIN_POST_USD = 0.0012
YOUTUBE_ROUTED_USD = 0.001
IG_REEL_METRICS = "views,reach,saved,shares,likes,comments,total_interactions,ig_reels_avg_watch_time"
IG_FEED_METRICS = "views,reach,saved,shares,likes,comments,total_interactions"
IG_SHORTCODE = re.compile(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)")


def post_id(row: Dict[str, Any]) -> str:
    return str(row["release_id"]).split("-", 1)[1]


def own_source(endpoint: str) -> Dict[str, Any]:
    """Provenance for a call through the creator's own Google OAuth client (no cost)."""
    return {"provider": "youtube-api", "endpoint": endpoint, "client": "youtube-oauth-direct", "call_id": None,
            "retrieved_at": now_utc_z(), "cost_usd": 0}


def result(row: Dict[str, Any], metrics: Dict[str, Any], source: Dict[str, Any]) -> Dict[str, Any]:
    return {"release_id": row["release_id"], "vid": row.get("vid"), "platform": row["platform"], "form": row.get("form"),
            "url": row.get("url"), "metrics": {k: v for k, v in metrics.items() if v is not None}, "source": source}


class Puller:
    def __init__(self, treg: Any, include_paid: bool, youtube_tool: Optional[str] = None, *, context=None, transport=None):
        if context is not None:
            from tools.analytics.creator_routes import FixtureMetricsTransport, fixture_metrics_binding
            if treg is not None or include_paid or youtube_tool is not None:
                raise ConfigError("selection_conflict", "metrics")
            fixture_metrics_binding(context)
            if type(transport) is not FixtureMetricsTransport:
                raise ConfigError("transport_unavailable", "metrics")
        elif transport is not None:
            raise ConfigError("selection_required", "metrics")
        self.treg, self.include_paid, self.youtube_tool = treg, include_paid, youtube_tool
        self.context, self.transport = context, transport
        self.results: List[Dict[str, Any]] = []
        self.skipped: List[Dict[str, Any]] = []
        self.unrecorded: List[Dict[str, Any]] = []

    def add(self, row, metrics: Dict[str, Any], source: Dict[str, Any], label: str) -> None:
        if all(v is None for v in metrics.values()):
            self.skip([row], f"{label}: response had no counts (call {source.get('call_id')})")
        else:
            self.results.append(result(row, metrics, source))

    def skip(self, rows, reason: str) -> None:
        for row in rows:
            self.skipped.append({"release_id": row["release_id"], "platform": row["platform"], "reason": reason})

    # ---------- YouTube ----------
    def youtube(self, rows) -> None:
        if self.context is not None:
            from tools.analytics.creator_routes import prepare_metrics
            receipts = [prepare_metrics(self.context, row) for row in rows]
            results = [self.transport.read(receipt) for receipt in receipts]
            self.results.extend(results)
            return
        """Counts from Sid's own Google OAuth client (issue #45; treg's YouTube connection broke 2026-10-23)."""
        from tools.shared.treg import TregError, find_number
        from tools.posting.platforms.youtube import analytics_client as yt
        from tools.posting.platforms.youtube.comment_client import YouTubeError
        ids = [post_id(r) for r in rows]
        by_id = {post_id(r): r for r in rows}
        try:
            for n, start in enumerate(range(0, len(ids), 50)):
                body = yt.call(f"videos-stats-{n}", f"{yt.DATA}/videos", {"part": "statistics", "id": ",".join(ids[start:start + 50])})
                for item in body.get("items", []):
                    stats = item.get("statistics", {})
                    row = by_id.pop(item.get("id"), None)
                    if row:
                        self.results.append(result(row, {"views": _int(stats.get("viewCount")), "likes": _int(stats.get("likeCount")),
                                                         "comments": _int(stats.get("commentCount"))}, own_source("youtube/v3/videos")))
        except YouTubeError as exc:
            quota = "quota" in str(exc).lower()
            if not (quota and self.include_paid):
                self.skip(by_id.values(), f"youtube: {'quota exceeded (add --include-paid for the paid fallback)' if quota else exc}")
                return
            for vid_id, row in list(by_id.items()):
                try:
                    res = self.treg.call("treg.youtube.video.detail", method="POST", data={"video_id": vid_id},
                                         cost_usd=YOUTUBE_ROUTED_USD, note=row["release_id"])
                except TregError as inner:
                    self.skip([row], f"youtube paid fallback: {inner}")
                    continue
                # Routed providers differ: counts sit in output or raw.data, sometimes as strings.
                self.add(row, {"views": find_number(res.body, ("views", "view_count", "viewCount")),
                               "likes": find_number(res.body, ("likes", "like_count", "likeCount")),
                               "comments": find_number(res.body, ("comments", "comment_count", "commentCount"))},
                         res.source(), "youtube paid fallback")
            return
        self.skip(by_id.values(), "youtube: video not returned (private, deleted or another channel)")
        self.youtube_analytics(rows)

    def youtube_analytics(self, rows) -> None:
        """Lifetime-to-date watch metrics per video from the YouTube Analytics API (own channel only)."""
        from tools.posting.platforms.youtube import analytics_client as yt
        from tools.posting.platforms.youtube.comment_client import YouTubeError
        found = {r["release_id"]: r for r in self.results if r["platform"] == "youtube"}
        if not found:
            return
        starts = [parse_utc(str(r["posted_at"])) for r in rows if r.get("posted_at")]
        start = min(starts).date().isoformat() if starts else "2020-01-01"
        try:
            by_video = yt.totals([rid.split("-", 1)[1] for rid in found], start, now_utc_z()[:10], key="totals-pull")
        except YouTubeError as exc:
            for record in found.values():
                record["analytics_error"] = str(exc)[:200]
            return
        for vid_id, data in by_video.items():
            record = found.get(f"youtube-{vid_id}")
            if record:
                record["metrics"].update({k: v for k, v in {
                    "watch_time_minutes": data.get("estimatedMinutesWatched"), "avd_seconds": data.get("averageViewDuration"),
                    "avg_view_percentage": data.get("averageViewPercentage"), "subscribers_gained": data.get("subscribersGained"),
                    "shares": data.get("shares")}.items() if v is not None})
                record["analytics_source"] = own_source("youtubeanalytics/v2/reports")

    # ---------- Instagram ----------
    def instagram(self, rows) -> None:
        """Main-page posts through treg (its one Instagram connection); any other page Sid adds later (there is no Hinglish page; 2026-11-27)
        through our own Meta client with that page's own token, so their checkpoints work too."""
        by_account: Dict[str, List[Dict[str, Any]]] = {}
        for row in rows:
            by_account.setdefault(instagram_account_of(row), []).append(row)
        if by_account.get("main"):
            self.instagram_treg(by_account.pop("main"))
        for name, account_rows in by_account.items():
            self.instagram_own(name, account_rows)

    def instagram_own(self, name: str, rows) -> None:
        if getattr(self.treg, "fixture_dir", None) or getattr(self.treg, "fixtures", None):
            self.skip(rows, f"instagram ({name}): own-client pulls don't run on fixtures")
            return
        from tools.posting.platforms.instagram import client as ig
        try:
            ig.use_account(name)
            uid = ig.me()["user_id"]
            listing = ig._req("GET", f"{ig.graph()}/{uid}/media", {
                "limit": "100", "fields": "id,media_type,media_product_type,permalink,timestamp,like_count,comments_count"})
        except ig.IGError as exc:
            self.skip(rows, f"instagram ({name}): {exc}")
            ig.use_account("main")
            return
        media = {}
        for item in listing.get("data", []):
            match = IG_SHORTCODE.search(item.get("permalink") or "")
            if match:
                media[match.group(1)] = item
        for row in rows:
            item = media.get(post_id(row))
            if not item:
                self.skip([row], f"instagram ({name}): post not among the latest 100")
                continue
            metric = IG_REEL_METRICS if item.get("media_product_type") == "REELS" else IG_FEED_METRICS
            try:
                res = ig._req("GET", f"{ig.graph()}/{item['id']}/insights", {"metric": metric})
            except ig.IGError as exc:
                self.skip([row], f"instagram ({name}) insights: {exc}")
                continue
            values = {d["name"]: d["values"][0]["value"] for d in res.get("data", []) if d.get("values")}
            self.results.append(result(row, {
                "views": values.get("views"), "reach": values.get("reach"), "saves": values.get("saved"),
                "shares": values.get("shares"), "likes": values.get("likes", item.get("like_count")),
                "comments": values.get("comments", item.get("comments_count")),
                "interactions": values.get("total_interactions"),
                "avg_watch_time_ms": values.get("ig_reels_avg_watch_time")},
                {"provider": "instagram-api", "endpoint": "ig-media/insights", "client": f"own Meta app ({name} page)",
                 "call_id": None, "retrieved_at": now_utc_z(), "cost_usd": 0}))
        ig.use_account("main")

    def instagram_treg(self, rows) -> None:
        from tools.shared.treg import TregError
        try:
            me = self.treg.call("instagram", "me", query={"fields": "user_id,username"})
            user_id = (me.body or {}).get("user_id")
            posts = self.treg.call("instagram.instagram.user.posts", query={
                "ig_user_id": user_id, "limit": 100,
                "fields": "id,media_type,media_product_type,permalink,timestamp,like_count,comments_count"})
        except TregError as exc:
            self.skip(rows, f"instagram: {exc}")
            return
        media = {}
        for item in (posts.body or {}).get("data", []):
            match = IG_SHORTCODE.search(item.get("permalink") or "")
            if match:
                media[match.group(1)] = item
        wanted = {post_id(r): r for r in rows}
        # Only posts since the registry started tracking this platform count as "live but not recorded".
        since = min((parse_utc(str(r["posted_at"])) for r in rows if r.get("posted_at")), default=None)
        for shortcode, item in media.items():
            stamp = item.get("timestamp")
            newer = since is None or (stamp and parse_utc(stamp.replace("+0000", "+00:00")) >= since)
            if shortcode not in wanted and newer and item.get("media_product_type") in ("REELS", "FEED"):
                self.unrecorded.append({"platform": "instagram", "url": item.get("permalink"), "posted_at": item.get("timestamp")})
        for shortcode, row in wanted.items():
            item = media.get(shortcode)
            if not item:
                self.skip([row], "instagram: post not among the latest 100")
                continue
            metric = IG_REEL_METRICS if item.get("media_product_type") == "REELS" else IG_FEED_METRICS
            try:
                res = self.treg.call("instagram.instagram.media.insights", query={"ig_media_id": item["id"], "metric": metric})
            except TregError as exc:
                self.skip([row], f"instagram insights: {exc}")
                continue
            values = {d["name"]: d["values"][0]["value"] for d in (res.body or {}).get("data", []) if d.get("values")}
            self.results.append(result(row, {
                "views": values.get("views"), "reach": values.get("reach"), "saves": values.get("saved"),
                "shares": values.get("shares"), "likes": values.get("likes", item.get("like_count")),
                "comments": values.get("comments", item.get("comments_count")),
                "interactions": values.get("total_interactions"),
                "avg_watch_time_ms": values.get("ig_reels_avg_watch_time")}, res.source()))

    # ---------- TikTok ----------
    def tiktok(self, rows) -> None:
        from tools.shared.treg import TregError
        wanted = {post_id(r): r for r in rows}
        cursor, pages = None, 0
        try:
            while wanted and pages < 10:
                body = {"max_count": 20}
                if cursor:
                    body["cursor"] = cursor
                res = self.treg.call("tiktok.tiktok.user.videos", data=body, query={
                    "fields": "id,create_time,share_url,view_count,like_count,comment_count,share_count"})
                data = (res.body or {}).get("data") or {}
                for video in data.get("videos") or []:
                    row = wanted.pop(str(video.get("id")), None)
                    if row:
                        self.results.append(result(row, {"views": video.get("view_count"), "likes": video.get("like_count"),
                                                         "comments": video.get("comment_count"), "shares": video.get("share_count")},
                                                   res.source()))
                pages += 1
                if not data.get("has_more"):
                    break
                cursor = data.get("cursor")
        except TregError as exc:
            self.skip(wanted.values(), f"tiktok: {exc}")
            return
        self.skip(wanted.values(), "tiktok: video not found in your recent videos")

    # ---------- X (paid) ----------
    def x(self, rows) -> None:
        from tools.shared.treg import TregError
        by_id = {post_id(r): r for r in rows}
        try:
            res = self.treg.call("x.x.get-posts-by-ids", query={"ids": ",".join(by_id), "tweet.fields": "public_metrics"},
                                 cost_usd=X_CALL_USD, note=f"{len(by_id)} posts")
        except TregError as exc:
            self.skip(rows, f"x: {exc}")
            return
        for post in (res.body or {}).get("data", []):
            row = by_id.pop(str(post.get("id")), None)
            m = post.get("public_metrics") or {}
            if row:
                self.results.append(result(row, {"impressions": m.get("impression_count"), "likes": m.get("like_count"),
                                                 "comments": m.get("reply_count"), "shares": m.get("retweet_count"),
                                                 "quotes": m.get("quote_count"), "bookmarks": m.get("bookmark_count")},
                                           res.source()))
        self.skip(by_id.values(), "x: post not returned")

    # ---------- LinkedIn (paid) ----------
    def linkedin(self, rows) -> None:
        from tools.shared.treg import TregBudgetError, TregError, find_number
        for row in rows:
            try:
                res = self.treg.call("anyapi.linkedin.post", method="POST", data={"url": row["url"]},
                                     cost_usd=LINKEDIN_POST_USD, note=row["release_id"])
            except TregError as exc:
                self.skip([row], f"linkedin: {exc}")
                if isinstance(exc, TregBudgetError):
                    return
                continue
            body = res.body
            self.add(row, {"likes": find_number(body, ("reactions", "num_reactions", "like_count", "likes", "reaction_count")),
                           "comments": find_number(body, ("comments", "num_comments", "comment_count", "comments_count")),
                           "shares": find_number(body, ("reposts", "num_reposts", "share_count", "shares"))},
                     res.source(), "linkedin")


def instagram_account_of(row: Dict[str, Any]) -> str:
    """Use the recorded posting account; language is only a fallback for older rows."""
    from tools.posting.platforms.instagram import client as ig
    account = str(row.get("account") or "").lstrip("@").lower()
    for name, acct in ig.INSTAGRAM_ACCOUNTS.items():
        handle = (acct.get("handle") or os.environ.get(acct.get("handle_env") or "", "")).lstrip("@").lower()
        if account == name or (handle and account == handle):
            return name
    return "main"   # single page for every language


def _int(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _context_main(args, transport) -> int:
    from tools.analytics.creator_routes import fixture_metrics_binding, owned_row, registry_path, snapshot_path
    from tools.shared.paths import engine_root
    from tools.workspace.creator.inspect import inspect_context
    from tools.workspace.creator.schema import load_v2
    from tools.workspace.creator.selection import resolve_selection, select_context
    from tools.workspace.creator.state import validate_write_target

    ctx = select_context(load_v2(resolve_selection(args.creator_config, None)), engine_root=engine_root(),
                         brand_id=args.brand, channel_id=args.channel)
    canonical = registry_path(ctx)
    if (args.registry is not None and args.registry.absolute() != canonical
            or args.platform and (ctx.channel is None or set(args.platform) != {ctx.channel["platform"]})
            or args.include_paid or args.include_x or args.youtube_tool is not None or args.fixtures is not None
            or args.record or args.dry_run
            or args.out is not None and args.out.absolute() != snapshot_path(ctx)):
        raise ConfigError("selection_conflict", "metrics")
    if args.inspect_config:
        print(json.dumps(inspect_context(ctx)))
        return 0
    binding = fixture_metrics_binding(ctx)
    puller = Puller(None, False, None, context=ctx, transport=transport)
    if args.out is not None:
        validate_write_target(ctx, snapshot_path(ctx))
    import yaml
    try:
        registry = yaml.safe_load(validate_write_target(ctx, canonical).read_text("utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        raise ConfigError("registry_unavailable", "registry") from None
    if not isinstance(registry, dict) or not isinstance(registry.get("rows"), list):
        raise ConfigError("invalid_registry", "registry")
    selected = []
    unresolved = 0
    for row in registry["rows"]:
        if not isinstance(row, dict) or row.get("status") not in ("live", "unmatched"):
            continue
        if not owned_row(binding, row):
            unresolved += 1
        elif not args.release_id or row.get("release_id") in args.release_id:
            selected.append(row)
    puller.youtube(selected)
    snapshot = {"results": puller.results, "unresolved_rows": unresolved}
    if args.out is not None:
        atomic_write_json(validate_write_target(ctx, snapshot_path(ctx)), snapshot)
    print(json.dumps(snapshot))
    return 0


def main(argv=None, *, transport=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--platform", action="append", choices=PLATFORMS)
    parser.add_argument("--release-id", action="append")
    parser.add_argument("--include-paid", action="store_true", help="also LinkedIn and the YouTube quota fallback (capped)")
    parser.add_argument("--include-x", action="store_true", help="also X (~$0.10/call): checkpoints only, not the daily pull")
    parser.add_argument("--youtube-tool", default=None)
    parser.add_argument("--out", type=Path, help="also write the snapshot JSON here")
    parser.add_argument("--record", action="store_true", help="record the pull in the releases bank (releases.py metrics-import)")
    parser.add_argument("--fixtures", type=Path, help="offline: read treg responses from this folder (evals)")
    parser.add_argument("--dry-run", action="store_true", help="list the posts and the calls they would need; call nothing")
    parser.add_argument("--creator-config", type=Path)
    parser.add_argument("--brand")
    parser.add_argument("--channel")
    parser.add_argument("--inspect-config", action="store_true")
    args = parser.parse_args(argv)
    if any(value is not None for value in (args.creator_config, args.brand, args.channel, transport)) or args.inspect_config:
        try:
            return _context_main(args, transport)
        except ConfigError as error:
            print(json.dumps({"error": error.code, "field": error.field}))
            return 2

    from tools.shared.venv import reexec_in_workspace_venv
    reexec_in_workspace_venv("yaml", entry=globals())
    import yaml
    from tools.shared.treg import Treg, TregError
    plugin = plugin_root()
    sys.path.insert(0, str(plugin / "scripts"))
    from tools.workspace.sensitive_fields import leaks_secret_value
    if args.registry is None:
        args.registry = resolve_layout().releases_path

    if not args.fixtures and active_transport() == "direct":
        direct_ctx = open_direct_context()
        if args.dry_run:
            rows = load_registry_releases(direct_ctx, registry_path=args.registry)
            rows = [
                r for r in rows
                if r.get("status", "live") in ("live", "unmatched")
                and (not args.platform or r.get("platform") in args.platform)
                and (not args.release_id or r.get("release_id") in args.release_id)
            ]
            print(json.dumps({
                "dry_run": True,
                "transport": "direct",
                "count": len(rows),
                "release_ids": [r["release_id"] for r in rows],
            }, indent=2))
            return 0
        pulled = analytics_pull(
            direct_ctx,
            platforms=tuple(args.platform) if args.platform else None,
            registry_path=args.registry,
            release_ids=tuple(args.release_id) if args.release_id else None,
        )
        if leaks_secret_value(json.dumps(pulled)):
            print(json.dumps({"error": "snapshot contains a credential value; not written"}))
            return 3
        if args.out:
            atomic_write_json(args.out, pulled)
        if args.record and pulled["results"]:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "snapshot.json"
                atomic_write_json(path, pulled)
                proc = subprocess.run(
                    [sys.executable, "-m", "tools.posting.releases", "--registry", str(args.registry), "metrics-import",
                     "--snapshot", str(path)],
                    capture_output=True, text=True, check=False, env=checkout_python_env(),
                )
            try:
                pulled["recorded"] = json.loads(proc.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                pulled["recorded"] = {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-300:]}
        print(json.dumps(pulled, indent=2, sort_keys=True))
        return 0 if pulled["ok"] else 1

    rows = [r for r in (yaml.safe_load(args.registry.read_text(encoding="utf-8")) or {}).get("rows") or []
            if isinstance(r, dict) and r.get("status") in ("live", "unmatched") and r.get("platform") in PLATFORMS]
    if args.platform:
        rows = [r for r in rows if r["platform"] in args.platform]
    if args.release_id:
        rows = [r for r in rows if r["release_id"] in args.release_id]
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(row["platform"], []).append(row)

    if args.dry_run:
        plan = {p: {"posts": [r["release_id"] for r in rs], "paid": p in PAID,
                    "runs": args.include_x if p in CHECKPOINT_ONLY else (p not in PAID or args.include_paid)}
                for p, rs in groups.items()}
        print(json.dumps({"dry_run": True, "plan": plan, "est_paid_usd": round(
            (X_CALL_USD if "x" in groups and args.include_x else 0)
            + (LINKEDIN_POST_USD * len(groups.get("linkedin", [])) if args.include_paid else 0), 4)}, indent=2))
        return 0

    try:
        treg = Treg(fixture_dir=args.fixtures, caller="measure-video-performance:pull_post_metrics")
    except TregError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    puller = Puller(treg, args.include_paid)
    for platform, platform_rows in groups.items():
        if platform in CHECKPOINT_ONLY and not args.include_x:
            puller.skip(platform_rows, f"{platform}: checkpoints only (7d/28d), run with --include-x")
            continue
        if platform in PAID - CHECKPOINT_ONLY and not args.include_paid:
            puller.skip(platform_rows, f"{platform}: paid source, run with --include-paid")
            continue
        getattr(puller, platform)(platform_rows)

    snapshot = {"retrieved_at": now_utc_z(), "results": puller.results, "skipped": puller.skipped,
                "unrecorded_live": puller.unrecorded, "spend_usd": round(treg.spent_this_run, 4)}
    if leaks_secret_value(json.dumps(snapshot)):
        print(json.dumps({"error": "snapshot contains a credential value; not written"}))
        return 3
    if args.out:
        atomic_write_json(args.out, snapshot)
    if args.record and snapshot["results"]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            atomic_write_json(path, snapshot)
            proc = subprocess.run([sys.executable, "-m", "tools.posting.releases", "--registry", str(args.registry), "metrics-import",
                                   "--snapshot", str(path)], capture_output=True, text=True, check=False, env=checkout_python_env())
        try:
            snapshot["recorded"] = json.loads(proc.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            snapshot["recorded"] = {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-300:]}
    print(json.dumps(snapshot, indent=2, sort_keys=True))
    return 0 if puller.results or not rows else 1


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _reported_counts(raw: dict[str, Any], **fields: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name, field in fields.items():
        value = raw.get(field)
        if type(value) is int or (isinstance(value, str) and value.isdecimal()):
            counts[name] = int(value)
    return counts


def _missing_metrics(platform: str, remote_id: str) -> dict[str, Any]:
    return {"ok": False, "platform": platform, "remote_id": str(remote_id), "error": "metrics_unavailable"}


def _parse_ig_insights(raw: dict[str, Any]) -> dict[str, Any]:
    entries = raw.get("data") if isinstance(raw.get("data"), list) else []
    metrics: dict[str, Any] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            continue
        val: Any = None
        values = entry.get("values")
        if isinstance(values, list) and values and isinstance(values[0], dict):
            val = values[0].get("value")
        elif isinstance(entry.get("total_value"), dict):
            val = entry["total_value"].get("value")
        if val is not None:
            metrics[name] = val
    return metrics


def analytics_instagram(ctx: Any, media_id: str, *, http_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Fetch Instagram Graph API v23.0 media insights (with Reel watch time & media count fallbacks)."""
    req_fn = http_fn or http_request
    token = ctx.require_key("IG_ACCESS_TOKEN", "INSTAGRAM_ACCESS_TOKEN", provider_hint="instagram")
    api_base, _ = ig_client.ig_api_base(ctx, token)
    auth_headers = {"Authorization": f"Bearer {token}"}
    quoted_id = urllib.parse.quote(str(media_id))

    media_obj: dict[str, Any] = {}
    try:
        m_resp = req_fn(
            "GET",
            f"{api_base}/{quoted_id}?fields=id,media_type,media_product_type,like_count,comments_count",
            headers=auth_headers,
        )
        parsed = m_resp.json()
        if isinstance(parsed, dict):
            media_obj = parsed
    except HttpSafetyError:
        media_obj = {}

    product_type = str(media_obj.get("media_product_type") or "").upper()
    is_reel = product_type == "REELS" or (not product_type)
    metric_list = _IG_REELS_METRICS if is_reel else _IG_BASE_METRICS

    raw: dict[str, Any] = {}
    insights_err: HttpSafetyError | None = None
    try:
        resp = req_fn("GET", f"{api_base}/{quoted_id}/insights?metric={metric_list}", headers=auth_headers)
        parsed_raw = resp.json()
        raw = parsed_raw if isinstance(parsed_raw, dict) else {}
    except HttpSafetyError as err:
        if err.status_code == 400 and metric_list == _IG_REELS_METRICS:
            try:
                resp = req_fn("GET", f"{api_base}/{quoted_id}/insights?metric={_IG_BASE_METRICS}", headers=auth_headers)
                parsed_raw = resp.json()
                raw = parsed_raw if isinstance(parsed_raw, dict) else {}
            except HttpSafetyError as retry_err:
                insights_err = retry_err
        else:
            insights_err = err

    metrics = _parse_ig_insights(raw)
    fallback_counts = _reported_counts(media_obj, likes="like_count", comments="comments_count")
    for key, val in fallback_counts.items():
        metrics.setdefault(key, val)
    if insights_err is not None and not metrics:
        raise insights_err
    return {
        "ok": True,
        "platform": "instagram",
        "remote_id": str(media_id),
        "media_product_type": product_type or None,
        "metrics": metrics,
        "raw": raw,
    }


def _parse_linkedin_metrics(payload: dict[str, Any]) -> dict[str, int]:
    metrics: dict[str, int] = {}
    elements = payload.get("elements")
    if isinstance(elements, list):
        for el in elements:
            if not isinstance(el, dict):
                continue
            mtype = str(el.get("metricType") or "").lower()
            if mtype and "count" in el:
                metrics[mtype] = _to_int(el.get("count"))
            for src, dst in (
                ("impressionCount", "impressions"),
                ("uniqueImpressionsCount", "unique_impressions"),
                ("reactionCount", "reactions"),
                ("likeCount", "likes"),
                ("commentCount", "comments"),
                ("shareCount", "shares"),
                ("clickCount", "clicks"),
            ):
                if src in el:
                    metrics[dst] = _to_int(el.get(src))
    if isinstance(payload.get("reactionSummaries"), dict):
        metrics["reactions"] = sum(
            _to_int(item.get("count"))
            for item in payload["reactionSummaries"].values()
            if isinstance(item, dict)
        )
    if isinstance(payload.get("commentSummary"), dict):
        metrics["comments"] = _to_int(payload["commentSummary"].get("count"))
    return metrics


def _linkedin_entity_tuple(post_urn: str) -> str:
    urn = str(post_urn).strip()
    encoded_urn = urllib.parse.quote(urn, safe="")
    kind = "ugcPost" if urn.startswith("urn:li:ugcPost:") else "share"
    return f"({kind}:{encoded_urn})"


def analytics_linkedin(ctx: Any, post_urn: str, *, http_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Fetch LinkedIn post analytics via /rest/memberCreatorPostAnalytics with graceful 403 degradation."""
    req_fn = http_fn or http_request
    token = ctx.require_key("LINKEDIN_ACCESS_TOKEN", provider_hint="linkedin")
    li_base = ctx.base_url("linkedin", "https://api.linkedin.com")
    headers = linkedin_headers(ctx, token)
    encoded_urn = urllib.parse.quote(str(post_urn), safe="")
    entity_tuple = _linkedin_entity_tuple(post_urn)

    endpoint_used = "memberCreatorPostAnalytics"
    try:
        resp = req_fn(
            "GET",
            f"{li_base}/rest/memberCreatorPostAnalytics?q=entity&entity={entity_tuple}",
            headers=headers,
        )
    except HttpSafetyError as err:
        if err.status_code not in (403, 404):
            raise
        endpoint_used = "socialMetadata"
        try:
            resp = req_fn("GET", f"{li_base}/rest/socialMetadata/{encoded_urn}", headers=headers)
        except HttpSafetyError as fb_err:
            if fb_err.status_code == 403 or err.status_code == 403:
                return {
                    "ok": True,
                    "platform": "linkedin",
                    "remote_id": str(post_urn),
                    "available": False,
                    "reason": "linkedin_analytics_requires_partner_scope",
                    "endpoint": endpoint_used,
                    "api_version": headers["Linkedin-Version"],
                    "metrics": {},
                    "hint": "LinkedIn restricts post analytics to approved partner apps.",
                }
            raise

    raw = resp.json() if isinstance(resp.json(), dict) else {}
    return {
        "ok": True,
        "platform": "linkedin",
        "remote_id": str(post_urn),
        "available": True,
        "endpoint": endpoint_used,
        "api_version": headers["Linkedin-Version"],
        "metrics": _parse_linkedin_metrics(raw),
        "raw": raw,
    }


def _format_x_tweet_metrics(tweet_id: str, data: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(data, dict):
        return _missing_metrics("x", tweet_id)
    pm = data.get("public_metrics") if isinstance(data.get("public_metrics"), dict) else {}
    metrics = _reported_counts(
        pm,
        impressions="impression_count",
        likes="like_count",
        replies="reply_count",
        retweets="retweet_count",
        quotes="quote_count",
        bookmarks="bookmark_count",
    )
    if not metrics:
        return _missing_metrics("x", tweet_id)
    return {
        "ok": True,
        "platform": "x",
        "remote_id": str(tweet_id),
        "created_at": data.get("created_at"),
        "metrics": metrics,
        "raw": pm,
    }


def analytics_x_batch(
    ctx: Any,
    tweet_ids: Sequence[str],
    *,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, dict[str, Any]]:
    ordered_ids = [str(tid).strip() for tid in tweet_ids if str(tid).strip()]
    results: dict[str, dict[str, Any]] = {}
    for start in range(0, len(ordered_ids), _X_BATCH_LIMIT):
        chunk = ordered_ids[start : start + _X_BATCH_LIMIT]
        resp = x_request(
            ctx,
            "GET",
            "/2/tweets",
            query={"ids": ",".join(chunk), "tweet.fields": "public_metrics,created_at"},
            http_fn=http_fn,
        )
        raw = resp.json() if isinstance(resp.json(), dict) else {}
        items = raw.get("data") if isinstance(raw.get("data"), list) else []
        by_id: dict[str, dict[str, Any]] = {
            str(item["id"]): item
            for item in items
            if isinstance(item, dict) and item.get("id") is not None
        }
        for tid in chunk:
            results[tid] = _format_x_tweet_metrics(tid, by_id.get(tid))
    return results


def analytics_x(
    ctx: Any,
    tweet_id: str | Sequence[str],
    *,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(tweet_id, str):
        batch = analytics_x_batch(ctx, tweet_id, http_fn=http_fn)
        return {"ok": all(item.get("ok") for item in batch.values()), "platform": "x", "results": batch}
    resp = x_request(
        ctx,
        "GET",
        f"/2/tweets/{urllib.parse.quote(str(tweet_id))}",
        query={"tweet.fields": "public_metrics,created_at"},
        http_fn=http_fn,
    )
    raw = resp.json() if isinstance(resp.json(), dict) else {}
    data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    return _format_x_tweet_metrics(str(tweet_id), data)


def analytics_tiktok(ctx: Any, video_id: str, *, http_fn: Callable[..., Any] | None = None) -> dict[str, Any]:
    raw = tiktok_request(
        ctx,
        "POST",
        "/v2/video/query/?fields=id,view_count,like_count,comment_count,share_count",
        json_body={"filters": {"video_ids": [str(video_id)]}},
        http_fn=http_fn,
    )
    videos = ((raw.get("data") or {}).get("videos")) if isinstance(raw.get("data"), dict) else []
    video = videos[0] if isinstance(videos, list) and videos and isinstance(videos[0], dict) else {}
    metrics = _reported_counts(
        video, views="view_count", likes="like_count", comments="comment_count", shares="share_count",
    )
    if not metrics:
        return _missing_metrics("tiktok", video_id)
    return {"ok": True, "platform": "tiktok", "remote_id": str(video_id), "metrics": metrics, "raw": video}


_DIRECT_DISPATCH = {
    "youtube": analytics_youtube,
    "instagram": analytics_instagram,
    "linkedin": analytics_linkedin,
    "x": analytics_x,
    "tiktok": analytics_tiktok,
}


def _resolve_analytics_output_path(ctx: Any, project_id: str | None) -> tuple[str | None, Path]:
    if project_id is None:
        return None, ctx.state_root / "metrics.json"
    ws_root = (getattr(ctx, "workspace_root", None) or ctx.workspace).expanduser().resolve()
    raw = project_id.strip() if isinstance(project_id, str) else ""
    if (
        not raw
        or "\x00" in raw
        or ".." in raw
        or "/" in raw
        or "\\" in raw
        or _WIN_DRIVE_RE.match(raw)
        or not _PROJECT_SLUG_RE.fullmatch(raw)
    ):
        raise HttpSafetyError(
            "invalid_project_path",
            "project",
            hint=f"Invalid project identifier {project_id!r}. Use a valid workspace project slug.",
        )
    try:
        target_dir = resolve_project_dir(ws_root, raw)
    except HttpSafetyError as err:
        raise HttpSafetyError("invalid_project_path", "project", hint=err.hint or str(err)) from None
    resolved_dir = target_dir.resolve()
    resolved_out = (resolved_dir / "analytics" / "metrics.json").resolve()
    if not resolved_dir.is_relative_to(ws_root) or not resolved_out.is_relative_to(ws_root):
        raise HttpSafetyError("invalid_project_path", "project", hint=f"Project path for {raw!r} escapes the workspace root.")
    return raw, resolved_out


def analytics_pull(
    ctx: Any,
    *,
    project_id: str | None = None,
    platforms: tuple[str, ...] | None = None,
    registry_path: Path | None = None,
    release_ids: tuple[str, ...] | None = None,
    http_fn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Pull analytics for recorded releases (batching X tweet IDs) and write unified metrics.json."""
    clean_project_id, out_path = _resolve_analytics_output_path(ctx, project_id)

    allowed_platforms: set[str] | None = None
    if platforms:
        allowed_platforms = set()
        for p in platforms:
            norm = p.strip().lower()
            if norm not in SUPPORTED_PLATFORMS:
                raise HttpSafetyError(
                    "unsupported_platform",
                    "platforms",
                    hint=f"Unsupported platform {p!r}; use one of: {', '.join(SUPPORTED_PLATFORMS)}.",
                )
            allowed_platforms.add(norm)

    wanted_ids = set(release_ids) if release_ids else None
    releases = load_registry_releases(ctx, registry_path=registry_path)
    matched: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for rel in releases:
        plat = str(rel.get("platform") or "").lower()
        rid = str(rel.get("release_id") or f"{plat}-{rel.get('remote_id')}")
        if plat not in _DIRECT_DISPATCH:
            continue
        if rel.get("status") not in (None, "live", "unmatched"):
            if rel.get("status") == "draft" and plat == "tiktok":
                if wanted_ids is None or rid in wanted_ids:
                    skipped.append({"release_id": rid, "platform": plat, "reason": "tiktok inbox_draft has no public metrics"})
            continue
        if plat == "tiktok" and rel.get("visibility") == "inbox_draft":
            if wanted_ids is None or rid in wanted_ids:
                skipped.append({"release_id": rid, "platform": plat, "reason": "tiktok inbox_draft has no public metrics"})
            continue
        if clean_project_id is not None and (rel.get("project_id") or rel.get("vid")) != clean_project_id:
            continue
        if allowed_platforms is not None and plat not in allowed_platforms:
            continue
        if wanted_ids is not None and rid not in wanted_ids:
            continue
        matched.append(rel)

    x_ids = [str(rel["remote_id"]) for rel in matched if str(rel["platform"]).lower() == "x"]
    x_batch_results: dict[str, dict[str, Any]] = {}
    x_batch_error: HttpSafetyError | None = None
    if x_ids:
        try:
            x_batch_results = analytics_x_batch(ctx, x_ids, http_fn=http_fn)
        except HttpSafetyError as err:
            x_batch_error = err

    pulled_at = now_utc_z()
    results: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for rel in matched:
        plat = str(rel["platform"]).lower()
        remote_id = str(rel["remote_id"])
        release_id = str(rel.get("release_id") or f"{plat}-{remote_id}")
        try:
            if plat == "x":
                if x_batch_error is not None:
                    raise x_batch_error
                fetched = x_batch_results.get(remote_id) or _missing_metrics("x", remote_id)
            else:
                fetched = _DIRECT_DISPATCH[plat](ctx, remote_id, http_fn=http_fn)
            if not fetched["ok"]:
                errors.append({
                    "release_id": release_id,
                    "platform": plat,
                    "remote_id": remote_id,
                    "project_id": rel.get("project_id"),
                    "error": fetched,
                })
                skipped.append({"release_id": release_id, "platform": plat, "reason": str(fetched.get("error") or "metrics_unavailable")})
                continue
            entry: dict[str, Any] = {
                "release_id": release_id,
                "vid": rel.get("vid") or rel.get("project_id"),
                "platform": plat,
                "form": rel.get("form"),
                "remote_id": remote_id,
                "project_id": rel.get("project_id") or rel.get("vid"),
                "url": rel.get("url"),
                "title": rel.get("title") or fetched.get("title"),
                "metrics": fetched["metrics"],
                "source": {
                    "provider": f"{plat}-api",
                    "retrieved_at": pulled_at,
                    "cost_usd": 0,
                },
            }
            if fetched.get("available") is False:
                entry["available"] = False
                if fetched.get("reason"):
                    entry["reason"] = fetched["reason"]
            results.append(entry)
        except HttpSafetyError as err:
            errors.append({
                "release_id": release_id,
                "platform": plat,
                "remote_id": remote_id,
                "project_id": rel.get("project_id"),
                "error": err.to_dict(),
            })
            skipped.append({"release_id": release_id, "platform": plat, "reason": err.hint or err.code})

    out_path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "version": 1,
        "retrieved_at": pulled_at,
        "pulled_at": pulled_at,
        "project_id": clean_project_id,
        "count": len(results),
        "results": results,
        "skipped": skipped,
        "errors": errors,
    }
    out_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return {"ok": len(errors) == 0, "output_path": str(out_path), **document}


if __name__ == "__main__":
    raise SystemExit(main())
