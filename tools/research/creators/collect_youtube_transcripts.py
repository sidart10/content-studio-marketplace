#!/usr/bin/env python3
"""Enrich a small, selected YouTube record set with free public captions."""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from typing import Any


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json as atomic_write, iso  # noqa: E402


class TranscriptError(ValueError):
    """Raised when transcript enrichment cannot honor its contract."""


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise TranscriptError(f"timestamp must include timezone: {value}")
    return parsed.astimezone(timezone.utc)


def load_payload(path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TranscriptError(f"cannot read records JSON: {path}") from exc
    if isinstance(payload, list):
        return {"schema_version": 1}, [copy.deepcopy(row) for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("records"), (list, dict)):
        result = copy.deepcopy(payload)
        records = result["records"]
        if isinstance(records, dict):
            records = [row for row in records.values() if isinstance(row, dict)]
            result["records"] = records
        return result, records
    raise TranscriptError("records input must be an array or an object containing a records array")


def candidate_score(record: dict[str, Any], now: datetime) -> tuple[float, int]:
    content = record.get("content", {})
    metrics = record.get("public_metrics", {})
    analysis = record.get("analysis", {})
    explicit = analysis.get("opportunity_score")
    try:
        if explicit is not None:
            return float(explicit), int(metrics.get("views") or 0)
    except (TypeError, ValueError):
        pass
    try:
        published = parse_time(str(content.get("published_at")))
        age_days = max((now - published).total_seconds() / 86400, 0.5)
    except (TranscriptError, TypeError, ValueError):
        age_days = 30.0
    views = int(metrics.get("views") or 0)
    return views / age_days, views


def json3_text(path: Path) -> str:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TranscriptError(f"invalid caption file: {path}") from exc
    cues: list[str] = []
    for event in payload.get("events", []):
        if not isinstance(event, dict):
            continue
        segments = event.get("segs")
        if not isinstance(segments, list):
            continue
        text = "".join(
            str(segment.get("utf8") or "")
            for segment in segments
            if isinstance(segment, dict)
        )
        text = re.sub(r"\s+", " ", text).strip()
        if text and (not cues or text != cues[-1]):
            cues.append(text)
    return " ".join(cues).strip()


def language_from_path(path: Path, content_id: str) -> str | None:
    name = path.name
    prefix = f"{content_id}."
    if not name.startswith(prefix) or not name.endswith(".json3"):
        return None
    language = name[len(prefix) : -len(".json3")]
    return language or None


def select_caption_file(paths: list[Path], content_id: str) -> Path | None:
    if not paths:
        return None
    ranked = sorted(
        paths,
        key=lambda path: (
            0 if path.name == f"{content_id}.en.json3" else 1,
            0 if ".en-orig." in path.name else 1,
            0 if ".en" in path.name else 1,
            path.name,
        ),
    )
    return ranked[0]


def enrich_record(
    binary: str,
    record: dict[str, Any],
    temporary: Path,
    retrieved_at: datetime,
) -> tuple[str, dict[str, Any]]:
    content = record.get("content", {})
    content_id = str(content.get("platform_content_id") or "").strip()
    url = str(content.get("canonical_url") or "").strip()
    if not content_id or not url:
        raise TranscriptError("record is missing a YouTube content id or URL")
    output_template = str(temporary / "%(id)s.%(ext)s")
    try:
        completed = subprocess.run(
            [
                binary,
                "--no-update",
                "--no-warnings",
                "--skip-download",
                "--write-auto-subs",
                "--write-subs",
                "--sub-langs",
                "en.*,en",
                "--sub-format",
                "json3",
                "--output",
                output_template,
                url,
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise TranscriptError(f"yt-dlp caption request failed for {content_id}: {exc}") from exc

    caption = select_caption_file(list(temporary.glob(f"{content_id}*.json3")), content_id)
    transcript = record.setdefault("transcript", {})
    provenance = record.setdefault("provenance", {})
    provenance["transcript_provider"] = "yt-dlp-captions"
    if caption is None:
        status = "provider_error" if completed.returncode not in (0, 1) else "not_found"
        transcript.update(
            {
                "status": status,
                "language": None,
                "text": None,
                "word_count": 0,
                "retrieved_at": iso(retrieved_at),
            }
        )
        return status, record

    text = json3_text(caption)
    if not text:
        transcript.update(
            {
                "status": "unavailable",
                "language": language_from_path(caption, content_id),
                "text": None,
                "word_count": 0,
                "retrieved_at": iso(retrieved_at),
            }
        )
        return "unavailable", record
    transcript.update(
        {
            "status": "available",
            "language": language_from_path(caption, content_id),
            "text": text,
            "word_count": len(text.split()),
            "retrieved_at": iso(retrieved_at),
        }
    )
    return "available", record


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--records", required=True, type=Path)
    result.add_argument("--output", required=True, type=Path)
    result.add_argument("--max-items", type=int, default=5)
    result.add_argument("--content-id", action="append", default=[])
    result.add_argument("--yt-dlp-bin", default="yt-dlp")
    result.add_argument("--now", help="ISO-8601 retrieval time; defaults to current UTC")
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        if arguments.max_items < 1 or arguments.max_items > 10:
            raise TranscriptError("max-items must be between 1 and 10")
        binary = shutil.which(arguments.yt_dlp_bin)
        if not binary:
            raise TranscriptError(f"yt-dlp executable not found: {arguments.yt_dlp_bin}")
        payload, records = load_payload(arguments.records)
        retrieved_at = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
        requested = {str(value) for value in arguments.content_id}
        candidates = [
            record
            for record in records
            if record.get("creator", {}).get("platform") == "youtube"
            and record.get("transcript", {}).get("status") != "available"
            and (
                not requested
                or str(record.get("content", {}).get("platform_content_id")) in requested
            )
        ]
        candidates.sort(key=lambda record: candidate_score(record, retrieved_at), reverse=True)
        selected = candidates[: arguments.max_items]
        counts: dict[str, int] = {}
        selected_ids: list[str] = []
        with tempfile.TemporaryDirectory(prefix="creator-captions-") as directory:
            temporary = Path(directory)
            for record in selected:
                content_id = str(record.get("content", {}).get("platform_content_id"))
                selected_ids.append(content_id)
                try:
                    status, _ = enrich_record(binary, record, temporary, retrieved_at)
                except TranscriptError:
                    record.setdefault("transcript", {}).update(
                        {
                            "status": "provider_error",
                            "language": None,
                            "text": None,
                            "word_count": 0,
                            "retrieved_at": iso(retrieved_at),
                        }
                    )
                    record.setdefault("provenance", {})["transcript_provider"] = "yt-dlp-captions"
                    status = "provider_error"
                counts[status] = counts.get(status, 0) + 1

        payload["records"] = records
        payload["transcript_enrichment"] = {
            "provider": "yt-dlp-captions",
            "retrieved_at": iso(retrieved_at),
            "selected_ids": selected_ids,
            "counts": counts,
            "cost_usd": 0.0,
        }
        atomic_write(arguments.output, payload)
        print(
            json.dumps(
                {
                    "ok": True,
                    "output": str(arguments.output.expanduser().resolve()),
                    "selected": len(selected_ids),
                    "selected_ids": selected_ids,
                    "counts": counts,
                    "cost_usd": 0.0,
                },
                sort_keys=True,
            )
        )
        return 0
    except (TranscriptError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
