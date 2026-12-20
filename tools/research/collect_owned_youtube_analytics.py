#!/usr/bin/env python3
"""Collect or normalize read-only YouTube Analytics for one owned video."""

from __future__ import annotations

import argparse
import json
import os
import sys
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

from typing import Any


API_URL = "https://youtubeanalytics.googleapis.com/v2/reports"
SUMMARY_METRICS = (
    "views,estimatedMinutesWatched,averageViewDuration,"
    "averageViewPercentage,subscribersGained"
)
RETENTION_METRICS = "audienceWatchRatio,relativeRetentionPerformance"


from tools.shared.io import atomic_write_json as atomic_write, iso, parse_utc  # noqa: E402


class AnalyticsError(ValueError):
    """Raised when an owned-channel analytics record cannot be built safely."""


def parse_time(value: str) -> datetime:
    return parse_utc(value, AnalyticsError)


def load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AnalyticsError(f"cannot read JSON: {path}") from exc
    if not isinstance(payload, dict):
        raise AnalyticsError(f"analytics response must be an object: {path}")
    return payload


def response_rows(payload: dict[str, Any], required: tuple[str, ...]) -> list[dict[str, Any]]:
    headers = payload.get("columnHeaders")
    rows = payload.get("rows", [])
    if not isinstance(headers, list) or not isinstance(rows, list):
        raise AnalyticsError("analytics response requires columnHeaders and rows arrays")
    names = [str(item.get("name") or "") for item in headers if isinstance(item, dict)]
    missing = [name for name in required if name not in names]
    if missing:
        raise AnalyticsError(f"analytics response missing columns: {', '.join(missing)}")
    result: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(names):
            raise AnalyticsError("analytics response row does not match column headers")
        result.append(dict(zip(names, row, strict=True)))
    return result


def number(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise AnalyticsError(f"{label} must be numeric")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise AnalyticsError(f"{label} must be numeric") from exc
    if result < 0 or result != result or result in {float("inf"), float("-inf")}:
        raise AnalyticsError(f"{label} must be a finite non-negative number")
    return result


def fetch(parameters: dict[str, str], token: str, timeout: float) -> dict[str, Any]:
    url = f"{API_URL}?{urllib.parse.urlencode(parameters)}"
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise AnalyticsError(f"YouTube Analytics request failed: {exc}") from exc
    if not isinstance(payload, dict):
        raise AnalyticsError("YouTube Analytics response must be an object")
    return payload


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--project-slug", required=True)
    result.add_argument("--video-id", required=True)
    result.add_argument("--script-hash", required=True)
    result.add_argument("--idea-id")
    result.add_argument("--hook-id", required=True)
    result.add_argument("--video-category", required=True)
    result.add_argument("--checkpoint", choices=("24h", "7d", "28d", "manual"), required=True)
    result.add_argument("--measured-at", help="ISO-8601; defaults to current UTC")
    result.add_argument("--start-date", required=True)
    result.add_argument("--end-date", required=True)
    result.add_argument("--summary-response", type=Path)
    result.add_argument("--retention-response", type=Path)
    result.add_argument("--access-token-env", default="YOUTUBE_ANALYTICS_ACCESS_TOKEN")
    result.add_argument("--timeout-seconds", type=float, default=30.0)
    result.add_argument("--output", required=True, type=Path)
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        if not re.fullmatch(r"VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*", arguments.project_slug):
            raise AnalyticsError("project-slug must match VID-YYYY-MM-lowercase-kebab")
        if not re.fullmatch(r"[0-9a-f]{64}", arguments.script_hash):
            raise AnalyticsError("script-hash must be a lowercase SHA-256 digest")
        try:
            start = date.fromisoformat(arguments.start_date)
            end = date.fromisoformat(arguments.end_date)
        except ValueError as exc:
            raise AnalyticsError("start-date and end-date must be YYYY-MM-DD") from exc
        if end < start:
            raise AnalyticsError("end-date must not be before start-date")
        measured_at = parse_time(arguments.measured_at) if arguments.measured_at else datetime.now(timezone.utc)
        offline = arguments.summary_response is not None or arguments.retention_response is not None
        if offline and not (arguments.summary_response and arguments.retention_response):
            raise AnalyticsError("summary-response and retention-response must be provided together")
        if offline:
            summary_payload = load_json(arguments.summary_response)
            retention_payload = load_json(arguments.retention_response)
        else:
            token = os.environ.get(arguments.access_token_env, "").strip()
            if not token:
                raise AnalyticsError(
                    f"missing read-only OAuth access token in {arguments.access_token_env}"
                )
            common = {
                "ids": "channel==MINE",
                "startDate": arguments.start_date,
                "endDate": arguments.end_date,
                "filters": f"video=={arguments.video_id}",
            }
            summary_payload = fetch(
                {**common, "metrics": SUMMARY_METRICS},
                token,
                arguments.timeout_seconds,
            )
            retention_payload = fetch(
                {
                    **common,
                    "dimensions": "elapsedVideoTimeRatio",
                    "metrics": RETENTION_METRICS,
                },
                token,
                arguments.timeout_seconds,
            )

        summary_rows = response_rows(
            summary_payload,
            (
                "views",
                "estimatedMinutesWatched",
                "averageViewDuration",
                "averageViewPercentage",
                "subscribersGained",
            ),
        )
        if len(summary_rows) != 1:
            raise AnalyticsError("summary response must contain exactly one video row")
        summary = summary_rows[0]
        retention_rows = response_rows(
            retention_payload,
            (
                "elapsedVideoTimeRatio",
                "audienceWatchRatio",
                "relativeRetentionPerformance",
            ),
        )
        retention_points = [
            {
                "elapsed_video_time_ratio": number(row["elapsedVideoTimeRatio"], "elapsedVideoTimeRatio"),
                "audience_watch_ratio": number(row["audienceWatchRatio"], "audienceWatchRatio"),
                "relative_retention_performance": number(
                    row["relativeRetentionPerformance"],
                    "relativeRetentionPerformance",
                ),
            }
            for row in retention_rows
        ]
        retention_points.sort(key=lambda row: row["elapsed_video_time_ratio"])
        record = {
            "schema_version": 1,
            "performance_id": f"youtube-{arguments.video_id}@{arguments.checkpoint}",
            "project_slug": arguments.project_slug,
            "youtube_video_id": arguments.video_id,
            "script_hash": arguments.script_hash,
            "idea_id": arguments.idea_id,
            "hook_id": arguments.hook_id,
            "video_category": arguments.video_category,
            "checkpoint": arguments.checkpoint,
            "measured_at": iso(measured_at),
            "metrics": {
                "views": int(number(summary["views"], "views")),
                "watch_time_minutes": number(
                    summary["estimatedMinutesWatched"],
                    "estimatedMinutesWatched",
                ),
                "average_view_duration_seconds": number(
                    summary["averageViewDuration"],
                    "averageViewDuration",
                ),
                "average_view_percentage": number(
                    summary["averageViewPercentage"],
                    "averageViewPercentage",
                ),
                "subscribers_gained": int(number(summary["subscribersGained"], "subscribersGained")),
                "impressions": None,
                "impressions_click_through_rate": None,
            },
            "retention_points": retention_points,
            "source": {
                "provider": "youtube_analytics_api",
                "retrieved_at": iso(measured_at),
                "start_date": arguments.start_date,
                "end_date": arguments.end_date,
                "mode": "offline_fixture" if offline else "oauth_readonly",
            },
        }
        atomic_write(arguments.output, record)
        print(
            json.dumps(
                {
                    "ok": True,
                    "output": str(arguments.output.expanduser().resolve()),
                    "performance_id": record["performance_id"],
                    "retention_points": len(retention_points),
                    "mode": record["source"]["mode"],
                },
                sort_keys=True,
            )
        )
        return 0
    except (AnalyticsError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
