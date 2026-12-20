#!/usr/bin/env python3
"""Score creator records and export normalized rows for the review system."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import sys
import statistics
from datetime import datetime, timezone
from pathlib import Path

from typing import Any


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json as atomic_write, iso  # noqa: E402


class IntelligenceError(ValueError):
    """Raised when an intelligence export cannot be built safely."""


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise IntelligenceError(f"timestamp must include timezone: {value}")
    return parsed.astimezone(timezone.utc)


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IntelligenceError(f"cannot read JSON: {path}") from exc


def records_from(payload: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if isinstance(payload, list):
        return {"schema_version": 1}, [copy.deepcopy(row) for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        raise IntelligenceError("records input must be an object or array")
    result = copy.deepcopy(payload)
    if isinstance(result.get("records"), list):
        return result, result["records"]
    if isinstance(result.get("records"), dict):
        result["records"] = [row for row in result["records"].values() if isinstance(row, dict)]
        return result, result["records"]
    raise IntelligenceError("records input must contain a records object or array")


def numeric(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def creator_key(record: dict[str, Any]) -> str:
    creator = record.get("creator", {})
    return str(
        creator.get("creator_id")
        or creator.get("platform_creator_id")
        or creator.get("verified_handle")
        or creator.get("display_name")
    )


def annotate(records: list[dict[str, Any]], now: datetime) -> None:
    velocities: dict[tuple[str, str], list[float]] = {}
    creator_velocities: dict[str, list[float]] = {}
    for record in records:
        content = record.get("content", {})
        metrics = record.get("public_metrics", {})
        try:
            published = parse_time(str(content.get("published_at")))
            age_days = max((now - published).total_seconds() / 86400, 0.5)
        except (IntelligenceError, TypeError, ValueError):
            age_days = 30.0
        views_per_day = numeric(metrics.get("views")) / age_days
        key = creator_key(record)
        group = (key, str(content.get("format") or "unknown"))
        velocities.setdefault(group, []).append(views_per_day)
        creator_velocities.setdefault(key, []).append(views_per_day)
        record.setdefault("analysis", {})["views_per_day"] = round(views_per_day, 2)

    for record in records:
        creator = record.get("creator", {})
        content = record.get("content", {})
        metrics = record.get("public_metrics", {})
        analysis = record.setdefault("analysis", {})
        key = creator_key(record)
        group = (key, str(content.get("format") or "unknown"))
        comparison = velocities.get(group, [])
        if len(comparison) < 3:
            comparison = creator_velocities.get(key, comparison)
        baseline = statistics.median(comparison) if comparison else 0.0
        views_per_day = numeric(analysis.get("views_per_day"))
        outlier = views_per_day / baseline if baseline > 0 else 1.0
        views = numeric(metrics.get("views"))
        engagement = (
            (numeric(metrics.get("likes")) + numeric(metrics.get("comments"))) / views
            if views > 0
            else 0.0
        )
        velocity_points = min(math.log10(views_per_day + 1) / 5, 1.0) * 35
        outlier_points = min(outlier / 3, 1.0) * 35
        engagement_points = min(engagement / 0.08, 1.0) * 20
        tier = str(creator.get("relevance_tier") or "")
        relevance_points = 10 if tier == "tier_1" else 5 if tier == "tier_2" else 0
        score = round(min(100.0, velocity_points + outlier_points + engagement_points + relevance_points), 1)
        analysis.update(
            {
                "derived": True,
                "baseline_views_per_day": round(baseline, 2),
                "outlier_multiplier": round(outlier, 2),
                "engagement_rate": round(engagement, 5),
                "opportunity_score": score,
                "disposition": "make_now" if score >= 65 else "watch" if score >= 45 else "archive",
            }
        )


def content_row(
    record: dict[str, Any],
    insight_by_content: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    creator = record.get("creator", {})
    content = record.get("content", {})
    metrics = record.get("public_metrics", {})
    transcript = record.get("transcript", {})
    analysis = record.get("analysis", {})
    provenance = record.get("provenance", {})
    platform = str(creator.get("platform") or "unknown")
    content_id = str(content.get("platform_content_id") or "")
    text = str(transcript.get("text") or "")
    key = f"{platform}:{content_id}"
    insight = (insight_by_content or {}).get(key, {})
    return {
        "content_key": key,
        "creator_id": creator.get("creator_id"),
        "creator": creator.get("display_name"),
        "role": creator.get("role"),
        "relevance_tier": creator.get("relevance_tier"),
        "platform": platform,
        "format": content.get("format"),
        "published_at": content.get("published_at"),
        "title": content.get("title"),
        "url": content.get("canonical_url"),
        "thumbnail_url": content.get("thumbnail_url"),
        "duration_seconds": content.get("duration_seconds"),
        "views": metrics.get("views"),
        "likes": metrics.get("likes"),
        "comments": metrics.get("comments"),
        "views_per_day": analysis.get("views_per_day"),
        "baseline_views_per_day": analysis.get("baseline_views_per_day"),
        "outlier_multiplier": analysis.get("outlier_multiplier"),
        "engagement_rate": analysis.get("engagement_rate"),
        "opportunity_score": analysis.get("opportunity_score"),
        "disposition": analysis.get("disposition"),
        "transcript_insight_id": insight.get("insight_id"),
        "transcript_analysis_status": insight.get("analysis_status"),
        "video_category": insight.get("video_category"),
        "topics": ", ".join(insight.get("topics") or analysis.get("topics") or []),
        "audience_problem": insight.get("audience_problem") or analysis.get("audience_problem"),
        "promise": insight.get("promise") or analysis.get("promise"),
        "mechanism": insight.get("mechanism") or analysis.get("mechanism"),
        "hook": insight.get("hook_summary") or analysis.get("hook"),
        "proof_style": insight.get("proof_style") or analysis.get("proof_style"),
        "adaptation_notes": insight.get("adaptation_notes") or analysis.get("adaptation_notes"),
        "transcript_status": transcript.get("status"),
        "transcript_language": transcript.get("language"),
        "transcript_word_count": transcript.get("word_count"),
        "transcript_excerpt": text[:500] if text else None,
        "retrieved_at": content.get("retrieved_at"),
        "metadata_provider": provenance.get("metadata_provider"),
        "transcript_provider": provenance.get("transcript_provider"),
        "run_id": provenance.get("run_id"),
    }


def transcript_queue(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    candidates = [
        row
        for row in rows
        if row.get("platform") == "youtube"
        and row.get("format") != "short"
        and (row.get("duration_seconds") in (None, "") or numeric(row.get("duration_seconds")) >= 180)
    ]
    candidates.sort(
        key=lambda row: (
            row.get("relevance_tier") == "tier_1",
            row.get("transcript_status") == "available",
            numeric(row.get("opportunity_score")),
        ),
        reverse=True,
    )
    return [
        {
            "content_key": row["content_key"],
            "creator": row.get("creator"),
            "title": row.get("title"),
            "url": row.get("url"),
            "priority": index,
            "status": row.get("transcript_status"),
            "language": row.get("transcript_language"),
            "provider": row.get("transcript_provider") or "yt-dlp-captions",
            "word_count": row.get("transcript_word_count"),
            "excerpt": row.get("transcript_excerpt"),
            "selected_reason": (
                f"{row.get('relevance_tier') or 'unranked'} substantial YouTube candidate; "
                f"opportunity score {row.get('opportunity_score')}"
            ),
            "last_attempt_at": row.get("retrieved_at"),
        }
        for index, row in enumerate(candidates[:limit], start=1)
    ]


def creator_rows(watchlist: Any) -> list[dict[str, Any]]:
    if not isinstance(watchlist, dict) or not isinstance(watchlist.get("creators"), list):
        return []
    rows: list[dict[str, Any]] = []
    for creator in watchlist["creators"]:
        if not isinstance(creator, dict):
            continue
        row = copy.deepcopy(creator)
        handles = row.pop("platform_handles", {})
        if isinstance(handles, dict):
            for platform in ("youtube", "instagram", "x", "threads", "linkedin", "tiktok"):
                value = handles.get(platform)
                if isinstance(value, dict):
                    row[f"{platform}_handle"] = value.get("handle") or value.get("url")
                    row[f"{platform}_verification"] = value.get("verification")
                elif value is not None:
                    row[f"{platform}_handle"] = value
        rows.append(row)
    return rows


def read_runs(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def projection_digest(rows: list[dict[str, Any]]) -> str:
    canonical = json.dumps(
        rows,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--records", required=True, type=Path)
    result.add_argument("--watchlist", required=True, type=Path)
    result.add_argument("--ideas", type=Path)
    result.add_argument(
        "--editorial-system",
        type=Path,
        help="Compiled output from manage_editorial_system.py; overrides --ideas and enriches content rows",
    )
    result.add_argument("--discovery", type=Path)
    result.add_argument("--runs", type=Path)
    result.add_argument("--scored-records-output", required=True, type=Path)
    result.add_argument("--output", required=True, type=Path)
    result.add_argument("--transcript-queue-size", type=int, default=10)
    result.add_argument("--now", help="ISO-8601 scoring time; defaults to current UTC")
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        if arguments.transcript_queue_size < 1 or arguments.transcript_queue_size > 25:
            raise IntelligenceError("transcript-queue-size must be between 1 and 25")
        now = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
        scored_payload, records = records_from(load_json(arguments.records))
        annotate(records, now)
        scored_payload["records"] = records
        scored_payload["scored_at"] = iso(now)
        atomic_write(arguments.scored_records_output, scored_payload)

        editorial = load_json(arguments.editorial_system) if arguments.editorial_system else {}
        if editorial and not isinstance(editorial, dict):
            raise IntelligenceError("editorial-system input must be an object")
        transcript_insights = [
            copy.deepcopy(row)
            for row in editorial.get("transcript_insights", [])
            if isinstance(row, dict)
        ]
        hook_rows = [copy.deepcopy(row) for row in editorial.get("hooks", []) if isinstance(row, dict)]
        script_decisions = [
            copy.deepcopy(row)
            for row in editorial.get("script_decisions", [])
            if isinstance(row, dict)
        ]
        channel_performance = [
            copy.deepcopy(row)
            for row in editorial.get("channel_performance", [])
            if isinstance(row, dict)
        ]
        editorial_learnings = [
            copy.deepcopy(row)
            for row in editorial.get("editorial_learnings", [])
            if isinstance(row, dict)
        ]
        insight_by_content: dict[str, dict[str, Any]] = {}
        for insight in transcript_insights:
            key = str(insight.get("content_key") or "")
            if not key:
                continue
            previous = insight_by_content.get(key)
            if previous is None or (
                previous.get("analysis_status") != "reviewed"
                and insight.get("analysis_status") == "reviewed"
            ):
                insight_by_content[key] = insight
        canonical_rows = [content_row(record, insight_by_content) for record in records]
        discovery_payload = load_json(arguments.discovery) if arguments.discovery else {"rows": []}
        discovery_rows = (
            [copy.deepcopy(row) for row in discovery_payload.get("rows", []) if isinstance(row, dict)]
            if isinstance(discovery_payload, dict)
            else []
        )
        canonical_keys = {str(row.get("content_key")) for row in canonical_rows}
        discovery_rows = [
            row for row in discovery_rows if str(row.get("content_key")) not in canonical_keys
        ]
        rows = canonical_rows + discovery_rows
        rows.sort(
            key=lambda row: max(
                numeric(row.get("opportunity_score")),
                numeric(row.get("discovery_score")),
            ),
            reverse=True,
        )
        watchlist = load_json(arguments.watchlist)
        ideas = (
            editorial
            if arguments.editorial_system
            else load_json(arguments.ideas) if arguments.ideas else {"ideas": []}
        )
        idea_rows = [copy.deepcopy(row) for row in ideas.get("ideas", []) if isinstance(row, dict)]
        creators = creator_rows(watchlist)
        platforms = sorted({str(row.get("platform")) for row in rows if row.get("platform")})
        run_rows = read_runs(arguments.runs)
        queue_rows = transcript_queue(canonical_rows, arguments.transcript_queue_size)
        projections = {
            "Creators": creators,
            "Content": rows,
            "Transcript Queue": queue_rows,
            "Transcript Insights": transcript_insights,
            "Hook Bank": hook_rows,
            "Ideas": idea_rows,
            "Script Decisions": script_decisions,
            "Channel Performance": channel_performance,
            "Editorial Learnings": editorial_learnings,
            "Runs": run_rows,
        }
        export = {
            "schema_version": 2,
            "generated_at": iso(now),
            "dashboard": {
                "active_creators": sum(1 for row in creators if row.get("active") is True),
                "content_in_window": len(rows),
                "platforms_with_content": len(platforms),
                "platforms": platforms,
                "available_transcripts": sum(1 for row in rows if row.get("transcript_status") == "available"),
                "make_now_candidates": sum(1 for row in rows if row.get("disposition") == "make_now"),
                "idea_count": len(idea_rows),
                "reviewed_transcript_insights": sum(
                    1 for row in transcript_insights if row.get("analysis_status") == "reviewed"
                ),
                "active_hooks": sum(1 for row in hook_rows if row.get("status") == "active"),
                "evidence_ready_ideas": sum(1 for row in idea_rows if row.get("evidence_ready") is True),
                "script_decisions": len(script_decisions),
                "performance_checkpoints": len(channel_performance),
                "approved_editorial_learnings": sum(
                    1 for row in editorial_learnings if row.get("status") == "approved"
                ),
                "paid_cost_usd": sum(numeric(row.get("cost_usd")) for row in run_rows),
            },
            "creators": creators,
            "content": rows,
            "transcript_queue": queue_rows,
            "transcript_insights": transcript_insights,
            "hook_bank": hook_rows,
            "ideas": idea_rows,
            "script_decisions": script_decisions,
            "channel_performance": channel_performance,
            "editorial_learnings": editorial_learnings,
            "runs": run_rows,
            "projection_manifest": {
                "schema_version": 1,
                "export_generated_at": iso(now),
                "tabs": {
                    name: {
                        "row_count": len(tab_rows),
                        "sha256": projection_digest(tab_rows),
                    }
                    for name, tab_rows in projections.items()
                },
            },
        }
        atomic_write(arguments.output, export)
        print(
            json.dumps(
                {
                    "ok": True,
                    "output": str(arguments.output.expanduser().resolve()),
                    "scored_records_output": str(arguments.scored_records_output.expanduser().resolve()),
                    "creators": len(creators),
                    "content": len(rows),
                    "discovery_content": len(discovery_rows),
                    "transcript_queue": len(export["transcript_queue"]),
                    "transcript_insights": len(transcript_insights),
                    "hooks": len(hook_rows),
                    "ideas": len(idea_rows),
                    "script_decisions": len(script_decisions),
                    "performance_checkpoints": len(channel_performance),
                    "editorial_learnings": len(editorial_learnings),
                },
                sort_keys=True,
            )
        )
        return 0
    except (IntelligenceError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
