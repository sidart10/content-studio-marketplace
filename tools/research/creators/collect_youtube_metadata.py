#!/usr/bin/env python3
"""Collect public YouTube upload metadata into the creator record schema.

The collector prefers the YouTube Data API when an API key is present and
falls back to yt-dlp for a zero-API-cost public metadata path.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import re
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from typing import Any


SCHEMA_VERSION = 1
API_ROOT = "https://www.googleapis.com/youtube/v3"


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json as atomic_write, iso  # noqa: E402


class CollectionError(ValueError):
    """Raised when configuration or provider output violates the contract."""


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise CollectionError(f"timestamp must include timezone: {value}")
    return parsed.astimezone(timezone.utc)


def parse_duration(value: str) -> int | None:
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", value or "")
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours or 0) * 3600 + int(minutes or 0) * 60 + int(seconds or 0)


def as_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def public_count(statistics: dict[str, Any], field: str) -> int | None:
    return as_int(statistics.get(field))


def classify_format(duration_seconds: int | None) -> str:
    # Aspect ratio is required to classify all current Shorts. Durations above
    # three minutes are safely long-form; shorter items remain explicit.
    if duration_seconds is not None and duration_seconds > 180:
        return "long_form"
    return "unknown"


def api_get(api_key: str, endpoint: str, parameters: dict[str, Any]) -> dict[str, Any]:
    query = dict(parameters)
    query["key"] = api_key
    url = f"{API_ROOT}/{endpoint}?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(url, headers={"User-Agent": "youtube-content-studio/0.1"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise CollectionError(f"YouTube API {endpoint} returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CollectionError(f"YouTube API {endpoint} failed: {exc}") from exc
    if not isinstance(payload, dict):
        raise CollectionError(f"YouTube API {endpoint} returned a non-object payload")
    return payload


def resolve_channel(api_key: str, handle: str) -> dict[str, Any]:
    payload = api_get(
        api_key,
        "channels",
        {"part": "id,snippet,contentDetails", "forHandle": handle, "maxResults": 1},
    )
    items = payload.get("items", [])
    if len(items) != 1:
        raise CollectionError(f"handle did not resolve exactly: {handle}")
    return items[0]


def recent_video_ids(
    api_key: str,
    playlist_id: str,
    cutoff: datetime,
    max_items: int,
) -> list[str]:
    identifiers: list[str] = []
    page_token: str | None = None
    reached_cutoff = False
    while len(identifiers) < max_items and not reached_cutoff:
        parameters: dict[str, Any] = {
            "part": "snippet,contentDetails",
            "playlistId": playlist_id,
            "maxResults": min(50, max_items - len(identifiers)),
        }
        if page_token:
            parameters["pageToken"] = page_token
        payload = api_get(api_key, "playlistItems", parameters)
        for item in payload.get("items", []):
            snippet = item.get("snippet", {})
            published_at = snippet.get("publishedAt")
            content_id = item.get("contentDetails", {}).get("videoId")
            if not published_at or not content_id:
                continue
            if parse_time(published_at) < cutoff:
                reached_cutoff = True
                break
            identifiers.append(str(content_id))
        page_token = payload.get("nextPageToken")
        if not page_token:
            break
    return identifiers


def video_details(api_key: str, identifiers: list[str]) -> list[dict[str, Any]]:
    details: list[dict[str, Any]] = []
    for index in range(0, len(identifiers), 50):
        payload = api_get(
            api_key,
            "videos",
            {
                "part": "snippet,statistics,contentDetails,status",
                "id": ",".join(identifiers[index : index + 50]),
                "maxResults": 50,
            },
        )
        details.extend(item for item in payload.get("items", []) if isinstance(item, dict))
    return details


def creator_fields(creator: dict[str, Any], channel_id: str) -> dict[str, Any]:
    return {
        "creator_id": creator.get("creator_id"),
        "display_name": creator["display_name"],
        "role": creator.get("role", "comparable_creator"),
        "relevance_tier": creator.get("relevance_tier"),
        "platform": "youtube",
        "verified_handle": creator["youtube_handle"],
        "platform_creator_id": channel_id,
    }


def analysis_fields() -> dict[str, Any]:
    return {
        "derived": True,
        "topics": [],
        "audience_problem": None,
        "promise": None,
        "mechanism": None,
        "hook": None,
        "proof_style": None,
        "views_per_day": None,
        "outlier_multiplier": None,
        "engagement_rate": None,
        "opportunity_score": None,
        "disposition": None,
        "adaptation_notes": None,
        "notes": None,
    }


def normalized_record(
    creator: dict[str, Any],
    channel: dict[str, Any],
    video: dict[str, Any],
    retrieved_at: datetime,
    run_id: str,
) -> dict[str, Any]:
    snippet = video.get("snippet", {})
    statistics = video.get("statistics", {})
    duration_seconds = parse_duration(video.get("contentDetails", {}).get("duration", ""))
    content_id = str(video.get("id", "")).strip()
    if not content_id or not snippet.get("publishedAt"):
        raise CollectionError("video is missing id or publishedAt")
    thumbnails = snippet.get("thumbnails", {})
    thumbnail = next(
        (value.get("url") for key in ("maxres", "standard", "high", "medium", "default") if isinstance((value := thumbnails.get(key)), dict) and value.get("url")),
        None,
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "creator": creator_fields(creator, str(channel["id"])),
        "content": {
            "platform_content_id": content_id,
            "canonical_url": f"https://www.youtube.com/watch?v={content_id}",
            "title": snippet.get("title"),
            "caption_or_description": snippet.get("description"),
            "published_at": iso(parse_time(snippet["publishedAt"])),
            "retrieved_at": iso(retrieved_at),
            "format": classify_format(duration_seconds),
            "duration_seconds": duration_seconds,
            "thumbnail_url": thumbnail,
            "tags": snippet.get("tags", []),
        },
        "public_metrics": {
            "views": public_count(statistics, "viewCount"),
            "likes": public_count(statistics, "likeCount"),
            "comments": public_count(statistics, "commentCount"),
        },
        "transcript": {"status": "not_requested", "language": None, "text": None},
        "analysis": analysis_fields(),
        "provenance": {
            "metadata_provider": "youtube-data-api-v3",
            "transcript_provider": None,
            "source_retrieved_at": iso(retrieved_at),
            "run_id": run_id,
        },
    }


def run_ytdlp(binary: str, arguments: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [binary, "--no-update", *arguments],
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise CollectionError(f"yt-dlp failed to run: {exc}") from exc


def resolve_channel_ytdlp(binary: str, handle: str) -> dict[str, Any]:
    url = f"https://www.youtube.com/{handle}/videos"
    completed = run_ytdlp(
        binary,
        ["--quiet", "--dump-single-json", "--flat-playlist", "--playlist-end", "1", url],
        timeout=90,
    )
    if completed.returncode != 0:
        raise CollectionError(f"yt-dlp could not resolve {handle}: {completed.stderr.strip()[-500:]}")
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise CollectionError(f"yt-dlp returned invalid channel JSON for {handle}") from exc
    resolved_handle = str(payload.get("uploader_id") or "")
    channel_id = str(payload.get("channel_id") or "")
    if resolved_handle.lower() != handle.lower() or not channel_id:
        raise CollectionError(
            f"handle did not resolve exactly: requested {handle}, got {resolved_handle or 'unknown'}"
        )
    return {
        "id": channel_id,
        "handle": resolved_handle,
        "title": payload.get("channel") or payload.get("uploader"),
        "url": payload.get("webpage_url") or url,
    }


def ytdlp_published_at(video: dict[str, Any]) -> datetime:
    timestamp = video.get("timestamp") or video.get("release_timestamp")
    if timestamp is not None:
        return datetime.fromtimestamp(float(timestamp), tz=timezone.utc)
    upload_date = str(video.get("upload_date") or "")
    if re.fullmatch(r"\d{8}", upload_date):
        return datetime.strptime(upload_date, "%Y%m%d").replace(tzinfo=timezone.utc)
    raise CollectionError(f"yt-dlp video {video.get('id', 'unknown')} is missing a publish time")


def recent_videos_ytdlp(
    binary: str,
    handle: str,
    cutoff: datetime,
    max_items: int,
) -> list[dict[str, Any]]:
    url = f"https://www.youtube.com/{handle}/videos"
    completed = run_ytdlp(
        binary,
        [
            "--ignore-errors",
            "--no-warnings",
            "--skip-download",
            "--dump-json",
            "--dateafter",
            cutoff.strftime("%Y%m%d"),
            "--playlist-end",
            str(max_items),
            url,
        ],
        timeout=max(300, min(1200, max_items * 20)),
    )
    videos: list[dict[str, Any]] = []
    for number, line in enumerate(completed.stdout.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CollectionError(f"yt-dlp returned invalid video JSON at line {number}") from exc
        if not isinstance(payload, dict) or payload.get("is_live") is True:
            continue
        try:
            if ytdlp_published_at(payload) >= cutoff:
                videos.append(payload)
        except CollectionError:
            continue
    if completed.returncode not in (0, 1) and not videos:
        raise CollectionError(f"yt-dlp collection failed for {handle}: {completed.stderr.strip()[-500:]}")
    return videos


def normalized_ytdlp_record(
    creator: dict[str, Any],
    channel: dict[str, Any],
    video: dict[str, Any],
    retrieved_at: datetime,
    run_id: str,
) -> dict[str, Any]:
    content_id = str(video.get("id") or "").strip()
    if not content_id:
        raise CollectionError("yt-dlp video is missing id")
    duration_seconds = as_int(video.get("duration"))
    tags = video.get("tags") if isinstance(video.get("tags"), list) else []
    return {
        "schema_version": SCHEMA_VERSION,
        "creator": creator_fields(creator, str(channel["id"])),
        "content": {
            "platform_content_id": content_id,
            "canonical_url": str(video.get("webpage_url") or f"https://www.youtube.com/watch?v={content_id}"),
            "title": video.get("title"),
            "caption_or_description": video.get("description"),
            "published_at": iso(ytdlp_published_at(video)),
            "retrieved_at": iso(retrieved_at),
            "format": classify_format(duration_seconds),
            "duration_seconds": duration_seconds,
            "thumbnail_url": video.get("thumbnail"),
            "tags": tags,
        },
        "public_metrics": {
            "views": as_int(video.get("view_count")),
            "likes": as_int(video.get("like_count")),
            "comments": as_int(video.get("comment_count")),
        },
        "transcript": {"status": "not_requested", "language": None, "text": None},
        "analysis": analysis_fields(),
        "provenance": {
            "metadata_provider": "yt-dlp",
            "transcript_provider": None,
            "source_retrieved_at": iso(retrieved_at),
            "run_id": run_id,
        },
    }


def load_creators(path: Path) -> list[dict[str, Any]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CollectionError(f"cannot read watchlist: {path}") from exc
    creators = payload.get("creators") if isinstance(payload, dict) else None
    if not isinstance(creators, list):
        raise CollectionError("watchlist.creators must be an array")
    return [
        creator
        for creator in creators
        if isinstance(creator, dict) and creator.get("active") is True and creator.get("youtube_handle")
    ]


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--watchlist", required=True, type=Path)
    result.add_argument("--output", required=True, type=Path)
    result.add_argument("--run-id", required=True)
    result.add_argument("--days", type=int, default=30)
    result.add_argument("--max-items-per-creator", type=int, default=100)
    result.add_argument("--provider", choices=("auto", "youtube-api", "yt-dlp"), default="auto")
    result.add_argument("--api-key-env", default="YOUTUBE_API_KEY")
    result.add_argument("--yt-dlp-bin", default="yt-dlp")
    result.add_argument("--now", help="ISO-8601 retrieval time; defaults to current UTC")
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        if arguments.days < 1 or arguments.max_items_per_creator < 1:
            raise CollectionError("days and max-items-per-creator must be positive")
        api_key = os.environ.get(arguments.api_key_env)
        provider = arguments.provider
        if provider == "auto":
            provider = "youtube-api" if api_key else "yt-dlp"
        if provider == "youtube-api" and not api_key:
            raise CollectionError(f"missing API key environment variable: {arguments.api_key_env}")
        yt_dlp_binary = shutil.which(arguments.yt_dlp_bin) if provider == "yt-dlp" else None
        if provider == "yt-dlp" and not yt_dlp_binary:
            raise CollectionError(f"yt-dlp executable not found: {arguments.yt_dlp_bin}")

        retrieved_at = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
        cutoff = retrieved_at - timedelta(days=arguments.days)
        creators = load_creators(arguments.watchlist)
        records: list[dict[str, Any]] = []
        coverage: list[dict[str, Any]] = []
        failures: list[dict[str, str]] = []

        for creator in creators:
            handle = str(creator["youtube_handle"])
            try:
                if provider == "youtube-api":
                    assert api_key is not None
                    channel = resolve_channel(api_key, handle)
                    playlist_id = channel["contentDetails"]["relatedPlaylists"]["uploads"]
                    identifiers = recent_video_ids(api_key, playlist_id, cutoff, arguments.max_items_per_creator)
                    details = video_details(api_key, identifiers)
                    creator_records = [
                        normalized_record(creator, channel, video, retrieved_at, arguments.run_id)
                        for video in details
                        if parse_time(video.get("snippet", {}).get("publishedAt", "1970-01-01T00:00:00Z")) >= cutoff
                    ]
                    resolved_handle = handle
                else:
                    assert yt_dlp_binary is not None
                    channel = resolve_channel_ytdlp(yt_dlp_binary, handle)
                    details = recent_videos_ytdlp(
                        yt_dlp_binary,
                        handle,
                        cutoff,
                        arguments.max_items_per_creator,
                    )
                    creator_records = [
                        normalized_ytdlp_record(creator, channel, video, retrieved_at, arguments.run_id)
                        for video in details
                    ]
                    resolved_handle = str(channel["handle"])
                records.extend(creator_records)
                coverage.append(
                    {
                        "creator_id": creator.get("creator_id"),
                        "display_name": creator["display_name"],
                        "requested_handle": handle,
                        "resolved_handle": resolved_handle,
                        "channel_id": channel["id"],
                        "records": len(creator_records),
                        "provider": provider,
                    }
                )
            except (CollectionError, KeyError, TypeError, ValueError) as exc:
                failures.append(
                    {
                        "display_name": str(creator.get("display_name", handle)),
                        "handle": handle,
                        "error": str(exc),
                    }
                )

        payload = {
            "schema_version": SCHEMA_VERSION,
            "run_id": arguments.run_id,
            "retrieved_at": iso(retrieved_at),
            "lookback_days": arguments.days,
            "metadata_provider": provider,
            "records": records,
            "coverage": coverage,
            "failures": failures,
        }
        atomic_write(arguments.output, payload)
        print(
            json.dumps(
                {
                    "ok": len(coverage) > 0,
                    "output": str(arguments.output.expanduser().resolve()),
                    "provider": provider,
                    "creators_requested": len(creators),
                    "creators_collected": len(coverage),
                    "records": len(records),
                    "failures": len(failures),
                },
                sort_keys=True,
            )
        )
        return 0 if coverage else 2
    except (CollectionError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
