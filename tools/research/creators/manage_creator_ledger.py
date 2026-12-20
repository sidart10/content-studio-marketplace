#!/usr/bin/env python3
"""Maintain an idempotent, retention-bounded creator-content ledger.

This script performs local state management only. It makes no network calls and
never reads provider credentials.
"""

from __future__ import annotations

import argparse
import copy
import fcntl
import json
import os
import sys
import tempfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from typing import Any, Iterator


SCHEMA_VERSION = 1
PLATFORMS = {"youtube", "instagram", "x", "threads", "linkedin", "tiktok"}
TRANSCRIPT_STATES = {
    "available",
    "unavailable",
    "disabled",
    "not_found",
    "not_requested",
    "provider_error",
}


if not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.io import iso  # noqa: E402


class LedgerError(ValueError):
    """Raised when ledger input or state violates the contract."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_time(value: str, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise LedgerError(f"{field} must be a non-empty ISO-8601 timestamp")
    candidate = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError as exc:
        raise LedgerError(f"{field} is not valid ISO-8601: {value}") from exc
    if parsed.tzinfo is None:
        raise LedgerError(f"{field} must include a timezone: {value}")
    return parsed.astimezone(timezone.utc)


def state_path(raw: str) -> Path:
    return Path(raw).expanduser().resolve()


@contextmanager
def locked(root: Path) -> Iterator[None]:
    root.mkdir(parents=True, exist_ok=True)
    with (root / "ledger.lock").open("a+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return copy.deepcopy(default)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise LedgerError(f"corrupt JSON state: {path}") from exc
    if not isinstance(payload, dict):
        raise LedgerError(f"state must be an object: {path}")
    return payload


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LedgerError(f"corrupt JSONL state: {path}:{number}") from exc
        if not isinstance(row, dict):
            raise LedgerError(f"JSONL row must be an object: {path}:{number}")
        rows.append(row)
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, sort_keys=True) + "\n")
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def empty_current() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "updated_at": None, "records": {}}


def require_object(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise LedgerError(f"{field} must be an object")
    return value


def require_string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise LedgerError(f"{field} must be a non-empty string")
    return value.strip()


def normalize_record(raw: Any, run_id: str, provider: str) -> tuple[str, dict[str, Any]]:
    record = copy.deepcopy(require_object(raw, "record"))
    if record.get("schema_version") != SCHEMA_VERSION:
        raise LedgerError(f"record schema_version must be {SCHEMA_VERSION}")

    creator = require_object(record.get("creator"), "creator")
    platform = require_string(creator.get("platform"), "creator.platform").lower()
    if platform not in PLATFORMS:
        raise LedgerError(f"creator.platform must be one of {sorted(PLATFORMS)}")
    creator["platform"] = platform
    creator["verified_handle"] = require_string(creator.get("verified_handle"), "creator.verified_handle")
    creator["display_name"] = require_string(creator.get("display_name"), "creator.display_name")

    content = require_object(record.get("content"), "content")
    content_id = require_string(content.get("platform_content_id"), "content.platform_content_id")
    content["canonical_url"] = require_string(content.get("canonical_url"), "content.canonical_url")
    parse_time(require_string(content.get("published_at"), "content.published_at"), "content.published_at")
    retrieved = parse_time(require_string(content.get("retrieved_at"), "content.retrieved_at"), "content.retrieved_at")

    transcript = record.setdefault("transcript", {"status": "not_requested", "language": None, "text": None})
    require_object(transcript, "transcript")
    status = require_string(transcript.get("status"), "transcript.status")
    if status not in TRANSCRIPT_STATES:
        raise LedgerError(f"transcript.status must be one of {sorted(TRANSCRIPT_STATES)}")

    require_object(record.get("public_metrics"), "public_metrics")
    provenance = record.setdefault("provenance", {})
    require_object(provenance, "provenance")
    provenance["metadata_provider"] = require_string(
        provenance.get("metadata_provider") or provider,
        "provenance.metadata_provider",
    )
    provenance["run_id"] = run_id
    provenance["source_retrieved_at"] = iso(retrieved)

    key = f"{platform}:{content_id}"
    return key, record


def material_fingerprint(record: dict[str, Any]) -> str:
    payload = copy.deepcopy(record)
    payload.get("content", {}).pop("retrieved_at", None)
    provenance = payload.get("provenance", {})
    provenance.pop("source_retrieved_at", None)
    provenance.pop("run_id", None)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def load_records(path: Path) -> list[Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LedgerError(f"cannot read records JSON: {path}") from exc
    if isinstance(payload, dict) and isinstance(payload.get("records"), list):
        return payload["records"]
    if isinstance(payload, list):
        return payload
    raise LedgerError("records input must be an array or an object containing a records array")


def command_init(args: argparse.Namespace) -> dict[str, Any]:
    root = state_path(args.state_dir)
    with locked(root):
        current_path = root / "current.json"
        if not current_path.exists():
            atomic_json(current_path, empty_current())
        for path in (root / "events.jsonl", root / "runs.jsonl"):
            path.touch(exist_ok=True)
    return {"ok": True, "state_dir": str(root), "initialized": True}


def command_ingest(args: argparse.Namespace) -> dict[str, Any]:
    root = state_path(args.state_dir)
    now = parse_time(args.now, "now") if args.now else utc_now()
    if args.cost_usd < 0:
        raise LedgerError("cost-usd cannot be negative")
    if args.cost_usd > 0 and args.cap_usd is None:
        raise LedgerError("positive cost requires --cap-usd")
    if args.cost_usd > 0 and args.monthly_budget_usd is None:
        raise LedgerError("positive cost requires --monthly-budget-usd")
    if args.monthly_budget_usd is not None and args.monthly_budget_usd <= 0:
        raise LedgerError("monthly-budget-usd must be positive")
    if args.cap_usd is not None and args.cost_usd > args.cap_usd:
        raise LedgerError(f"reported cost ${args.cost_usd:.4f} exceeds cap ${args.cap_usd:.4f}")

    incoming = load_records(args.records)
    with locked(root):
        runs_path = root / "runs.jsonl"
        previous_runs = read_jsonl(runs_path)
        duplicate = next((row for row in previous_runs if row.get("run_id") == args.run_id), None)
        if duplicate:
            return {"ok": True, "duplicate_run": True, "run": duplicate}

        monthly_spend = sum(
            float(row.get("cost_usd", 0))
            for row in previous_runs
            if parse_time(
                require_string(row.get("recorded_at"), "run.recorded_at"),
                "run.recorded_at",
            ).strftime("%Y-%m")
            == now.strftime("%Y-%m")
        )
        if (
            args.monthly_budget_usd is not None
            and monthly_spend + args.cost_usd > args.monthly_budget_usd + 1e-9
        ):
            raise LedgerError(
                f"monthly spend ${monthly_spend + args.cost_usd:.4f} exceeds "
                f"budget ${args.monthly_budget_usd:.4f}"
            )

        current_path = root / "current.json"
        current = read_json(current_path, empty_current())
        records = current.setdefault("records", {})
        if not isinstance(records, dict):
            raise LedgerError("current.records must be an object")

        counts: Counter[str] = Counter()
        changed_keys: list[str] = []
        for raw in incoming:
            key, record = normalize_record(raw, args.run_id, args.provider)
            previous = records.get(key)
            if previous is None:
                change = "new"
            elif material_fingerprint(previous) == material_fingerprint(record):
                change = "unchanged"
            else:
                change = "changed"
            counts[change] += 1
            records[key] = record
            if change != "unchanged":
                changed_keys.append(key)
                append_jsonl(
                    root / "events.jsonl",
                    {
                        "schema_version": SCHEMA_VERSION,
                        "recorded_at": iso(now),
                        "run_id": args.run_id,
                        "provider": args.provider,
                        "event": change,
                        "content_key": key,
                        "record": record,
                    },
                )

        current["schema_version"] = SCHEMA_VERSION
        current["updated_at"] = iso(now)
        atomic_json(current_path, current)

        run = {
            "schema_version": SCHEMA_VERSION,
            "run_id": args.run_id,
            "recorded_at": iso(now),
            "provider": args.provider,
            "received": len(incoming),
            "new": counts["new"],
            "changed": counts["changed"],
            "unchanged": counts["unchanged"],
            "failures": args.failures,
            "cost_usd": round(args.cost_usd, 6),
            "cap_usd": args.cap_usd,
            "monthly_budget_usd": args.monthly_budget_usd,
            "monthly_spend_after_usd": round(monthly_spend + args.cost_usd, 6),
            "changed_keys": changed_keys,
        }
        append_jsonl(runs_path, run)
    return {"ok": True, "duplicate_run": False, "run": run}


def command_status(args: argparse.Namespace) -> dict[str, Any]:
    root = state_path(args.state_dir)
    with locked(root):
        current = read_json(root / "current.json", empty_current())
        records = current.get("records", {})
        if not isinstance(records, dict):
            raise LedgerError("current.records must be an object")
        runs = read_jsonl(root / "runs.jsonl")
        events = read_jsonl(root / "events.jsonl")
    platforms = Counter(row.get("creator", {}).get("platform", "unknown") for row in records.values())
    transcripts = Counter(row.get("transcript", {}).get("status", "missing") for row in records.values())
    return {
        "ok": True,
        "state_dir": str(root),
        "updated_at": current.get("updated_at"),
        "records": len(records),
        "platforms": dict(sorted(platforms.items())),
        "transcript_states": dict(sorted(transcripts.items())),
        "events": len(events),
        "runs": len(runs),
        "last_run": runs[-1] if runs else None,
        "retained_cost_usd": round(sum(float(row.get("cost_usd", 0)) for row in runs), 6),
    }


def command_delta(args: argparse.Namespace) -> dict[str, Any]:
    root = state_path(args.state_dir)
    since = parse_time(args.since, "since")
    with locked(root):
        events = [
            row
            for row in read_jsonl(root / "events.jsonl")
            if parse_time(require_string(row.get("recorded_at"), "event.recorded_at"), "event.recorded_at") >= since
        ]
    return {"ok": True, "since": iso(since), "events": events, "event_count": len(events)}


def command_prune(args: argparse.Namespace) -> dict[str, Any]:
    if args.retention_days < 1 or args.lookback_days < 1:
        raise LedgerError("retention-days and lookback-days must be positive")
    root = state_path(args.state_dir)
    now = parse_time(args.now, "now") if args.now else utc_now()
    retention_cutoff = now - timedelta(days=args.retention_days)
    publish_cutoff = now - timedelta(days=args.lookback_days)

    with locked(root):
        current_path = root / "current.json"
        current = read_json(current_path, empty_current())
        records = current.get("records", {})
        if not isinstance(records, dict):
            raise LedgerError("current.records must be an object")
        retained_records: dict[str, Any] = {}
        removed_keys: list[str] = []
        for key, record in records.items():
            content = require_object(record.get("content"), f"current.records.{key}.content")
            published = parse_time(require_string(content.get("published_at"), "content.published_at"), "content.published_at")
            retrieved = parse_time(require_string(content.get("retrieved_at"), "content.retrieved_at"), "content.retrieved_at")
            if published < publish_cutoff or retrieved < retention_cutoff:
                removed_keys.append(key)
            else:
                retained_records[key] = record
        current["records"] = retained_records
        current["updated_at"] = iso(now)
        atomic_json(current_path, current)

        before_events = read_jsonl(root / "events.jsonl")
        events = [
            row
            for row in before_events
            if parse_time(require_string(row.get("recorded_at"), "event.recorded_at"), "event.recorded_at") >= retention_cutoff
        ]
        write_jsonl(root / "events.jsonl", events)

        before_runs = read_jsonl(root / "runs.jsonl")
        runs = [
            row
            for row in before_runs
            if parse_time(require_string(row.get("recorded_at"), "run.recorded_at"), "run.recorded_at") >= retention_cutoff
        ]
        write_jsonl(root / "runs.jsonl", runs)

    return {
        "ok": True,
        "removed_records": len(removed_keys),
        "removed_keys": removed_keys,
        "removed_events": len(before_events) - len(events),
        "removed_runs": len(before_runs) - len(runs),
        "remaining_records": len(retained_records),
        "retention_cutoff": iso(retention_cutoff),
        "publish_cutoff": iso(publish_cutoff),
    }


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    initialize = commands.add_parser("init", help="Initialize ledger state files")
    initialize.add_argument("--state-dir", required=True)
    initialize.set_defaults(handler=command_init)

    ingest = commands.add_parser("ingest", help="Idempotently ingest normalized records")
    ingest.add_argument("--state-dir", required=True)
    ingest.add_argument("--records", required=True, type=Path)
    ingest.add_argument("--run-id", required=True)
    ingest.add_argument("--provider", required=True)
    ingest.add_argument("--failures", type=int, default=0)
    ingest.add_argument("--cost-usd", type=float, default=0.0)
    ingest.add_argument("--cap-usd", type=float)
    ingest.add_argument("--monthly-budget-usd", type=float)
    ingest.add_argument("--now")
    ingest.set_defaults(handler=command_ingest)

    status = commands.add_parser("status", help="Report current ledger coverage")
    status.add_argument("--state-dir", required=True)
    status.set_defaults(handler=command_status)

    delta = commands.add_parser("delta", help="Return changes recorded since a timestamp")
    delta.add_argument("--state-dir", required=True)
    delta.add_argument("--since", required=True)
    delta.set_defaults(handler=command_delta)

    prune = commands.add_parser("prune", help="Remove expired raw observations")
    prune.add_argument("--state-dir", required=True)
    prune.add_argument("--retention-days", type=int, default=30)
    prune.add_argument("--lookback-days", type=int, default=30)
    prune.add_argument("--now")
    prune.set_defaults(handler=command_prune)
    return root


def main() -> int:
    args = parser().parse_args()
    try:
        payload = args.handler(args)
    except (LedgerError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
