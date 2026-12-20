#!/usr/bin/env python3
"""Validate the public scene contract for authentic screen-evidence motion."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REQUIRED_STATES = [
    "screen-frame",
    "zoom-state",
    "focus-state",
    "cursor-treatment",
    "annotation",
    "redaction",
]


def error(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def normalized_rect(value: Any, field: str, errors: list[dict[str, str]]) -> None:
    if not isinstance(value, dict):
        errors.append(error(f"{field}_required", f"{field} must be a normalized rectangle"))
        return
    try:
        x = float(value["x"])
        y = float(value["y"])
        width = float(value["width"])
        height = float(value["height"])
    except (KeyError, TypeError, ValueError):
        errors.append(error(f"{field}_invalid", f"{field} must contain numeric x, y, width, and height"))
        return
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
        errors.append(error(f"{field}_out_of_bounds", f"{field} must stay inside normalized media bounds"))


def validate(payload: Any) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    if not isinstance(payload, dict):
        return {"valid": False, "errors": [error("scene_invalid", "scene must be a JSON object")], "states": []}

    if payload.get("schema_version") != 1:
        errors.append(error("schema_version_invalid", "schema_version must be 1"))
    if not str(payload.get("scene_id", "")).strip():
        errors.append(error("scene_id_required", "scene_id is required"))

    media = payload.get("media") if isinstance(payload.get("media"), dict) else {}
    if not str(media.get("path", "")).strip():
        errors.append(error("media_path_required", "authentic screen media path is required"))
    if media.get("kind") != "authentic-capture":
        errors.append(error("authentic_media_required", "review proofs must identify media as authentic-capture"))
    if not str(media.get("source_label", "")).strip() or not str(media.get("source_url", "")).startswith(("https://", "http://")):
        errors.append(error("media_provenance_required", "source label and HTTP(S) source URL are required"))
    if not str(media.get("captured_at", "")).strip():
        errors.append(error("capture_date_required", "captured_at is required"))

    normalized_rect(payload.get("focus"), "focus", errors)

    cursor_path = payload.get("cursor_path")
    if not isinstance(cursor_path, list) or len(cursor_path) < 2:
        errors.append(error("cursor_path_required", "cursor_path requires at least two timed points"))
    else:
        last_frame = -1
        for index, point in enumerate(cursor_path):
            if not isinstance(point, dict):
                errors.append(error("cursor_point_invalid", f"cursor_path[{index}] must be an object"))
                continue
            try:
                frame = int(point["frame"])
                x = float(point["x"])
                y = float(point["y"])
            except (KeyError, TypeError, ValueError):
                errors.append(error("cursor_point_invalid", f"cursor_path[{index}] must contain numeric frame, x, and y"))
                continue
            if frame <= last_frame or not 0 <= x <= 1 or not 0 <= y <= 1:
                errors.append(error("cursor_point_out_of_bounds", "cursor points must be ordered and inside normalized media bounds"))
            last_frame = frame

    annotation = payload.get("annotation") if isinstance(payload.get("annotation"), dict) else {}
    if not str(annotation.get("label", "")).strip():
        errors.append(error("annotation_required", "annotation label is required"))
    try:
        annotation_start = int(annotation.get("start_frame", -1))
        if annotation_start < 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append(error("annotation_start_invalid", "annotation start_frame must be zero or greater"))

    redactions = payload.get("redactions")
    if not isinstance(redactions, list) or not redactions:
        errors.append(error("redaction_required", "at least one explicit redaction region is required"))
    else:
        for index, redaction in enumerate(redactions):
            normalized_rect(redaction, f"redaction_{index}", errors)

    render = payload.get("render") if isinstance(payload.get("render"), dict) else {}
    try:
        fps = int(render.get("fps", 0))
        duration = int(render.get("duration_frames", 0))
        if fps <= 0 or duration <= 0:
            raise ValueError
    except (TypeError, ValueError):
        errors.append(error("render_timing_invalid", "render fps and duration_frames must be positive integers"))

    return {
        "valid": not errors,
        "scene_id": payload.get("scene_id"),
        "states": REQUIRED_STATES if not errors else [],
        "errors": errors,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    args = parser.parse_args()
    try:
        payload = json.loads(args.scene.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result = {"valid": False, "errors": [error("scene_unreadable", str(exc))], "states": []}
    else:
        result = validate(payload)
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
