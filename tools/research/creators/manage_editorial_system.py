#!/usr/bin/env python3
"""Manage transcript, insight, hook, idea, and approval state for creator research."""

from __future__ import annotations

import argparse
import json
import os
import sys
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from typing import Any


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import atomic_write_json, iso, parse_utc  # noqa: E402


class EditorialSystemError(ValueError):
    """Raised when editorial state would become incomplete or inconsistent."""


def parse_time(value: str) -> datetime:
    return parse_utc(value, EditorialSystemError)


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EditorialSystemError(f"cannot read JSON: {path}") from exc


def atomic_write(path: Path, payload: Any) -> None:
    atomic_write_json(path, payload, ensure_ascii=False)


def records_from(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if not isinstance(payload, dict):
        raise EditorialSystemError("records input must be an object or array")
    records = payload.get("records")
    if isinstance(records, list):
        return [row for row in records if isinstance(row, dict)]
    if isinstance(records, dict):
        return [row for row in records.values() if isinstance(row, dict)]
    raise EditorialSystemError("records input must contain records")


def content_key(record: dict[str, Any]) -> str:
    creator = record.get("creator", {})
    content = record.get("content", {})
    platform = str(creator.get("platform") or "").strip()
    identifier = str(content.get("platform_content_id") or "").strip()
    if not platform or not identifier:
        raise EditorialSystemError("transcript record is missing platform identity")
    return f"{platform}:{identifier}"


def transcript_filename(key: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", key.replace(":", "__")).strip("-")
    if not safe:
        raise EditorialSystemError(f"invalid content key for transcript path: {key}")
    return f"{safe}.json"


def require_fields(row: dict[str, Any], fields: tuple[str, ...], label: str) -> None:
    missing = [field for field in fields if row.get(field) in (None, "", [])]
    if missing:
        raise EditorialSystemError(f"{label} missing required fields: {', '.join(missing)}")


def command_sync_transcripts(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    transcripts_dir = state / "transcripts"
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    now = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
    if arguments.retention_days < 1:
        raise EditorialSystemError("retention-days must be positive")
    expires_at = now + timedelta(days=arguments.retention_days)

    index_path = transcripts_dir / "index.json"
    existing_index = load_json(index_path) if index_path.exists() else {"transcripts": []}
    registry = {
        str(row.get("content_key")): dict(row)
        for row in existing_index.get("transcripts", [])
        if isinstance(row, dict) and row.get("content_key")
    }
    stored: list[dict[str, Any]] = []
    for record in records_from(load_json(arguments.records)):
        transcript = record.get("transcript", {})
        text = str(transcript.get("text") or "").strip()
        if transcript.get("status") != "available" or not text:
            continue
        key = content_key(record)
        creator = record.get("creator", {})
        content = record.get("content", {})
        provenance = record.get("provenance", {})
        path = transcripts_dir / transcript_filename(key)
        entry = {
            "schema_version": 1,
            "content_key": key,
            "platform": creator.get("platform"),
            "platform_content_id": content.get("platform_content_id"),
            "creator_id": creator.get("creator_id"),
            "creator": creator.get("display_name"),
            "title": content.get("title"),
            "url": content.get("canonical_url"),
            "published_at": content.get("published_at"),
            "duration_seconds": content.get("duration_seconds"),
            "language": transcript.get("language"),
            "text": text,
            "word_count": int(transcript.get("word_count") or len(text.split())),
            "provider": provenance.get("transcript_provider") or "unknown",
            "retrieved_at": transcript.get("retrieved_at") or iso(now),
            "retention": {
                "policy": "raw_transcript_rolling_window",
                "stored_at": iso(now),
                "expires_at": iso(expires_at),
            },
        }
        atomic_write(path, entry)
        metadata = {key: value for key, value in entry.items() if key != "text"} | {
            "path": path.name,
            "raw_status": "available",
        }
        registry[key] = metadata
        stored.append(metadata)

    pruned = 0
    for key, metadata in registry.items():
        raw_path = metadata.get("path")
        if not raw_path:
            continue
        path = transcripts_dir / str(raw_path)
        if not path.exists():
            metadata["path"] = None
            metadata["raw_status"] = "expired"
            continue
        try:
            existing = load_json(path)
            expiry = parse_time(str(existing.get("retention", {}).get("expires_at")))
        except EditorialSystemError:
            continue
        if expiry <= now:
            path.unlink()
            metadata["path"] = None
            metadata["raw_status"] = "expired"
            pruned += 1

    indexed = sorted(registry.values(), key=lambda row: str(row.get("content_key")))
    index = {
        "schema_version": 1,
        "updated_at": iso(now),
        "retention_days": arguments.retention_days,
        "transcripts": indexed,
    }
    atomic_write(index_path, index)
    return {
        "ok": True,
        "stored": len(stored),
        "indexed": len(indexed),
        "pruned": pruned,
        "index": str(index_path),
    }


def list_payload(path: Path, key: str) -> list[dict[str, Any]]:
    payload = load_json(path)
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        raise EditorialSystemError(f"{path} must contain a {key} array")
    return [row for row in payload[key] if isinstance(row, dict)]


def unique_by(rows: list[dict[str, Any]], key: str, label: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        identifier = str(row.get(key) or "").strip()
        if not identifier:
            raise EditorialSystemError(f"{label} missing {key}")
        if identifier in result:
            raise EditorialSystemError(f"duplicate {label} id: {identifier}")
        result[identifier] = row
    return result


def state_array(state: Path, filename: str, key: str) -> tuple[Path, dict[str, Any], list[dict[str, Any]]]:
    path = state / filename
    payload = load_json(path) if path.exists() else {"schema_version": 1, key: []}
    rows = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise EditorialSystemError(f"{path} must contain a {key} array")
    return path, payload, [row for row in rows if isinstance(row, dict)]


def record_idempotent(
    *,
    state: Path,
    filename: str,
    key: str,
    id_field: str,
    record: dict[str, Any],
) -> dict[str, Any]:
    path, payload, rows = state_array(state, filename, key)
    identifier = str(record.get(id_field) or "").strip()
    existing = next((row for row in rows if row.get(id_field) == identifier), None)
    if existing is not None:
        if existing != record:
            raise EditorialSystemError(f"conflicting {id_field}: {identifier}")
        return {"ok": True, id_field: identifier, "recorded": False, "duplicate": True}
    rows.append(record)
    rows.sort(key=lambda row: (str(row.get("recorded_at") or row.get("measured_at") or ""), str(row.get(id_field))))
    payload[key] = rows
    atomic_write(path, payload)
    return {"ok": True, id_field: identifier, "recorded": True, "duplicate": False, "path": str(path)}


def command_record_script_decision(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    record = load_json(arguments.input)
    if not isinstance(record, dict):
        raise EditorialSystemError("script decision input must be an object")
    require_fields(
        record,
        (
            "decision_id",
            "project_slug",
            "video_category",
            "script_hash",
            "decision_type",
            "source",
            "status",
            "evidence_pointer",
            "reason_code",
            "reason_detail",
            "recorded_at",
        ),
        "script decision",
    )
    if not re.fullmatch(r"VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*", str(record["project_slug"])):
        raise EditorialSystemError("script decision project_slug must match VID-YYYY-MM-lowercase-kebab")
    if not re.fullmatch(r"[0-9a-f]{64}", str(record["script_hash"])):
        raise EditorialSystemError("script decision script_hash must be a lowercase SHA-256 digest")
    if record["decision_type"] not in {
        "voice_baseline",
        "preview_choice",
        "line_edit",
        "table_read",
        "script_lock",
        "final_spoken_comparison",
    }:
        raise EditorialSystemError(f"invalid script decision type: {record['decision_type']}")
    if record["source"] not in {
        "sid_approved_script",
        "sid_feedback",
        "table_read",
        "script_review",
        "final_spoken_transcript",
    }:
        raise EditorialSystemError(f"invalid script decision source: {record['source']}")
    if record["status"] not in {"observed", "accepted", "rejected"}:
        raise EditorialSystemError(f"invalid script decision status: {record['status']}")
    if not isinstance(record.get("voice_signal", False), bool):
        raise EditorialSystemError("script decision voice_signal must be boolean")
    record["recorded_at"] = iso(parse_time(str(record["recorded_at"])))
    record.setdefault("schema_version", 1)
    return record_idempotent(
        state=state,
        filename="script-decisions.json",
        key="script_decisions",
        id_field="decision_id",
        record=record,
    )


def finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool):
        raise EditorialSystemError(f"{label} must be numeric")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise EditorialSystemError(f"{label} must be numeric") from exc
    if result != result or result in {float("inf"), float("-inf")}:
        raise EditorialSystemError(f"{label} must be finite")
    return result


def command_record_performance(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    record = load_json(arguments.input)
    if not isinstance(record, dict):
        raise EditorialSystemError("performance input must be an object")
    require_fields(
        record,
        (
            "performance_id",
            "project_slug",
            "youtube_video_id",
            "script_hash",
            "hook_id",
            "video_category",
            "checkpoint",
            "measured_at",
            "metrics",
            "source",
        ),
        "performance record",
    )
    if not re.fullmatch(r"VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*", str(record["project_slug"])):
        raise EditorialSystemError("performance project_slug must match VID-YYYY-MM-lowercase-kebab")
    if not re.fullmatch(r"[0-9a-f]{64}", str(record["script_hash"])):
        raise EditorialSystemError("performance script_hash must be a lowercase SHA-256 digest")
    if record["checkpoint"] not in {"24h", "7d", "28d", "manual"}:
        raise EditorialSystemError(f"invalid performance checkpoint: {record['checkpoint']}")
    metrics = record.get("metrics")
    if not isinstance(metrics, dict):
        raise EditorialSystemError("performance metrics must be an object")
    require_fields(
        metrics,
        (
            "views",
            "watch_time_minutes",
            "average_view_duration_seconds",
            "average_view_percentage",
            "subscribers_gained",
        ),
        "performance metrics",
    )
    for field, value in metrics.items():
        if value is None:
            continue
        number = finite_number(value, f"performance metric {field}")
        if number < 0:
            raise EditorialSystemError(f"performance metric {field} must be non-negative")
        if field in {"average_view_percentage", "impressions_click_through_rate"} and number > 100:
            raise EditorialSystemError(f"performance metric {field} must be between 0 and 100")
    points = record.get("retention_points", [])
    if not isinstance(points, list):
        raise EditorialSystemError("retention_points must be an array")
    previous_elapsed = -1.0
    for point in points:
        if not isinstance(point, dict):
            raise EditorialSystemError("retention point must be an object")
        require_fields(
            point,
            ("elapsed_video_time_ratio", "audience_watch_ratio"),
            "retention point",
        )
        elapsed = finite_number(point["elapsed_video_time_ratio"], "elapsed_video_time_ratio")
        audience = finite_number(point["audience_watch_ratio"], "audience_watch_ratio")
        if elapsed < 0 or elapsed > 1:
            raise EditorialSystemError("elapsed_video_time_ratio must be between 0 and 1")
        if elapsed <= previous_elapsed:
            raise EditorialSystemError("retention_points must be strictly ordered by elapsed ratio")
        if audience < 0:
            raise EditorialSystemError("audience_watch_ratio must be non-negative")
        if point.get("relative_retention_performance") is not None:
            relative = finite_number(
                point["relative_retention_performance"],
                "relative_retention_performance",
            )
            if relative < 0 or relative > 1:
                raise EditorialSystemError("relative_retention_performance must be between 0 and 1")
        previous_elapsed = elapsed
    source = record.get("source")
    if not isinstance(source, dict):
        raise EditorialSystemError("performance source must be an object")
    require_fields(source, ("provider", "retrieved_at"), "performance source")
    record["measured_at"] = iso(parse_time(str(record["measured_at"])))
    source["retrieved_at"] = iso(parse_time(str(source["retrieved_at"])))
    record.setdefault("schema_version", 1)
    record.setdefault("retention_points", [])
    return record_idempotent(
        state=state,
        filename="channel-performance.json",
        key="performance_records",
        id_field="performance_id",
        record=record,
    )


def command_record_learning(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    record = load_json(arguments.input)
    if not isinstance(record, dict):
        raise EditorialSystemError("learning input must be an object")
    require_fields(
        record,
        (
            "learning_id",
            "hypothesis",
            "evidence",
            "confidence",
            "applies_to_categories",
            "proposed_change",
            "status",
            "recorded_at",
        ),
        "editorial learning",
    )
    if record["status"] != "proposed":
        raise EditorialSystemError("new editorial learnings must start as proposed")
    if record["confidence"] not in {"low", "medium", "high"}:
        raise EditorialSystemError(f"invalid editorial learning confidence: {record['confidence']}")
    categories = record.get("applies_to_categories")
    if not isinstance(categories, list) or not all(isinstance(value, str) and value for value in categories):
        raise EditorialSystemError("applies_to_categories must be a non-empty string array")
    evidence = record.get("evidence")
    if not isinstance(evidence, dict):
        raise EditorialSystemError("editorial learning evidence must be an object")
    performance_ids = evidence.get("performance_ids", [])
    decision_ids = evidence.get("script_decision_ids", [])
    if not isinstance(performance_ids, list) or not isinstance(decision_ids, list):
        raise EditorialSystemError("editorial learning evidence IDs must be arrays")
    if not performance_ids and not decision_ids:
        raise EditorialSystemError("editorial learning requires performance or script-decision evidence")
    _, _, performance_rows = state_array(
        state,
        "channel-performance.json",
        "performance_records",
    )
    _, _, decision_rows = state_array(state, "script-decisions.json", "script_decisions")
    known_performance = {row.get("performance_id") for row in performance_rows}
    known_decisions = {row.get("decision_id") for row in decision_rows}
    missing_performance = [value for value in performance_ids if value not in known_performance]
    missing_decisions = [value for value in decision_ids if value not in known_decisions]
    if missing_performance or missing_decisions:
        raise EditorialSystemError(
            "editorial learning has unresolved evidence: "
            f"performance={missing_performance}, script_decisions={missing_decisions}"
        )
    proposed_change = record.get("proposed_change")
    if not isinstance(proposed_change, dict):
        raise EditorialSystemError("editorial learning proposed_change must be an object")
    require_fields(proposed_change, ("target", "description"), "editorial learning proposed_change")
    if proposed_change["target"] not in {
        "hook_bank",
        "voice_profile",
        "category_profile",
        "script_rubric",
        "pipeline",
    }:
        raise EditorialSystemError(f"invalid proposed change target: {proposed_change['target']}")
    record["recorded_at"] = iso(parse_time(str(record["recorded_at"])))
    record.setdefault("schema_version", 1)
    return record_idempotent(
        state=state,
        filename="editorial-learnings.json",
        key="learnings",
        id_field="learning_id",
        record=record,
    )


def command_approve_learning(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    path, payload, rows = state_array(state, "editorial-learnings.json", "learnings")
    target = next((row for row in rows if row.get("learning_id") == arguments.learning_id), None)
    if target is None:
        raise EditorialSystemError(f"unknown editorial learning: {arguments.learning_id}")
    approved_at = iso(parse_time(arguments.approved_at)) if arguments.approved_at else iso(datetime.now(timezone.utc))
    from tools.shared.workspace_layout import creator_profile

    profile = creator_profile()
    approver = str(arguments.approved_by or "").strip()
    allowed = {
        str(profile.get(k)).strip().lower()
        for k in ("creator_id", "name", "brand_id", "brand_name")
        if isinstance(profile.get(k), str) and profile.get(k).strip()
    }
    if profile["mode"] == "embedded":
        allowed.add("sid")
    ok_approver = bool(approver) and (approver.lower() in allowed if allowed else True)
    if not ok_approver:
        raise EditorialSystemError("editorial learnings require explicit creator approval")
    if target.get("status") == "approved":
        if target.get("approved_by") == arguments.approved_by and target.get("approved_at") == approved_at:
            return {
                "ok": True,
                "learning_id": arguments.learning_id,
                "status": "approved",
                "duplicate": True,
            }
        raise EditorialSystemError(f"editorial learning already approved: {arguments.learning_id}")
    if target.get("status") != "proposed":
        raise EditorialSystemError(f"editorial learning is not proposed: {arguments.learning_id}")
    target["status"] = "approved"
    target["approved_by"] = arguments.approved_by
    target["approved_at"] = approved_at
    payload["learnings"] = rows
    atomic_write(path, payload)
    return {
        "ok": True,
        "learning_id": arguments.learning_id,
        "status": "approved",
        "duplicate": False,
    }


def command_compile(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    transcript_index_path = state / "transcripts/index.json"
    transcript_index = load_json(transcript_index_path)
    transcripts = unique_by(transcript_index.get("transcripts", []), "content_key", "transcript")
    insights = list_payload(arguments.insights, "insights")
    hooks = list_payload(arguments.hooks, "hooks")
    ideas = list_payload(arguments.ideas, "ideas")
    profiles = load_json(arguments.category_profiles)
    categories = profiles.get("categories", {}) if isinstance(profiles, dict) else {}
    if not isinstance(categories, dict) or not categories:
        raise EditorialSystemError("category profiles must define categories")

    insight_map = unique_by(insights, "insight_id", "insight")
    for insight in insights:
        require_fields(
            insight,
            (
                "insight_id",
                "content_key",
                "analysis_status",
                "video_category",
                "audience_problem",
                "thesis",
                "hook_summary",
                "promise",
                "mechanism",
                "proof_style",
                "source_url",
            ),
            f"insight {insight.get('insight_id')}",
        )
        if insight["content_key"] not in transcripts:
            raise EditorialSystemError(
                f"insight {insight['insight_id']} references missing transcript {insight['content_key']}"
            )
        if insight["video_category"] not in categories:
            raise EditorialSystemError(
                f"insight {insight['insight_id']} uses unknown category {insight['video_category']}"
            )

    hook_map = unique_by(hooks, "hook_id", "hook")
    enriched_hooks: list[dict[str, Any]] = []
    for hook in hooks:
        require_fields(
            hook,
            (
                "hook_id",
                "archetype",
                "pattern",
                "why_it_works",
                "best_for_categories",
                "tone",
                "source_insight_ids",
                "source_content_keys",
                "copy_risk",
                "status",
            ),
            f"hook {hook.get('hook_id')}",
        )
        missing_insights = [identifier for identifier in hook["source_insight_ids"] if identifier not in insight_map]
        if missing_insights:
            raise EditorialSystemError(
                f"hook {hook['hook_id']} references missing insights: {', '.join(missing_insights)}"
            )
        unknown_categories = [value for value in hook["best_for_categories"] if value not in categories]
        if unknown_categories:
            raise EditorialSystemError(
                f"hook {hook['hook_id']} uses unknown categories: {', '.join(unknown_categories)}"
            )
        expected_content_keys = {
            insight_map[identifier]["content_key"] for identifier in hook["source_insight_ids"]
        }
        if set(hook["source_content_keys"]) != expected_content_keys:
            raise EditorialSystemError(
                f"hook {hook['hook_id']} source_content_keys do not match its source insights"
            )
        enriched = dict(hook)
        enriched["source_titles"] = [
            transcripts[insight_map[identifier]["content_key"]].get("title")
            for identifier in hook["source_insight_ids"]
        ]
        enriched_hooks.append(enriched)

    idea_map = unique_by(ideas, "idea_id", "idea")
    enriched_ideas: list[dict[str, Any]] = []
    for idea in ideas:
        require_fields(
            idea,
            (
                "idea_id",
                "title",
                "status",
                "disposition",
                "video_category",
                "audience_tension",
                "proposed_angle",
                "unique_mechanism_or_proof",
                "why_now",
                "transcript_insight_ids",
                "hook_ids",
                "source_content_keys",
                "source_urls",
                "copy_risk",
            ),
            f"idea {idea.get('idea_id')}",
        )
        if idea["video_category"] not in categories:
            raise EditorialSystemError(
                f"idea {idea['idea_id']} uses unknown category {idea['video_category']}"
            )
        missing_insights = [identifier for identifier in idea["transcript_insight_ids"] if identifier not in insight_map]
        missing_hooks = [identifier for identifier in idea["hook_ids"] if identifier not in hook_map]
        if missing_insights or missing_hooks:
            raise EditorialSystemError(
                f"idea {idea['idea_id']} has unresolved references: "
                f"insights={missing_insights}, hooks={missing_hooks}"
            )
        expected_content_keys = {
            insight_map[identifier]["content_key"] for identifier in idea["transcript_insight_ids"]
        }
        if set(idea["source_content_keys"]) != expected_content_keys:
            raise EditorialSystemError(
                f"idea {idea['idea_id']} source_content_keys do not match its transcript insights"
            )
        enriched = dict(idea)
        enriched["evidence_ready"] = bool(idea["transcript_insight_ids"]) and all(
            insight_map[identifier].get("analysis_status") == "reviewed"
            for identifier in idea["transcript_insight_ids"]
        )
        enriched_ideas.append(enriched)

    _, _, script_decisions = state_array(state, "script-decisions.json", "script_decisions")
    decision_map = unique_by(script_decisions, "decision_id", "script decision")
    for decision in script_decisions:
        if decision.get("video_category") not in categories:
            raise EditorialSystemError(
                f"script decision {decision['decision_id']} uses unknown category {decision.get('video_category')}"
            )
        linked_idea = decision.get("idea_id")
        if linked_idea and linked_idea not in idea_map:
            raise EditorialSystemError(
                f"script decision {decision['decision_id']} references missing idea {linked_idea}"
            )

    _, _, performance_records = state_array(
        state,
        "channel-performance.json",
        "performance_records",
    )
    performance_map = unique_by(performance_records, "performance_id", "performance record")
    for performance in performance_records:
        if performance.get("video_category") not in categories:
            raise EditorialSystemError(
                f"performance {performance['performance_id']} uses unknown category {performance.get('video_category')}"
            )
        linked_idea = performance.get("idea_id")
        linked_hook = performance.get("hook_id")
        if linked_idea and linked_idea not in idea_map:
            raise EditorialSystemError(
                f"performance {performance['performance_id']} references missing idea {linked_idea}"
            )
        if linked_hook and linked_hook not in hook_map:
            raise EditorialSystemError(
                f"performance {performance['performance_id']} references missing hook {linked_hook}"
            )

    _, _, editorial_learnings = state_array(state, "editorial-learnings.json", "learnings")
    learning_map = unique_by(editorial_learnings, "learning_id", "editorial learning")
    for learning in editorial_learnings:
        evidence = learning.get("evidence", {})
        missing_performance = [
            identifier
            for identifier in evidence.get("performance_ids", [])
            if identifier not in performance_map
        ]
        missing_decisions = [
            identifier
            for identifier in evidence.get("script_decision_ids", [])
            if identifier not in decision_map
        ]
        if missing_performance or missing_decisions:
            raise EditorialSystemError(
                f"editorial learning {learning['learning_id']} has unresolved evidence: "
                f"performance={missing_performance}, script_decisions={missing_decisions}"
            )

    generated_at = iso(datetime.now(timezone.utc))
    editorial = {
        "schema_version": 2,
        "generated_at": generated_at,
        "transcript_registry": transcript_index,
        "transcript_insights": insights,
        "hooks": enriched_hooks,
        "ideas": enriched_ideas,
        "script_decisions": script_decisions,
        "channel_performance": performance_records,
        "editorial_learnings": editorial_learnings,
        "category_profiles": profiles,
    }
    atomic_write(state / "transcript-insights.json", {"schema_version": 1, "insights": insights})
    atomic_write(state / "hook-bank.json", {"schema_version": 1, "hooks": enriched_hooks})
    atomic_write(state / "ideas.json", {"schema_version": 1, "ideas": enriched_ideas})
    atomic_write(arguments.output, editorial)
    return {
        "ok": True,
        "insights": len(insight_map),
        "hooks": len(hook_map),
        "ideas": len(idea_map),
        "script_decisions": len(decision_map),
        "performance_records": len(performance_map),
        "editorial_learnings": len(learning_map),
    }


def command_approve_idea(arguments: argparse.Namespace) -> dict[str, Any]:
    state = arguments.state_dir.expanduser().resolve()
    if not re.fullmatch(r"VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*", arguments.project_slug):
        raise EditorialSystemError("project-slug must match VID-YYYY-MM-lowercase-kebab")
    approved_at = iso(parse_time(arguments.approved_at)) if arguments.approved_at else iso(datetime.now(timezone.utc))
    idea_path = state / "ideas.json"
    idea_payload = load_json(idea_path)
    ideas = idea_payload.get("ideas", [])
    target = next((row for row in ideas if row.get("idea_id") == arguments.idea_id), None)
    if target is None:
        raise EditorialSystemError(f"unknown idea: {arguments.idea_id}")
    if target.get("evidence_ready") is not True:
        raise EditorialSystemError(f"idea is not evidence-ready: {arguments.idea_id}")
    target["status"] = "approved"
    target["target_video_project"] = arguments.project_slug
    target["approved_at"] = approved_at
    atomic_write(idea_path, idea_payload)

    insights_payload = load_json(state / "transcript-insights.json")
    hooks_payload = load_json(state / "hook-bank.json")
    insight_ids = set(target.get("transcript_insight_ids", []))
    hook_ids = set(target.get("hook_ids", []))
    handoff = {
        "schema_version": 1,
        "created_at": approved_at,
        "idea": target,
        "transcript_insights": [
            row for row in insights_payload.get("insights", []) if row.get("insight_id") in insight_ids
        ],
        "hooks": [row for row in hooks_payload.get("hooks", []) if row.get("hook_id") in hook_ids],
        "project_slug": arguments.project_slug,
        "next_stage": "new_video_project",
    }
    handoff_path = state / "handoffs" / f"{arguments.idea_id}.json"
    atomic_write(handoff_path, handoff)
    return {
        "ok": True,
        "idea_id": arguments.idea_id,
        "status": "approved",
        "project_slug": arguments.project_slug,
        "handoff": str(handoff_path),
    }


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    subparsers = result.add_subparsers(dest="command", required=True)

    sync = subparsers.add_parser("sync-transcripts", help="Store available transcripts as retained source records")
    sync.add_argument("--records", required=True, type=Path)
    sync.add_argument("--state-dir", required=True, type=Path)
    sync.add_argument("--retention-days", type=int, default=30)
    sync.add_argument("--now")

    compile_command = subparsers.add_parser("compile", help="Validate and compile editorial intelligence")
    compile_command.add_argument("--state-dir", required=True, type=Path)
    compile_command.add_argument("--insights", required=True, type=Path)
    compile_command.add_argument("--hooks", required=True, type=Path)
    compile_command.add_argument("--ideas", required=True, type=Path)
    compile_command.add_argument("--category-profiles", required=True, type=Path)
    compile_command.add_argument("--output", required=True, type=Path)

    approve = subparsers.add_parser("approve-idea", help="Create the approved idea-to-project handoff")
    approve.add_argument("--state-dir", required=True, type=Path)
    approve.add_argument("--idea-id", required=True)
    approve.add_argument("--project-slug", required=True)
    approve.add_argument("--approved-at")

    decision = subparsers.add_parser(
        "record-script-decision",
        help="Record a durable Sid feedback, table-read, or script voice decision",
    )
    decision.add_argument("--state-dir", required=True, type=Path)
    decision.add_argument("--input", required=True, type=Path)

    performance = subparsers.add_parser(
        "record-performance",
        help="Record one owned-channel YouTube analytics checkpoint",
    )
    performance.add_argument("--state-dir", required=True, type=Path)
    performance.add_argument("--input", required=True, type=Path)

    learning = subparsers.add_parser(
        "record-learning",
        help="Record a proposed evidence-linked editorial learning",
    )
    learning.add_argument("--state-dir", required=True, type=Path)
    learning.add_argument("--input", required=True, type=Path)

    approve_learning = subparsers.add_parser(
        "approve-learning",
        help="Approve one proposed editorial learning after Sid review",
    )
    approve_learning.add_argument("--state-dir", required=True, type=Path)
    approve_learning.add_argument("--learning-id", required=True)
    approve_learning.add_argument("--approved-by", required=True)
    approve_learning.add_argument("--approved-at")
    return result


def main() -> int:
    arguments = parser().parse_args()
    try:
        if arguments.command == "sync-transcripts":
            output = command_sync_transcripts(arguments)
        elif arguments.command == "compile":
            output = command_compile(arguments)
        elif arguments.command == "approve-idea":
            output = command_approve_idea(arguments)
        elif arguments.command == "record-script-decision":
            output = command_record_script_decision(arguments)
        elif arguments.command == "record-performance":
            output = command_record_performance(arguments)
        elif arguments.command == "record-learning":
            output = command_record_learning(arguments)
        else:
            output = command_approve_learning(arguments)
        print(json.dumps(output, sort_keys=True))
        return 0
    except (EditorialSystemError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
