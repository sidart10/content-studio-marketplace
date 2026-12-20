#!/usr/bin/env python3
"""Verify editorial export freshness, projection receipts, schedules, and connections."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from typing import Any


TAB_KEYS = {
    "Creators": "creators",
    "Content": "content",
    "Transcript Queue": "transcript_queue",
    "Transcript Insights": "transcript_insights",
    "Hook Bank": "hook_bank",
    "Ideas": "ideas",
    "Script Decisions": "script_decisions",
    "Channel Performance": "channel_performance",
    "Editorial Learnings": "editorial_learnings",
    "Runs": "runs",
}


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import parse_utc  # noqa: E402


class ReadinessError(ValueError):
    """Raised when readiness inputs cannot be interpreted."""


def load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.expanduser().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReadinessError(f"cannot read JSON: {path}") from exc
    if not isinstance(payload, dict):
        raise ReadinessError(f"JSON input must be an object: {path}")
    return payload


def parse_time(value: str) -> datetime:
    return parse_utc(value, ReadinessError)


def digest(rows: list[Any]) -> str:
    canonical = json.dumps(
        rows,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--intelligence-export", required=True, type=Path)
    result.add_argument("--routine", required=True, type=Path)
    result.add_argument("--sheet-receipt", required=True, type=Path)
    result.add_argument("--connection-readiness", required=True, type=Path)
    result.add_argument("--now", help="ISO-8601 verification time; defaults to current UTC")
    result.add_argument("--max-export-age-hours", type=float, default=72.0)
    result.add_argument("--require-active-schedules", action="store_true")
    return result


def verify(arguments: argparse.Namespace) -> dict[str, Any]:
    if arguments.max_export_age_hours <= 0:
        raise ReadinessError("max-export-age-hours must be positive")
    export = load_json(arguments.intelligence_export)
    routine = load_json(arguments.routine)
    receipt = load_json(arguments.sheet_receipt)
    readiness = load_json(arguments.connection_readiness)
    now = parse_time(arguments.now) if arguments.now else datetime.now(timezone.utc)
    errors: list[str] = []
    warnings: list[str] = []

    generated_at_value = export.get("generated_at")
    if not generated_at_value:
        errors.append("export_missing_generated_at")
        generated_at = None
        age_hours = None
    else:
        generated_at = parse_time(str(generated_at_value))
        age_hours = max(0.0, (now - generated_at).total_seconds() / 3600)
        if age_hours > arguments.max_export_age_hours:
            errors.append("export_stale")

    arrays: dict[str, list[Any]] = {}
    for tab, key in TAB_KEYS.items():
        value = export.get(key)
        if not isinstance(value, list):
            errors.append(f"export_missing_array:{key}")
            arrays[tab] = []
        else:
            arrays[tab] = value

    dashboard = export.get("dashboard")
    if not isinstance(dashboard, dict):
        errors.append("export_missing_dashboard")
        dashboard = {}
    expected_counts = {
        "active_creators": sum(
            1 for row in arrays["Creators"] if isinstance(row, dict) and row.get("active") is True
        ),
        "content_in_window": len(arrays["Content"]),
        "reviewed_transcript_insights": sum(
            1
            for row in arrays["Transcript Insights"]
            if isinstance(row, dict) and row.get("analysis_status") == "reviewed"
        ),
        "active_hooks": sum(
            1
            for row in arrays["Hook Bank"]
            if isinstance(row, dict) and row.get("status") == "active"
        ),
        "evidence_ready_ideas": sum(
            1
            for row in arrays["Ideas"]
            if isinstance(row, dict) and row.get("evidence_ready") is True
        ),
        "script_decisions": len(arrays["Script Decisions"]),
        "performance_checkpoints": len(arrays["Channel Performance"]),
        "approved_editorial_learnings": sum(
            1
            for row in arrays["Editorial Learnings"]
            if isinstance(row, dict) and row.get("status") == "approved"
        ),
    }
    for field, expected in expected_counts.items():
        if field in dashboard and dashboard.get(field) != expected:
            errors.append(f"dashboard_count_mismatch:{field}")

    manifest = export.get("projection_manifest")
    manifest_tabs = manifest.get("tabs") if isinstance(manifest, dict) else None
    if not isinstance(manifest_tabs, dict):
        errors.append("projection_manifest_missing_tabs")
        manifest_tabs = {}
    receipt_tabs = receipt.get("tabs")
    if not isinstance(receipt_tabs, dict):
        errors.append("sheet_receipt_missing_tabs")
        receipt_tabs = {}
    if receipt.get("export_generated_at") != export.get("generated_at"):
        errors.append("sheet_receipt_wrong_export")
    for tab, rows in arrays.items():
        actual = {"row_count": len(rows), "sha256": digest(rows)}
        projected = manifest_tabs.get(tab)
        synced = receipt_tabs.get(tab)
        if projected != actual:
            errors.append(f"projection_manifest_mismatch:{tab}")
        if synced != actual:
            errors.append(f"sheet_projection_mismatch:{tab}")

    cadence = routine.get("cadence")
    if not isinstance(cadence, dict) or not cadence:
        errors.append("routine_missing_cadence")
    else:
        for name, config in cadence.items():
            status = config.get("status") if isinstance(config, dict) else None
            if arguments.require_active_schedules and status != "active":
                errors.append(f"schedule_not_active:{name}")
            elif not arguments.require_active_schedules and status not in {"active", "ready_for_scheduler"}:
                errors.append(f"schedule_invalid_status:{name}")

    connections = readiness.get("connections")
    if not isinstance(connections, list):
        errors.append("connection_readiness_missing_connections")
        connections = []
    for connection in connections:
        if not isinstance(connection, dict) or not connection.get("id"):
            errors.append("invalid_connection_record")
            continue
        identifier = str(connection["id"])
        status = connection.get("status")
        if connection.get("required") is True and status != "ready":
            errors.append(f"required_connection_not_ready:{identifier}")
        elif connection.get("required") is not True and status != "ready":
            warnings.append(f"optional_connection_unverified:{identifier}")

    return {
        "passed": not errors,
        "errors": sorted(set(errors)),
        "warnings": sorted(set(warnings)),
        "freshness": {
            "generated_at": generated_at_value,
            "verified_at": now.isoformat().replace("+00:00", "Z"),
            "age_hours": round(age_hours, 3) if age_hours is not None else None,
            "max_age_hours": arguments.max_export_age_hours,
        },
        "sheet": {
            "spreadsheet_id": receipt.get("spreadsheet_id"),
            "synced_at": receipt.get("synced_at"),
            "tabs_verified": len(arrays),
        },
        "connections_checked": len(connections),
    }


def main() -> int:
    arguments = parser().parse_args()
    try:
        result = verify(arguments)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["passed"] else 1
    except ReadinessError as exc:
        print(json.dumps({"passed": False, "errors": [str(exc)], "warnings": []}, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
