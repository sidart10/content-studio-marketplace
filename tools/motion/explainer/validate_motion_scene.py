#!/usr/bin/env python3
"""Validate a motion scene against its pinned design system and script-binding gate."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import repo_root, plugin_root


import argparse
import hashlib
import json
import sys
from pathlib import Path


sys.path.insert(0, str(plugin_root()))  # studio-plugin root, for lib/
sys.path.insert(0, str(repo_root()))
from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402
from tools.shared.hashing import sha256_file as sha256  # noqa: E402


_reexec_in_workspace_venv("jsonschema")

import jsonschema


SKILL = (plugin_root() / "skills/design-explainer-motion")
SCHEMA = Path(__file__).resolve().parent / "assets/motion-scene.schema.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--design-system", type=Path)
    parser.add_argument("--production", action="store_true")
    return parser.parse_args()


def validate_sequential_context_packet(scene: dict[str, object], errors: list[dict[str, object]]) -> None:
    """Reject valid-looking JSON that the sequential packet renderer cannot consume."""
    inputs = scene.get("inputs")
    if not isinstance(inputs, dict):
        errors.append({"code": "template_inputs_invalid"})
        return

    string_limits = {
        "message": 80,
        "model_label": 32,
        "user_context_title": 40,
        "user_context_note": 100,
        "top_disclosure": 120,
        "control_label": 80,
        "bottom_disclosure": 140,
    }
    for key, limit in string_limits.items():
        value = inputs.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            errors.append({"code": "template_string_invalid", "field": key, "max_length": limit})

    landing = inputs.get("landing_lines")
    if not isinstance(landing, list) or len(landing) != 3 or any(not isinstance(line, str) or not line.strip() or len(line) > 50 for line in landing):
        errors.append({"code": "template_landing_lines_invalid", "required_count": 3, "max_length": 50})

    passes = inputs.get("passes")
    if not isinstance(passes, list) or len(passes) != 2:
        errors.append({"code": "template_pass_count_invalid", "required_count": 2})
        return

    duration = scene.get("render", {}).get("duration_frames") if isinstance(scene.get("render"), dict) else None
    prefixes = ("pass-a", "pass-b")
    events = {
        event.get("id"): event
        for event in scene.get("timeline", {}).get("events", [])
        if isinstance(event, dict)
    } if isinstance(scene.get("timeline"), dict) else {}
    required_event_suffixes = ("message", "context", "process", "response")

    for index, value in enumerate(passes):
        field = f"inputs.passes[{index}]"
        if not isinstance(value, dict):
            errors.append({"code": "template_pass_invalid", "field": field})
            continue
        for key in ("app", "answer_title"):
            item = value.get(key)
            if not isinstance(item, str) or not item.strip() or len(item) > 50:
                errors.append({"code": "template_pass_string_invalid", "field": f"{field}.{key}", "max_length": 50})
        if value.get("device") not in {"phone", "laptop"}:
            errors.append({"code": "template_pass_device_invalid", "field": f"{field}.device"})
        start, end = value.get("start"), value.get("end")
        if not isinstance(start, int) or not isinstance(end, int) or start < 0 or start >= end or (isinstance(duration, int) and end > duration):
            errors.append({"code": "template_pass_range_invalid", "field": field})
        layers = value.get("layers")
        if not isinstance(layers, list) or not 1 <= len(layers) <= 4 or any(not isinstance(line, str) or not line.strip() or len(line) > 40 for line in layers):
            errors.append({"code": "template_pass_layers_invalid", "field": f"{field}.layers", "max_count": 4, "max_length": 40})
        answer_lines = value.get("answer_lines")
        if not isinstance(answer_lines, list) or not 1 <= len(answer_lines) <= 3 or any(not isinstance(line, str) or not line.strip() or len(line) > 60 for line in answer_lines):
            errors.append({"code": "template_answer_lines_invalid", "field": f"{field}.answer_lines", "max_count": 3, "max_length": 60})

        prefix = prefixes[index]
        for suffix in required_event_suffixes:
            event_id = f"{prefix}-{suffix}"
            if event_id not in events:
                errors.append({"code": "template_event_missing", "event_id": event_id})
        if isinstance(start, int):
            message_event = events.get(f"{prefix}-message")
            if isinstance(message_event, dict) and message_event.get("start_frame") != start:
                errors.append({"code": "template_pass_event_misaligned", "event_id": f"{prefix}-message"})
        process_event = events.get(f"{prefix}-process")
        response_event = events.get(f"{prefix}-response")
        if isinstance(process_event, dict) and isinstance(response_event, dict):
            process_end = process_event.get("start_frame", 0) + process_event.get("duration_frames", 0)
            if response_event.get("start_frame", 0) < process_end:
                errors.append({"code": "response_precedes_processing_complete", "pass": index})


def main() -> int:
    args = parse_args()
    scene_path = args.scene.expanduser().resolve()
    scene = json.loads(scene_path.read_text(encoding="utf-8"))
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.validate(scene, schema)

    design_ref = scene["design_system"]
    design_path = args.design_system.expanduser().resolve() if args.design_system else Path(design_ref["source"]).expanduser().resolve()
    design = json.loads(design_path.read_text(encoding="utf-8"))
    errors: list[dict[str, object]] = []

    if sha256(design_path) != design_ref["sha256"]:
        errors.append({"code": "design_system_hash_stale"})
    if design.get("profile_id") != design_ref["profile_id"] or design.get("release") != design_ref["release"]:
        errors.append({"code": "design_system_identity_mismatch"})

    policy = design.get("component_policies", {}).get(scene["component_family"])
    if not policy:
        errors.append({"code": "component_policy_missing", "component_family": scene["component_family"]})
    elif scene["render"]["stage_mode"] not in policy.get("allowed_stage_modes", []):
        errors.append({"code": "stage_mode_not_allowed", "stage_mode": scene["render"]["stage_mode"]})

    primitive_names = set(design.get("tokens", {}).get("motion", {}).get("primitives", {}))
    event_ids: set[str] = set()
    duration = scene["render"]["duration_frames"]
    for event in scene["timeline"]["events"]:
        if event["id"] in event_ids:
            errors.append({"code": "duplicate_event_id", "event_id": event["id"]})
        event_ids.add(event["id"])
        if event["primitive"] not in primitive_names:
            errors.append({"code": "unknown_motion_primitive", "event_id": event["id"]})
        if event["start_frame"] + event["duration_frames"] > duration:
            errors.append({"code": "event_exceeds_duration", "event_id": event["id"]})

    stable_start = scene["timeline"]["stable_landing_start_frame"]
    required_hold = design.get("tokens", {}).get("motion", {}).get("primitives", {}).get("focus", {}).get("stable_hold_frames", 0)
    if duration - stable_start < required_hold:
        errors.append({"code": "stable_landing_too_short", "required_hold_frames": required_hold})

    type_scale = design.get("layout", {})
    for target in scene["render"]["format_targets"]:
        scene_target = scene["responsive"][target]
        profile_target = type_scale.get(target, {}).get("type_scale", {})
        if scene_target["min_utility_px"] < profile_target.get("utility_px", 0):
            errors.append({"code": "utility_type_below_profile", "target": target})
        if scene_target["min_microcopy_px"] < profile_target.get("microcopy_min_px", 0):
            errors.append({"code": "microcopy_below_profile", "target": target})
        if scene_target["min_critical_disclosure_px"] < profile_target.get("critical_disclosure_px", 0):
            errors.append({"code": "critical_disclosure_below_profile", "target": target})

    if scene["template_id"] == "sequential-context-packet":
        validate_sequential_context_packet(scene, errors)

    binding = scene["script_binding"]
    bound = binding["status"] == "bound" and all(binding.get(key) is not None for key in ("source", "start_line", "end_line", "text_sha256"))
    if binding["status"] == "bound" and not bound:
        errors.append({"code": "script_binding_incomplete"})
    if bound:
        script_path = Path(str(binding["source"])).expanduser()
        if not script_path.is_absolute():
            script_path = (scene_path.parent / script_path).resolve()
        if not script_path.is_file():
            errors.append({"code": "script_source_missing", "source": str(script_path)})
        else:
            lines = script_path.read_text(encoding="utf-8").splitlines(keepends=True)
            start = int(binding["start_line"])
            end = int(binding["end_line"])
            if start > end or end > len(lines):
                errors.append({"code": "script_source_range_invalid", "line_count": len(lines)})
            else:
                selected = "".join(lines[start - 1 : end]).encode("utf-8")
                actual_text_sha256 = hashlib.sha256(selected).hexdigest()
                if actual_text_sha256 != binding["text_sha256"]:
                    errors.append({"code": "script_binding_hash_stale"})
    if args.production and not bound:
        errors.append({"code": "production_requires_script_binding"})
    if args.production and scene["status"] not in {"approved-for-render", "locked"}:
        errors.append({"code": "production_status_not_approved"})

    result = {
        "valid": not errors,
        "scene_id": scene["scene_id"],
        "design_profile": design_ref["profile_id"],
        "design_release": design_ref["release"],
        "script_bound": bound,
        "events": len(scene["timeline"]["events"]),
        "errors": errors,
    }
    print(json.dumps(result))
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError, jsonschema.ValidationError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}), file=sys.stderr)
        raise SystemExit(2)
