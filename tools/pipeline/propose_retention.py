#!/usr/bin/env python3
"""Create non-destructive retention review proposals from an artifact registry."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path


def instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps require a timezone")
    return parsed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path)
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    payload = json.loads(args.registry.expanduser().read_text(encoding="utf-8"))
    as_of = instant(args.as_of)
    profile = str(payload.get("production_profile") or "standard").lower()
    release_at = instant(payload["verified_release_at"]) if payload.get("verified_release_at") else None
    cancelled_at = instant(payload["cancelled_at"]) if payload.get("cancelled_at") else None
    project_end = release_at or cancelled_at
    thresholds = {
        "B": None if profile == "flagship" else timedelta(days=365 if profile == "lean" else 730),
        "C": timedelta(days=180),
        "D": timedelta(days=30),
    }
    proposals = []
    for artifact in payload.get("artifacts", []):
        if not isinstance(artifact, dict):
            continue
        retention = str(artifact.get("retention_class") or "")
        if retention == "A" or artifact.get("unresolved_dependency") is True:
            continue
        threshold = thresholds.get(retention)
        if threshold is None:
            continue
        anchor = project_end if retention == "D" else instant(str(artifact.get("created_at")))
        if anchor and as_of >= anchor + threshold:
            proposals.append(
                {
                    "artifact_id": artifact.get("artifact_id"),
                    "retention_class": retention,
                    "eligible_since": (anchor + threshold).isoformat(),
                    "action": "human_cleanup_review",
                    "automatic_delete": False,
                }
            )
    result = {
        "schema_version": 1,
        "as_of": as_of.isoformat(),
        "production_profile": profile,
        "proposals": proposals,
        "deleted": [],
    }
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

