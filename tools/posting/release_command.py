#!/usr/bin/env python3
"""Validate publication authority and record immutable fixture adapter results."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from tools.shared.paths import plugin_root
from typing import Any

from tools.workspace.sensitive_fields import contains_sensitive_text  # noqa: E402


SHA256_RE = re.compile(r"[0-9a-f]{64}")


def load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.expanduser().read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def canonical(payload: object) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()


def request_id(payload: dict[str, Any]) -> str:
    semantic = {
        key: value
        for key, value in payload.items()
        if key not in {"request_id", "prepared_at", "authorization", "credentials"}
    }
    return "publish-request-" + hashlib.sha256(canonical(semantic)).hexdigest()[:24]


def fail(code: str, message: str, *, exit_code: int = 1) -> int:
    print(json.dumps({"ok": False, "code": code, "message": message}))
    return exit_code


def validate_request(request: dict[str, Any]) -> tuple[str | None, str | None]:
    for field in ("project_id", "canonical_revision", "package_sha256", "rough_cut_sha256", "destination"):
        value = request.get(field)
        if not isinstance(value, str) or not value.strip():
            return "release_request_incomplete", f"missing {field}"
    for field in ("canonical_revision", "package_sha256", "rough_cut_sha256"):
        if not SHA256_RE.fullmatch(str(request.get(field))):
            return "release_request_hash_invalid", f"{field} must be SHA-256"
    if request.get("packaging_approval") != "approved" or request.get("rough_cut_approval") != "approved":
        return "release_approval_missing", "packaging and rough-cut approvals must be exact and current"
    if request.get("requires_explicit_send_it") is not True:
        return "release_guard_missing", "requires_explicit_send_it must remain true"
    serialized = json.dumps(request).lower()
    if contains_sensitive_text(serialized):
        return "release_secret_leak", "release request contains credential or private URL material"
    return None, None


def preflight(args: argparse.Namespace) -> int:
    request = load(args.request)
    code, message = validate_request(request)
    if code:
        return fail(code, message or code)
    expected_id = request_id(request)
    if request.get("request_id") not in {None, expected_id}:
        return fail("release_request_identity_mismatch", "request_id does not match canonical request content")
    payload = {"ok": True, "request_id": expected_id, "authorized": False, "execution_allowed": False}
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(canonical({**request, "request_id": expected_id}))
    print(json.dumps(payload))
    return 0


def record(args: argparse.Namespace) -> int:
    request = load(args.request)
    code, message = validate_request(request)
    if code:
        return fail(code, message or code)
    expected_id = request_id(request)
    if request.get("request_id") != expected_id:
        return fail("release_request_identity_mismatch", "execute requires the canonical request_id")
    if args.authority != "send it":
        return fail("explicit_send_it_missing", "Sid's exact send-it authority is required for this request")
    response = load(args.adapter_response)
    if contains_sensitive_text(json.dumps(response)):
        return fail("release_secret_leak", "adapter response contains credential or private URL material")
    if response.get("request_id") != expected_id or response.get("status") != "verified":
        return fail("release_adapter_unverified", "adapter response must verify the exact request")
    for field in ("platform", "platform_video_id", "published_at", "privacy_status"):
        if not isinstance(response.get(field), str) or not str(response.get(field)).strip():
            return fail("release_adapter_incomplete", f"adapter response missing {field}")
    output = args.output.expanduser().resolve()
    release = {
        "schema_version": 1,
        "release_id": f"{response['platform']}-{response['platform_video_id']}",
        "project_id": request["project_id"],
        "request_id": expected_id,
        "canonical_revision": request["canonical_revision"],
        "package_sha256": request["package_sha256"],
        "rough_cut_sha256": request["rough_cut_sha256"],
        "platform": response["platform"],
        "platform_video_id": response["platform_video_id"],
        "published_at": response["published_at"],
        "privacy_status": response["privacy_status"],
        "verification": response.get("verification", {}),
        "status": "verified",
        "replaces_release_id": request.get("replaces_release_id"),
        "immutable": True,
    }
    if output.exists():
        existing = load(output)
        if existing == release:
            print(json.dumps({"ok": True, "idempotent": True, "release_id": release["release_id"]}))
            return 0
        return fail("release_immutable_conflict", "output already contains a different immutable Release")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(canonical(release))
    print(json.dumps({"ok": True, "idempotent": False, "release_id": release["release_id"]}))
    return 0


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    subcommands = result.add_subparsers(dest="command", required=True)
    check = subcommands.add_parser("preflight")
    check.add_argument("--request", required=True, type=Path)
    check.add_argument("--output", type=Path)
    execute = subcommands.add_parser("record-fixture-release")
    execute.add_argument("--request", required=True, type=Path)
    execute.add_argument("--adapter-response", required=True, type=Path)
    execute.add_argument("--authority", required=True)
    execute.add_argument("--output", required=True, type=Path)
    return result


def main() -> int:
    args = parser().parse_args()
    return preflight(args) if args.command == "preflight" else record(args)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        raise SystemExit(fail("release_command_error", str(exc), exit_code=2))
