#!/usr/bin/env python3
"""Validate a complete human-review receipt against the current plugin rubric."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    return json.loads(path.expanduser().read_text(encoding="utf-8"))


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--rubrics", required=True, type=Path)
    result.add_argument("--review", required=True, type=Path)
    return result


def iso_timestamp(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None


def validate(rubrics_path: Path, review_path: Path) -> tuple[int, dict[str, Any]]:
    try:
        rubrics = load_json(rubrics_path)
        review = load_json(review_path)
    except (OSError, json.JSONDecodeError) as exc:
        return 2, {"passed": False, "errors": [f"cannot_read_json:{exc}"], "failed_criteria": []}
    errors: list[str] = []
    if not isinstance(rubrics, dict) or not isinstance(rubrics.get("rubrics"), dict):
        errors.append("invalid_rubric_document")
    if not isinstance(review, dict):
        errors.append("review_must_be_object")
        review = {}
    rubric_name = review.get("rubric")
    definitions = rubrics.get("rubrics", {}).get(rubric_name) if isinstance(rubrics, dict) else None
    if not isinstance(definitions, list) or not definitions:
        errors.append(f"unknown_rubric:{rubric_name}")
        definitions = []
    expected_ids = [str(row.get("id")) for row in definitions if isinstance(row, dict) and row.get("id")]
    actual_digest = hashlib.sha256(rubrics_path.expanduser().read_bytes()).hexdigest()
    if review.get("rubric_sha256") != actual_digest:
        errors.append("rubric_sha256_mismatch")
    for field in ("review_id", "artifact_id"):
        if not isinstance(review.get(field), str) or not str(review.get(field)).strip():
            errors.append(f"missing_field:{field}")
    if not re.fullmatch(r"[0-9a-f]{64}", str(review.get("artifact_sha256") or "")):
        errors.append("invalid_artifact_sha256")
    reviewer = review.get("reviewer")
    if not isinstance(reviewer, dict) or reviewer.get("type") != "human":
        errors.append("reviewer_must_be_human")
        reviewer = {}
    if not isinstance(reviewer.get("name"), str) or not str(reviewer.get("name") or "").strip():
        errors.append("missing_human_reviewer_name")
    if not iso_timestamp(review.get("reviewed_at")):
        errors.append("invalid_reviewed_at")
    decision = review.get("decision")
    if decision not in {"approved", "changes_requested"}:
        errors.append("invalid_review_decision")
    criteria = review.get("criteria")
    if not isinstance(criteria, list):
        errors.append("criteria_must_be_array")
        criteria = []
    seen: set[str] = set()
    verdicts: dict[str, str] = {}
    for row in criteria:
        if not isinstance(row, dict):
            errors.append("criterion_must_be_object")
            continue
        identifier = str(row.get("id") or "")
        if not identifier:
            errors.append("criterion_missing_id")
            continue
        if identifier in seen:
            errors.append(f"duplicate_criterion:{identifier}")
        seen.add(identifier)
        if identifier not in expected_ids:
            errors.append(f"unknown_criterion:{identifier}")
        verdict = row.get("verdict")
        if verdict not in {"pass", "fail"}:
            errors.append(f"invalid_verdict:{identifier}")
        else:
            verdicts[identifier] = verdict
        if not isinstance(row.get("evidence"), str) or not str(row.get("evidence") or "").strip():
            errors.append(f"missing_evidence:{identifier}")
    missing = sorted(set(expected_ids) - seen)
    if missing:
        errors.append("missing_criteria:" + ",".join(missing))
    failed = sorted(identifier for identifier, verdict in verdicts.items() if verdict == "fail")
    if decision == "approved" and failed:
        errors.append("approved_review_contains_failed_criteria")
    if decision == "changes_requested" and expected_ids and not failed:
        errors.append("changes_requested_without_failed_criteria")
    if errors:
        return 2, {
            "passed": False,
            "errors": sorted(set(errors)),
            "failed_criteria": failed,
        }
    passed = decision == "approved" and not failed
    return (0 if passed else 1), {
        "passed": passed,
        "review_id": review["review_id"],
        "rubric": rubric_name,
        "artifact_id": review["artifact_id"],
        "artifact_sha256": review["artifact_sha256"],
        "rubric_sha256": actual_digest,
        "human_reviewer": reviewer["name"],
        "reviewed_at": review["reviewed_at"],
        "decision": decision,
        "criteria_total": len(expected_ids),
        "criteria_passed": sum(1 for verdict in verdicts.values() if verdict == "pass"),
        "failed_criteria": failed,
        "errors": [],
    }


def main() -> int:
    arguments = parser().parse_args()
    code, result = validate(arguments.rubrics, arguments.review)
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
