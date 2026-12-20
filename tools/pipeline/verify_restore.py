#!/usr/bin/env python3
"""Verify an isolated restored project against an exact Class A inventory."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.hashing import sha256_file as digest  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("restored_root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    inventory = json.loads(args.inventory.expanduser().read_text(encoding="utf-8"))
    restored = args.restored_root.expanduser().resolve()
    errors = []
    verified = []
    artifacts = inventory.get("artifacts")
    if not isinstance(artifacts, list):
        artifacts = []
        errors.append({"artifact_id": None, "code": "inventory_artifacts_invalid"})
    class_a = [item for item in artifacts if isinstance(item, dict) and item.get("retention_class") == "A"]
    if not class_a:
        errors.append({"artifact_id": None, "code": "class_a_inventory_empty"})
    for item in class_a:
        relative = Path(str(item.get("path") or ""))
        candidate = (restored / relative).resolve()
        if restored not in candidate.parents or not candidate.is_file():
            errors.append({"artifact_id": item.get("artifact_id"), "code": "class_a_missing"})
            continue
        actual = digest(candidate)
        if actual != item.get("sha256"):
            errors.append({"artifact_id": item.get("artifact_id"), "code": "class_a_hash_mismatch"})
            continue
        verified.append({"artifact_id": item.get("artifact_id"), "sha256": actual})

    manifest_entries = [item for item in class_a if item.get("path") == "content-manifest.yaml"]
    if len(manifest_entries) != 1:
        errors.append({"artifact_id": "content-manifest", "code": "canonical_manifest_inventory_missing"})

    conformance = {"ran": False, "valid": False}
    if not errors:
        validator = Path(__file__).resolve().parent / "validate_episode.py"
        stage = str(inventory.get("validator_stage") or "auto")
        completed = subprocess.run(
            [sys.executable, str(validator), str(restored), "--stage", stage],
            check=False,
            capture_output=True,
            text=True,
        )
        conformance = {
            "ran": True,
            "valid": completed.returncode == 0,
            "exit_code": completed.returncode,
        }
        if completed.returncode != 0:
            errors.append({"artifact_id": "content-manifest", "code": "restored_conformance_failed"})
    receipt = {
        "schema_version": 1,
        "restored_at": datetime.now(timezone.utc).isoformat(),
        "source_snapshot_id": inventory.get("snapshot_id"),
        "working_authority_reestablished": not errors,
        "verified_class_a": verified,
        "conformance": conformance,
        "errors": errors,
    }
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
