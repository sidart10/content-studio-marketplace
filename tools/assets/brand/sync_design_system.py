#!/usr/bin/env python3
"""Validate a channel design profile and compile a replaceable Remotion projection."""

from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


from tools.shared.paths import engine_root


import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


DEFAULT_RUNTIME = engine_root() / "tools/editing/legacy/remotion"
PROFILE_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}")
COLOR_KEYS = {
    "surface_primary",
    "surface_raised",
    "text_primary",
    "surface_dark",
    "text_secondary",
    "line_subtle",
    "accent",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="design-system.json to validate and activate")
    parser.add_argument("--runtime-root", type=Path, default=DEFAULT_RUNTIME)
    parser.add_argument("--check", action="store_true", help="verify the generated projection without writing")
    return parser.parse_args()


def require_object(value: object, location: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object")
    return value


def require_string(value: object, location: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{location} must be a non-empty string")
    return value.strip()


def relative_asset(value: object, location: str, public_root: Path) -> str:
    asset = require_string(value, location)
    path = Path(asset)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"{location} must be a runtime-public-relative path")
    resolved = (public_root / path).resolve()
    try:
        resolved.relative_to(public_root.resolve())
    except ValueError as exc:
        raise ValueError(f"{location} escapes the runtime public directory") from exc
    if not resolved.is_file():
        raise ValueError(f"{location} does not exist in runtime public assets: {asset}")
    return asset


def validate(payload: dict[str, Any], runtime: Path) -> None:
    if payload.get("schema_version") != 1:
        raise ValueError("schema_version must equal 1")
    profile_id = require_string(payload.get("profile_id"), "profile_id")
    if not PROFILE_RE.fullmatch(profile_id):
        raise ValueError("profile_id must be lowercase kebab-case")
    for field in ("display_name", "release", "status"):
        require_string(payload.get(field), field)

    identity = require_object(payload.get("identity"), "identity")
    require_string(identity.get("creator_name"), "identity.creator_name")
    require_string(identity.get("default_role"), "identity.default_role")

    tokens = require_object(payload.get("tokens"), "tokens")
    colors = require_object(tokens.get("color"), "tokens.color")
    if set(colors) != COLOR_KEYS:
        raise ValueError(f"tokens.color must contain exactly {sorted(COLOR_KEYS)}")
    for name, value in colors.items():
        if not isinstance(value, str) or not HEX_RE.fullmatch(value):
            raise ValueError(f"tokens.color.{name} must be a six-digit hex color")

    typography = require_object(tokens.get("typography"), "tokens.typography")
    public_root = runtime / "public"
    for role in ("display", "utility"):
        font = require_object(typography.get(role), f"tokens.typography.{role}")
        for field in ("family", "runtime_family", "weight", "format"):
            require_string(font.get(field), f"tokens.typography.{role}.{field}")
        relative_asset(font.get("asset"), f"tokens.typography.{role}.asset", public_root)

    motion = require_object(tokens.get("motion"), "tokens.motion")
    for name in ("editorial_ease", "page_ease"):
        curve = motion.get(name)
        if not isinstance(curve, list) or len(curve) != 4 or not all(isinstance(item, (int, float)) for item in curve):
            raise ValueError(f"tokens.motion.{name} must contain four numbers")
    for name in ("reveal_frames", "transition_frames"):
        value = motion.get(name)
        if not isinstance(value, int) or value < 1:
            raise ValueError(f"tokens.motion.{name} must be a positive integer")
    primitives = require_object(motion.get("primitives"), "tokens.motion.primitives")
    if set(primitives) != {"uncover", "mount", "trace", "focus", "page"}:
        raise ValueError("tokens.motion.primitives must define uncover, mount, trace, focus, and page")
    for name, raw_primitive in primitives.items():
        primitive = require_object(raw_primitive, f"tokens.motion.primitives.{name}")
        duration = primitive.get("duration_frames")
        hold = primitive.get("stable_hold_frames")
        if not isinstance(duration, int) or duration < 1:
            raise ValueError(f"tokens.motion.primitives.{name}.duration_frames must be positive")
        if not isinstance(hold, int) or hold < 0:
            raise ValueError(f"tokens.motion.primitives.{name}.stable_hold_frames must be non-negative")
        if primitive.get("curve") not in {"editorial_ease", "page_ease", "linear"}:
            raise ValueError(f"tokens.motion.primitives.{name}.curve is invalid")

    diagram = require_object(payload.get("diagram"), "diagram")
    for role in ("process_node", "document", "message", "context_boundary"):
        item = require_object(diagram.get(role), f"diagram.{role}")
        for token_field in ("fill_token", "stroke_token"):
            token = item.get(token_field)
            if token is not None and token not in colors:
                raise ValueError(f"diagram.{role}.{token_field} is not a color token")
    connectors = require_object(diagram.get("connectors"), "diagram.connectors")
    for role in ("active", "inactive"):
        item = require_object(connectors.get(role), f"diagram.connectors.{role}")
        if item.get("stroke_token") not in colors:
            raise ValueError(f"diagram.connectors.{role}.stroke_token is not a color token")

    stage = require_object(payload.get("stage"), "stage")
    modes = require_object(stage.get("modes"), "stage.modes")
    default_mode = require_string(stage.get("default_mode"), "stage.default_mode")
    if default_mode not in modes:
        raise ValueError("stage.default_mode must resolve to stage.modes")
    for name, raw_mode in modes.items():
        mode = require_object(raw_mode, f"stage.modes.{name}")
        token = require_string(mode.get("background_token"), f"stage.modes.{name}.background_token")
        if token not in colors:
            raise ValueError(f"stage.modes.{name}.background_token is not a color token")
        if not isinstance(mode.get("transparent"), bool):
            raise ValueError(f"stage.modes.{name}.transparent must be boolean")
        opacity = mode.get("canvas_texture_opacity")
        if not isinstance(opacity, (int, float)) or not 0 <= opacity <= 0.15:
            raise ValueError(f"stage.modes.{name}.canvas_texture_opacity must be between 0 and 0.15")
        texture = mode.get("canvas_texture")
        if texture is not None:
            relative_asset(texture, f"stage.modes.{name}.canvas_texture", public_root)
        if mode.get("precision_marks") not in {"none", "reduced", "full"}:
            raise ValueError(f"stage.modes.{name}.precision_marks must be none, reduced, or full")
        contrast_policy = require_object(mode.get("contrast_policy"), f"stage.modes.{name}.contrast_policy")
        supported = contrast_policy.get("supported_backdrop")
        if supported not in {"any", "light-quiet", "dark-quiet", "controlled-only"}:
            raise ValueError(f"stage.modes.{name}.contrast_policy.supported_backdrop is invalid")
        fallback = contrast_policy.get("fallback_mode")
        if fallback is not None and (not isinstance(fallback, str) or fallback not in modes):
            raise ValueError(f"stage.modes.{name}.contrast_policy.fallback_mode must resolve to stage.modes")

    object_texture = require_object(stage.get("object_texture"), "stage.object_texture")
    if not isinstance(object_texture.get("enabled"), bool):
        raise ValueError("stage.object_texture.enabled must be boolean")
    object_opacity = object_texture.get("max_opacity")
    if not isinstance(object_opacity, (int, float)) or not 0 <= object_opacity <= 0.15:
        raise ValueError("stage.object_texture.max_opacity must be between 0 and 0.15")
    if object_texture.get("enabled") and object_texture.get("asset") is not None:
        relative_asset(object_texture["asset"], "stage.object_texture.asset", public_root)

    layout = require_object(payload.get("layout"), "layout")
    for aspect in ("landscape", "portrait"):
        item = require_object(layout.get(aspect), f"layout.{aspect}")
        for dimension in ("width", "height"):
            if not isinstance(item.get(dimension), int) or item[dimension] < 1:
                raise ValueError(f"layout.{aspect}.{dimension} must be a positive integer")
        inset = require_object(item.get("safe_inset"), f"layout.{aspect}.safe_inset")
        for edge in ("top", "right", "bottom", "left"):
            if not isinstance(inset.get(edge), int) or inset[edge] < 0:
                raise ValueError(f"layout.{aspect}.safe_inset.{edge} must be a non-negative integer")
        type_scale = require_object(item.get("type_scale"), f"layout.{aspect}.type_scale")
        for role in ("claim_px", "title_px", "utility_px", "microcopy_min_px", "critical_disclosure_px"):
            if not isinstance(type_scale.get(role), int) or type_scale[role] < 1:
                raise ValueError(f"layout.{aspect}.type_scale.{role} must be a positive integer")

    component_policies = require_object(payload.get("component_policies"), "component_policies")
    if not component_policies:
        raise ValueError("component_policies must contain at least one family")
    for name, raw_policy in component_policies.items():
        policy = require_object(raw_policy, f"component_policies.{name}")
        allowed = policy.get("allowed_stage_modes")
        if not isinstance(allowed, list) or not allowed or any(value not in modes for value in allowed):
            raise ValueError(f"component_policies.{name}.allowed_stage_modes must resolve to stage.modes")
        if policy.get("default_stage_mode") not in allowed:
            raise ValueError(f"component_policies.{name}.default_stage_mode must be allowed")

    recognition = require_object(payload.get("recognition"), "recognition")
    required_signals = recognition.get("required_signals")
    if not isinstance(required_signals, list) or not required_signals:
        raise ValueError("recognition.required_signals must contain at least one signal")
    require_object(payload.get("accessibility"), "accessibility")


def generated_source(payload: dict[str, Any], source_sha256: str) -> str:
    serialized = json.dumps(payload, indent=2, ensure_ascii=False)
    return (
        "// GENERATED by sync_design_system.py. Do not hand-edit.\n"
        f"// profile={payload['profile_id']} release={payload['release']} sha256={source_sha256}\n"
        f"export const activeDesignSystem = {serialized} as const;\n"
        f"export const activeDesignSystemSha256 = {json.dumps(source_sha256)} as const;\n"
    )


def main() -> int:
    args = parse_args()
    source = args.source.expanduser().resolve()
    runtime = args.runtime_root.expanduser().resolve()
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("design system root must be an object")
    validate(payload, runtime)
    source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    output = runtime / "src/generated/activeDesignSystem.ts"
    public_projection = runtime / "public/active-design-system.json"
    expected = generated_source(payload, source_sha256)
    expected_public = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        if (
            not output.is_file()
            or output.read_text(encoding="utf-8") != expected
            or not public_projection.is_file()
            or public_projection.read_text(encoding="utf-8") != expected_public
        ):
            raise ValueError("generated active design system is missing or stale")
        action = "verified"
    else:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(expected, encoding="utf-8")
        public_projection.parent.mkdir(parents=True, exist_ok=True)
        public_projection.write_text(expected_public, encoding="utf-8")
        action = "updated"

    print(json.dumps({
        "valid": True,
        "action": action,
        "profile_id": payload["profile_id"],
        "release": payload["release"],
        "sha256": source_sha256,
        "projection": str(output),
        "public_projection": str(public_projection),
    }))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "error": str(exc)}), file=sys.stderr)
        raise SystemExit(1)
