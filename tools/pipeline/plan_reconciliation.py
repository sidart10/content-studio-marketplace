#!/usr/bin/env python3
"""Build a read-only reconciliation plan from the portable episode validator.

The planner never edits a Content Project. It translates blocking evidence into
ordered actions owned by the existing specialist capabilities.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


OWNER_BY_CODE = {
    "production_profile_defaulted": "run-content-pipeline",
    "scratch_narration_missing": "edit-youtube-video",
    "scratch_narration_unverified": "edit-youtube-video",
    "word_timestamps_unverified": "edit-youtube-video",
    "timing_script_hash_mismatch": "edit-youtube-video",
    "integration_pass_missing": "edit-youtube-video",
    "integration_pass_blocked": "edit-youtube-video",
    "integration_asset_archived": "run-content-pipeline",
    "integration_pass_render_missing": "edit-youtube-video",
    "integration_script_hash_mismatch": "run-content-pipeline",
    "integration_narration_hash_mismatch": "edit-youtube-video",
    "integration_pass_not_approved": "review-video-cut",
    "review_receipt_invalid": "review-video-cut",
    "dependency_graph_missing": "run-content-pipeline",
    "dependency_unresolved": "run-content-pipeline",
    "locked_script_dependency_mismatch": "run-content-pipeline",
    "multiple_primary_assets": "produce-video-assets",
    "edit_plan_missing": "edit-youtube-video",
    "edit_plan_invalid": "edit-youtube-video",
}

ORDER = {
    "run-content-pipeline": 0,
    "edit-youtube-video": 1,
    "produce-video-assets": 2,
    "review-video-cut": 3,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--stage", default="auto")
    parser.add_argument("--output", type=Path)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    project = args.project.expanduser().resolve()
    validator = Path(__file__).resolve().with_name("validate_episode.py")
    completed = subprocess.run(
        [sys.executable, str(validator), str(project), "--stage", args.stage],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        report = json.loads(completed.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "fatal": f"validator output unavailable: {exc}"}))
        return 2

    findings = [
        {**item, "severity": severity}
        for severity, collection in (("blocking", report.get("errors", [])), ("warning", report.get("warnings", [])))
        for item in collection
        if isinstance(item, dict)
    ]
    actions = []
    for item in findings:
        code = str(item.get("code") or "unknown")
        owner = OWNER_BY_CODE.get(code, "run-content-pipeline")
        actions.append(
            {
                "code": code,
                "owner": owner,
                "severity": item["severity"],
                "location": item.get("location"),
                "required_change": item.get("message"),
                "automatic_write": False,
            }
        )
    actions.sort(key=lambda item: (0 if item["severity"] == "blocking" else 1, ORDER.get(item["owner"], 9), item["code"]))
    payload = {
        "schema_version": 1,
        "project": project.name,
        "canonical_project_untouched": True,
        "validator_stage": report.get("stage"),
        "validator_valid": report.get("valid") is True,
        "actions": actions,
    }
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
