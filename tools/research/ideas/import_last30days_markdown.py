#!/usr/bin/env python3
"""Convert a last30days raw Markdown brief into observed discovery rows."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import re
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from typing import Any


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json as atomic_write, iso  # noqa: E402


class ImportError(ValueError):
    """Raised when a last30days artifact cannot be mapped safely."""


START = re.compile(r"^1\. \[([a-z0-9_]+)\]\s+(.*)$")
META = re.compile(
    r"^\s+-\s+(\d{4}-\d{2}-\d{2})\s+\|\s+([^|]+?)\s+\|\s+\[([^]]*)\]\s+\|\s+score:(\d+)\s*$"
)
URL = re.compile(r"^\s+-\s+URL:\s+(\S+)\s*$")
EVIDENCE = re.compile(r"^\s+-\s+Evidence:\s*(.*)$")


def integer(text: str) -> int | None:
    candidate = text.replace(",", "").strip()
    match = re.search(r"\d+", candidate)
    return int(match.group()) if match else None


def metrics_from(text: str) -> dict[str, int | None]:
    result: dict[str, int | None] = {
        "views": None,
        "likes": None,
        "comments": None,
        "reposts": None,
        "points": None,
    }
    pattern = re.compile(
        r"(\d[\d,]*)\s*(views?|likes?|comments?|cmt|reposts?|rt|re|points?|pts?|upvotes?)",
        re.IGNORECASE,
    )
    for match in pattern.finditer(text):
        value = integer(match.group(1))
        label = match.group(2).lower()
        if value is None:
            continue
        if label.startswith("view"):
            result["views"] = value
        elif label.startswith("like"):
            result["likes"] = value
        elif label.startswith("comment") or label == "cmt" or label == "re":
            result["comments"] = value
        elif label.startswith("repost") or label == "rt":
            result["reposts"] = value
        elif label.startswith("point") or label.startswith("pt") or label.startswith("upvote"):
            result["points"] = value
    return result


def platform_content_id(platform: str, url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    if platform == "youtube" and query.get("v"):
        return query["v"][0]
    patterns = {
        "tiktok": r"/video/(\d+)",
        "instagram": r"/(?:reel|p)/([^/?#]+)",
        "x": r"/status/(\d+)",
        "threads": r"/post/([^/?#]+)",
        "reddit": r"/comments/([^/?#]+)",
        "linkedin": r"activity-(\d+)",
        "hackernews": r"[?&]id=(\d+)",
    }
    pattern = patterns.get(platform)
    if pattern:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    if platform == "github":
        path = parsed.path.strip("/")
        if path:
            return path
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]


def creator_from(platform: str, voice: str, url: str) -> str:
    voice = voice.strip()
    if voice and voice.lower() not in {"linkedin", "hacker news"}:
        return voice
    if platform == "linkedin":
        match = re.search(r"/posts/([^_/?#]+)", url)
        if match:
            return match.group(1).replace("-", " ").title()
    return voice or platform.title()


def format_for(platform: str) -> str:
    return {
        "youtube": "video",
        "tiktok": "short_video",
        "instagram": "reel_or_post",
        "x": "post",
        "threads": "post",
        "linkedin": "post",
        "reddit": "thread",
        "hackernews": "story",
        "github": "repository",
        "polymarket": "market",
    }.get(platform, "unknown")


def parse(path: Path, retrieved_at: datetime, run_id: str) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise ImportError(f"cannot read last30days artifact: {path}") from exc
    rows: list[dict[str, Any]] = []
    index = 0
    seen: set[str] = set()
    while index < len(lines):
        start = START.match(lines[index])
        if not start:
            index += 1
            continue
        platform = start.group(1)
        title_parts = [start.group(2).strip()]
        date: str | None = None
        voice = ""
        raw_metrics = ""
        score: int | None = None
        url = ""
        evidence_parts: list[str] = []
        index += 1
        while index < len(lines) and not START.match(lines[index]) and not lines[index].startswith("### "):
            line = lines[index]
            meta = META.match(line)
            url_match = URL.match(line)
            evidence = EVIDENCE.match(line)
            if meta:
                date, voice, raw_metrics, score_text = meta.groups()
                score = int(score_text)
            elif url_match:
                url = url_match.group(1)
            elif evidence:
                evidence_parts.append(evidence.group(1).strip())
            elif date is None and line.strip() and not line.lstrip().startswith("-"):
                title_parts.append(line.strip())
            elif evidence_parts and line.strip() and not line.lstrip().startswith("-"):
                evidence_parts.append(line.strip())
            index += 1
        if not date or not url:
            continue
        content_id = platform_content_id(platform, url)
        content_key = f"{platform}:{content_id}"
        if content_key in seen:
            continue
        seen.add(content_key)
        metrics = metrics_from(raw_metrics)
        rows.append(
            {
                "content_key": content_key,
                "creator_id": None,
                "creator": creator_from(platform, voice, url),
                "identity_verification": "observed_in_source_only",
                "role": "discovered_voice",
                "relevance_tier": "discovery",
                "platform": platform,
                "format": format_for(platform),
                "published_at": f"{date}T00:00:00Z",
                "title": re.sub(r"\s+", " ", " ".join(title_parts)).strip(),
                "url": url,
                "thumbnail_url": None,
                "duration_seconds": None,
                "views": metrics["views"],
                "likes": metrics["likes"],
                "comments": metrics["comments"],
                "reposts": metrics["reposts"],
                "points": metrics["points"],
                "views_per_day": None,
                "baseline_views_per_day": None,
                "outlier_multiplier": None,
                "engagement_rate": None,
                "opportunity_score": None,
                "discovery_score": score,
                "disposition": "discovery",
                "topics": None,
                "audience_problem": None,
                "promise": None,
                "mechanism": None,
                "hook": None,
                "proof_style": None,
                "adaptation_notes": None,
                "transcript_status": "excerpt_only" if evidence_parts else "not_requested",
                "transcript_language": None,
                "transcript_word_count": None,
                "transcript_excerpt": re.sub(r"\s+", " ", " ".join(evidence_parts)).strip()[:500] or None,
                "retrieved_at": iso(retrieved_at),
                "metadata_provider": "last30days",
                "transcript_provider": "last30days-source-enrichment" if evidence_parts else None,
                "run_id": run_id,
            }
        )
    return rows


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--input", required=True, type=Path)
    result.add_argument("--output", required=True, type=Path)
    result.add_argument("--run-id", required=True)
    result.add_argument("--retrieved-at", help="ISO-8601 timestamp; defaults to current UTC")
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        retrieved_at = (
            datetime.fromisoformat(arguments.retrieved_at.replace("Z", "+00:00"))
            if arguments.retrieved_at
            else datetime.now(timezone.utc)
        )
        if retrieved_at.tzinfo is None:
            raise ImportError("retrieved-at must include a timezone")
        rows = parse(arguments.input, retrieved_at, arguments.run_id)
        platforms = Counter(str(row["platform"]) for row in rows)
        payload = {
            "schema_version": 1,
            "run_id": arguments.run_id,
            "retrieved_at": iso(retrieved_at),
            "source_artifact": str(arguments.input.expanduser().resolve()),
            "rows": rows,
            "coverage": dict(sorted(platforms.items())),
        }
        atomic_write(arguments.output, payload)
        print(
            json.dumps(
                {
                    "ok": bool(rows),
                    "output": str(arguments.output.expanduser().resolve()),
                    "rows": len(rows),
                    "coverage": payload["coverage"],
                },
                sort_keys=True,
            )
        )
        return 0 if rows else 2
    except (ImportError, OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
