#!/usr/bin/env python3
"""Validate an immutable Release-bound Performance Checkpoint.

    validate_checkpoint.py <checkpoint.json> --release <VID>/exports/master/releases/<release_id>.json [--registry releases.yaml]

The Release is the immutable JSON that publish-video's releases.py writes. Its posted_at (published_at on older
records) starts the 24h / 7d / 28d windows. Verification comes from the matching row in releases.yaml: the row must
point at a Release with this release_id, be `live` and have a verified_at. The registry defaults to the workspace's
2-Areas/content-creation/releases.yaml, found above the Release file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from tools.shared.paths import plugin_root
from typing import Any

PLUGIN = plugin_root()
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "scripts"))
from tools.shared.venv import reexec_in_workspace_venv  # noqa: E402

reexec_in_workspace_venv("yaml")

import yaml  # noqa: E402

from tools.workspace.sensitive_fields import contains_sensitive_text  # noqa: E402

REGISTRY_REL = Path("2-Areas/content-creation/releases.yaml")


WINDOWS = {"24h": timedelta(hours=24), "72h": timedelta(hours=72), "7d": timedelta(days=7), "28d": timedelta(days=28)}   # 72h: Instagram Trial Reels only (2026-11-17)


def timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return parsed


def load(path: Path, label: str) -> dict[str, Any]:
    payload = json.loads(path.expanduser().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{label} must be an object")
    return payload


def find_registry(release: Path) -> Path | None:
    from tools.shared.workspace_layout import resolve_layout

    for parent in release.expanduser().resolve().parents:
        if (parent / "1-Projects").is_dir() and (parent / "2-Areas").is_dir():
            return parent / REGISTRY_REL
        if (parent / "creator.json").is_file():
            return resolve_layout(parent).releases_path
    return None


def registry_row(registry: Path, release_id: object) -> dict[str, Any] | None:
    data = yaml.safe_load(registry.read_text(encoding="utf-8")) or {}
    for row in data.get("rows") or []:
        if isinstance(row, dict) and row.get("release_id") == release_id:
            return row
    return None


def digest(path: Path) -> str:
    return hashlib.sha256(path.expanduser().read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--release", required=True, type=Path, help="immutable Release record (exports/master/releases/)")
    parser.add_argument("--registry", type=Path, help="releases.yaml (default: the workspace's, found above --release)")
    args = parser.parse_args()
    errors: list[str] = []
    try:
        payload = load(args.checkpoint, "checkpoint")
        release = load(args.release, "release")
        window = str(payload.get("checkpoint"))
        published_at = timestamp(release.get("posted_at") or release.get("published_at"))
        measured_at = timestamp(payload.get("measured_at"))
        registry = args.registry or find_registry(args.release)
        row = registry_row(registry, release.get("release_id")) if registry and registry.is_file() else None
    except (OSError, ValueError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)]}))
        return 2
    if window not in WINDOWS:
        errors.append("checkpoint_window_invalid")
    elif measured_at < published_at + WINDOWS[window]:
        errors.append("checkpoint_not_due")
    release_id = payload.get("release_id")
    if not isinstance(release_id, str) or not release_id.strip():
        errors.append("release_id_missing")
    if payload.get("performance_id") != f"{release_id}@{window}":
        errors.append("performance_identity_mismatch")
    if release.get("release_id") != release_id:
        errors.append("release_identity_mismatch")
    if payload.get("release_sha256") != digest(args.release):
        errors.append("release_hash_mismatch")
    if release.get("immutable") is not True:
        errors.append("release_not_immutable")
    if row is None:
        errors.append("release_not_in_registry")
    else:
        if row.get("status") != "live" or not row.get("verified_at"):
            errors.append("release_not_verified_live")
        if not str(row.get("release_record") or "").split("/")[-1].startswith(str(release.get("release_id"))):
            errors.append("registry_record_mismatch")
    if payload.get("immutable") is not True:
        errors.append("checkpoint_not_immutable")
    if not isinstance(payload.get("metrics"), dict) or not payload["metrics"]:
        errors.append("checkpoint_metrics_missing")
    serialized = json.dumps(payload).lower()
    if contains_sensitive_text(serialized):
        errors.append("checkpoint_secret_leak")
    print(json.dumps({"valid": not errors, "errors": sorted(set(errors)), "release_id": release_id, "checkpoint": window,
                      "registry_status": row.get("status") if row else None}))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
