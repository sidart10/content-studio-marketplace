"""Read-only YouTube numbers through the creator's own Google OAuth client.

Same client and refresh token as comment_client; the login must carry yt-analytics.readonly
(`comment_client status` lists missing scopes).

- Data API v3: video details (title, duration, publish time, counts) and the channel's recent uploads.
- YouTube Analytics API v2: the 100-point retention curve (audienceWatchRatio and relativeRetentionPerformance by
  elapsedVideoTimeRatio) and per-video totals (views, watch time, average view duration and percentage).
- YouTube Reporting API v1: bulk daily reports. Impressions and click-through rate live only here (the Analytics API
  has neither). A report only exists once a reporting job is made; creating one is the creator's call.

Every call goes through one seam so fixtures can replay recorded answers: set YOUTUBE_API_FIXTURES=<dir> to read
<dir>/<key>.json (or .csv) instead of the network, or YOUTUBE_API_RECORD=<dir> to save each live answer under its key.
Keys: video-<id>, channel, channel-funnel-<start>-<end>, uploads-<page>, videos-<n>, retention-<id>, totals-<n>, report-types, jobs, reports-<job>,
report-<report id>.csv, create-job.

    python3 -m tools.posting.platforms.youtube.analytics_client retention <video id>
    python3 -m tools.posting.platforms.youtube.analytics_client channel-funnel --days 28 [--end D]
    python3 -m tools.posting.platforms.youtube.analytics_client report-types
    python3 -m tools.posting.platforms.youtube.analytics_client jobs

Quota: Analytics and Reporting calls don't draw on the Data API's 10,000 units; a videos.list is 1 unit.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

from tools.posting.platforms.youtube import comment_client as auth
from tools.posting.platforms.youtube.comment_client import YouTubeError

DATA = "https://www.googleapis.com/youtube/v3"
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
REPORTING = "https://youtubereporting.googleapis.com/v1"
RETENTION_METRICS = "audienceWatchRatio,relativeRetentionPerformance"
TOTAL_METRICS = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,shares,likes,comments"


def _key_path(base: str, key: str) -> Path:
    name = key if key.endswith(".csv") else f"{key}.json"
    return Path(base) / re.sub(r"[^A-Za-z0-9_.=-]", "_", name)


def call(key: str, url: str, query: dict | None = None, raw: bool = False):
    """One API answer, from fixtures when YOUTUBE_API_FIXTURES is set, else live (saved when YOUTUBE_API_RECORD is)."""
    fixtures = os.environ.get("YOUTUBE_API_FIXTURES")
    if fixtures:
        path = _key_path(fixtures, key)
        if not path.is_file():
            raise YouTubeError(f"fixture missing: {path.name}")
        text = path.read_text(encoding="utf-8")
        body = text if raw else json.loads(text)
        if isinstance(body, dict) and "error" in body and not raw:
            raise YouTubeError(f"GET {key} HTTP {body['error'].get('code')}: {body['error'].get('message')}")
        return body
    body = auth.fetch(url, query, raw=raw)
    if raw:
        body = body.decode("utf-8")
    record = os.environ.get("YOUTUBE_API_RECORD")
    if record:
        path = _key_path(record, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body if raw else json.dumps(body, indent=2) + "\n", encoding="utf-8")
    return body


def _post(key: str, url: str, payload: dict) -> dict:
    if os.environ.get("YOUTUBE_API_FIXTURES"):
        return call(key, url)
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {auth.access_token()}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise YouTubeError(f"POST {url.split('googleapis.com/')[-1]} HTTP {e.code}: "
                           f"{e.read().decode('utf-8', 'replace')[:300]}") from None


def iso_seconds(duration: str) -> float:
    """ISO 8601 duration (PT1M53S) to seconds."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", duration or "")
    if not m:
        return 0.0
    d, h, mi, s = (float(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def _video_record(item: dict) -> dict:
    sn, st, cd = item.get("snippet", {}), item.get("statistics", {}), item.get("contentDetails", {})
    secs = iso_seconds(cd.get("duration", ""))
    return {"video_id": item["id"], "title": sn.get("title"), "published_at": sn.get("publishedAt"),
            "duration_s": secs, "form": "short" if 0 < secs <= 180 else "long",
            "views": int(st["viewCount"]) if "viewCount" in st else None,
            "likes": int(st["likeCount"]) if "likeCount" in st else None,
            "comments": int(st["commentCount"]) if "commentCount" in st else None}


def video(video_id: str) -> dict:
    items = call(f"video-{video_id}", f"{DATA}/videos",
                 {"part": "snippet,contentDetails,statistics", "id": video_id}).get("items", [])
    if not items:
        raise YouTubeError(f"video {video_id} not found (private, deleted or another channel)")
    return _video_record(items[0])


def uploads(limit: int = 50) -> list[dict]:
    """The channel's latest uploads, newest first, with duration and counts."""
    ch = call("channel", f"{DATA}/channels", {"part": "contentDetails", "mine": "true"}).get("items", [])
    if not ch:
        raise YouTubeError("this sign-in has no YouTube channel")
    playlist = ch[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids: list[str] = []
    token, page = None, 0
    while len(ids) < limit:
        q = {"part": "contentDetails", "playlistId": playlist, "maxResults": "50"}
        if token:
            q["pageToken"] = token
        res = call(f"uploads-{page}", f"{DATA}/playlistItems", q)
        ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
        token, page = res.get("nextPageToken"), page + 1
        if not token:
            break
    out: list[dict] = []
    for n, start in enumerate(range(0, min(len(ids), limit), 50)):
        chunk = ids[start:min(start + 50, limit)]
        res = call(f"videos-{n}", f"{DATA}/videos", {"part": "snippet,contentDetails,statistics", "id": ",".join(chunk)})
        out += [_video_record(i) for i in res.get("items", [])]
    return sorted(out, key=lambda v: v.get("published_at") or "", reverse=True)


def retention(video_id: str, start: str, end: str) -> list[list[float]]:
    """[[elapsed ratio, audienceWatchRatio, relativeRetentionPerformance], ...] (100 points; Shorts loop above 1.0)."""
    res = call(f"retention-{video_id}", ANALYTICS, {
        "ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": RETENTION_METRICS,
        "dimensions": "elapsedVideoTimeRatio", "filters": f"video=={video_id}"})
    return [[float(x) for x in r] for r in res.get("rows", [])]


def totals(video_ids: list[str], start: str, end: str, key: str | None = None) -> dict[str, dict]:
    """Per-video totals between start and end (inclusive dates) from the Analytics API."""
    res = call(key or f"totals-{len(video_ids)}", ANALYTICS, {
        "ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": TOTAL_METRICS, "dimensions": "video",
        "filters": "video==" + ",".join(video_ids)})
    names = [c["name"] for c in res.get("columnHeaders", [])]
    return {row[0]: dict(zip(names[1:], row[1:])) for row in res.get("rows", [])}


def channel_funnel(start: str, end: str) -> dict:
    """The channel's account funnel between start and end (inclusive): views, subscribers gained and lost, and
    subscribers gained per 1,000 views (the weekly review's YouTube outcome number, account-review.md)."""
    res = call(f"channel-funnel-{start}-{end}", ANALYTICS, {
        "ids": "channel==MINE", "startDate": start, "endDate": end,
        "metrics": "views,subscribersGained,subscribersLost"})
    names = [c["name"] for c in res.get("columnHeaders", [])]
    row = dict(zip(names, (res.get("rows") or [[]])[0]))
    views, gained, lost = row.get("views"), row.get("subscribersGained"), row.get("subscribersLost")
    per = round(1000 * gained / views, 1) if views and gained is not None else None
    net = round(1000 * (gained - lost) / views, 1) if views and gained is not None and lost is not None else None
    return {"start": start, "end": end, "views": views, "subscribers_gained": gained, "subscribers_lost": lost,
            "gained_per_1000_views": per, "net_per_1000_views": net}


# ---------- Reporting API (impressions, CTR) ----------
def report_types() -> list[dict]:
    return call("report-types", f"{REPORTING}/reportTypes", {}).get("reportTypes", [])


def jobs() -> list[dict]:
    return call("jobs", f"{REPORTING}/jobs", {}).get("jobs", [])


def create_job(report_type: str, name: str) -> dict:
    """Makes a reporting job. Sid's OK is needed first (issue #45); the CLI asks for --sid-ok."""
    return _post("create-job", f"{REPORTING}/jobs", {"reportTypeId": report_type, "name": name})


def reports(job_id: str, created_after: str | None = None) -> list[dict]:
    q = {"createdAfter": created_after} if created_after else {}
    out, token = [], None
    while True:
        if token:
            q["pageToken"] = token
        res = call(f"reports-{job_id}", f"{REPORTING}/jobs/{job_id}/reports", q)
        out += res.get("reports", [])
        token = res.get("nextPageToken")
        if not token or os.environ.get("YOUTUBE_API_FIXTURES"):
            return out


def download(report: dict) -> str:
    return call(f"report-{report['id']}.csv", report["downloadUrl"], raw=True)


_YT_ANALYTICS_METRICS = (
    "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,shares"
)


def _reported_counts(raw: dict, **fields: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for name, field in fields.items():
        value = raw.get(field)
        if type(value) is int or (isinstance(value, str) and value.isdecimal()):
            counts[name] = int(value)
    return counts


def analytics_youtube(ctx, video_id: str, *, http_fn=None) -> dict:
    """Fetch YouTube Data API v3 statistics plus Analytics API v2 watch metrics (graceful 403 fallback)."""
    import datetime as _dt
    import urllib.parse
    from tools.posting.platforms.youtube.publish import youtube_access_token
    from tools.shared.http_safety import HttpSafetyError, http_request

    req_fn = http_fn or http_request
    access_token = youtube_access_token(ctx, http_fn=req_fn)
    yt_base = ctx.base_url("youtube", "https://www.googleapis.com")
    auth_headers = {"Authorization": f"Bearer {access_token}"}
    resp = req_fn(
        "GET",
        f"{yt_base}/youtube/v3/videos?part=statistics,snippet&id={urllib.parse.quote(str(video_id))}",
        headers=auth_headers,
    )
    raw = resp.json() if isinstance(resp.json(), dict) else {}
    items = raw.get("items") if isinstance(raw.get("items"), list) else []
    item = items[0] if items and isinstance(items[0], dict) else {}
    stats = item.get("statistics") if isinstance(item.get("statistics"), dict) else {}
    metrics: dict = _reported_counts(stats, views="viewCount", likes="likeCount", comments="commentCount")
    if not metrics:
        return {"ok": False, "platform": "youtube", "remote_id": str(video_id), "error": "metrics_unavailable"}
    snippet = item.get("snippet") if isinstance(item.get("snippet"), dict) else {}
    published_at = snippet.get("publishedAt")

    default_analytics_host = (
        ctx.base_urls["youtube"]
        if getattr(ctx, "base_urls", None) and "youtube" in ctx.base_urls and "youtube_analytics" not in ctx.base_urls
        else "https://youtubeanalytics.googleapis.com"
    )
    yt_analytics_base = ctx.base_url("youtube_analytics", default_analytics_host)
    start_date = published_at[:10] if isinstance(published_at, str) and len(published_at) >= 10 else "2020-01-01"
    end_date = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d")
    analytics_available = False
    analytics_raw: dict = {}
    try:
        q = urllib.parse.urlencode({
            "ids": "channel==MINE",
            "startDate": start_date,
            "endDate": end_date,
            "metrics": _YT_ANALYTICS_METRICS,
            "filters": f"video=={video_id}",
        })
        a_resp = req_fn("GET", f"{yt_analytics_base}/v2/reports?{q}", headers=auth_headers)
        a_data = a_resp.json() if isinstance(a_resp.json(), dict) else {}
        col_headers = a_data.get("columnHeaders")
        rows = a_data.get("rows")
        if isinstance(col_headers, list) and isinstance(rows, list) and rows and isinstance(rows[0], list):
            names = [c.get("name") for c in col_headers if isinstance(c, dict)]
            row_map = dict(zip(names, rows[0]))
            analytics_raw = row_map
            analytics_available = True
            for src, dst in (
                ("estimatedMinutesWatched", "watch_time_minutes"),
                ("averageViewDuration", "avg_view_duration_s"),
                ("averageViewPercentage", "avg_view_percentage"),
                ("subscribersGained", "subscribers_gained"),
                ("shares", "shares"),
            ):
                if src in row_map and row_map[src] is not None:
                    metrics[dst] = row_map[src]
    except HttpSafetyError:
        analytics_available = False

    return {
        "ok": True,
        "platform": "youtube",
        "remote_id": str(video_id),
        "title": snippet.get("title"),
        "published_at": published_at,
        "analytics_available": analytics_available,
        "metrics": metrics,
        "raw": stats,
        **({"analytics_raw": analytics_raw} if analytics_raw else {}),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="analytics_client", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("retention")
    r.add_argument("video")
    sub.add_parser("uploads").add_argument("--limit", type=int, default=20)
    f = sub.add_parser("channel-funnel", help="views and subscribers gained/lost per 1,000 views over a window")
    f.add_argument("--days", type=int, default=28)
    f.add_argument("--end", help="last day, YYYY-MM-DD (default: today)")
    sub.add_parser("report-types")
    sub.add_parser("jobs")
    c = sub.add_parser("create-job", help="make a Reporting API job (needs Sid's OK in chat)")
    c.add_argument("report_type")
    c.add_argument("--name", default="content-agent reach")
    c.add_argument("--sid-ok", required=True, help="where Sid said yes, e.g. 'chat 2026-11-20'")
    a = p.parse_args(argv)
    try:
        if a.cmd == "retention":
            v = video(a.video)
            curve = retention(a.video, (v["published_at"] or "2020-01-01")[:10], __import__("datetime").date.today().isoformat())
            print(json.dumps({"video": v, "points": len(curve), "curve": curve}))
        elif a.cmd == "uploads":
            for v in uploads(a.limit):
                print(f"{v['published_at'][:10]}  {v['video_id']}  {v['form']:5} {v['views']!s:>7}  {v['title']}")
        elif a.cmd == "channel-funnel":
            import datetime as _dt
            end = _dt.date.fromisoformat(a.end) if a.end else _dt.date.today()
            print(json.dumps(channel_funnel((end - _dt.timedelta(days=a.days - 1)).isoformat(), end.isoformat())))
        elif a.cmd == "report-types":
            for t in report_types():
                print(t["id"], "-", t.get("name"))
        elif a.cmd == "jobs":
            print(json.dumps(jobs(), indent=2))
        else:
            print(json.dumps(create_job(a.report_type, a.name) | {"sid_ok": a.sid_ok}))
    except YouTubeError as e:
        print(f"analytics_client: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
