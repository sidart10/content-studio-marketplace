#!/usr/bin/env python3
"""Validate recording-session synchronization metadata against the source inventory."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))


import argparse
import json
import sys
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sync_map", type=Path)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    sync_path = args.sync_map.expanduser().resolve()
    inventory_path = args.inventory.expanduser().resolve()
    sync_map = json.loads(sync_path.read_text(encoding="utf-8"))
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    project = inventory_path.parent.parent
    sources = {item["source_id"]: item for item in inventory.get("sources", [])}
    errors = []
    session_ids = set()
    if sync_map.get("project") != inventory.get("project"):
        errors.append({"code": "project_mismatch", "location": "project"})
    for index, session in enumerate(sync_map.get("sessions", [])):
        location = f"sessions[{index}]"
        session_id = session.get("session_id")
        if not session_id or session_id in session_ids:
            errors.append({"code": "duplicate_session_id", "location": location})
        session_ids.add(session_id)
        reference = session.get("reference_source_id")
        primary_audio = session.get("primary_audio_source_id")
        if reference not in sources:
            errors.append({"code": "unknown_reference_source", "location": location})
        if primary_audio not in sources:
            errors.append({"code": "unknown_primary_audio", "location": location})
        elif not sources[primary_audio].get("metadata", {}).get("has_audio"):
            errors.append({"code": "primary_audio_stream_missing", "location": location})
        member_ids = set()
        for member_index, member in enumerate(session.get("sources", [])):
            member_location = f"{location}.sources[{member_index}]"
            source_id = member.get("source_id")
            if source_id not in sources:
                errors.append({"code": "unknown_session_source", "location": member_location})
            if source_id in member_ids:
                errors.append({"code": "duplicate_session_source", "location": member_location})
            member_ids.add(source_id)
            if not isinstance(member.get("timeline_offset_s"), (int, float)):
                errors.append({"code": "invalid_timeline_offset", "location": member_location})
            if not isinstance(member.get("drift_ppm", 0), (int, float)):
                errors.append({"code": "invalid_drift", "location": member_location})
            if member.get("confidence") not in {"unverified", "reviewed", "confirmed"}:
                errors.append({"code": "invalid_confidence", "location": member_location})
        if reference not in member_ids or primary_audio not in member_ids:
            errors.append({"code": "required_source_not_in_session", "location": location})
        proof = session.get("proof_path")
        if session.get("status") in {"approved", "confirmed"} and (not proof or not (project / proof).is_file()):
            errors.append({"code": "approved_sync_missing_proof", "location": location})
    if not sync_map.get("sessions"):
        errors.append({"code": "missing_sessions", "location": "sessions"})
    report = {
        "schema_version": 1,
        "passed": not errors,
        "sync_map": str(sync_path),
        "inventory": str(inventory_path),
        "errors": errors,
    }
    report_path = (args.report or project / "edit/verification/sync-map-validation.json").resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": not errors, "errors": len(errors), "report": str(report_path)}))
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
