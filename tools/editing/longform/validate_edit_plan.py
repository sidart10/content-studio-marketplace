#!/usr/bin/env python3
"""Validate a professional project edit plan against its source inventory."""

from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root


import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


sys.path.insert(0, str(engine_root()))
from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402
from tools.shared.hashing import sha256_file as digest  # noqa: E402


_reexec_in_workspace_venv("yaml")

import yaml

import tools.editing.longform.speech_band_energy as band


ALLOWED_LAYER_TYPES = {"camera", "screen", "remotion", "hyperframes", "broll", "graphic"}
ALLOWED_FITS = {"contain", "cover", "stretch"}
ALLOWED_ANCHORS = {"center", "top", "bottom", "left", "right", "top-left", "top-right", "bottom-left", "bottom-right"}
ALLOWED_ROLES = {"proof", "mechanism", "evidence", "example", "texture", "reset", "transition", "context", "speaker"}
ALLOWED_RIGHTS = {"owned", "licensed", "permission", "fair-use-review", "generated"}
ALLOWED_AUDIO = {"mute", "mix"}
ALLOWED_LOOPS = {"forbid", "allow"}
ALLOWED_ASSET_ORIGINS = {"episode", "shared-library"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}
REQUIRED_BRAND_COMPONENTS = {"episode-title", "chapter-transition", "lower-third", "captions", "end-screen"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--read-only", action="store_true", help="keep nested validation reports outside the project")
    return parser.parse_args()


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def add(errors: list[dict], code: str, location: str, message: str) -> None:
    errors.append({"code": code, "location": location, "message": message})


def number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def project_file(project: Path, value: object) -> Path | None:
    if not isinstance(value, str) or not value:
        return None
    path = (project / value).resolve()
    try:
        path.relative_to(project.resolve())
    except ValueError:
        return None
    return path


def media_duration(path: Path, inventory_by_path: dict[str, dict], project: Path) -> float | None:
    try:
        relative = path.relative_to(project).as_posix()
    except ValueError:
        relative = ""
    known = inventory_by_path.get(relative, {}).get("metadata", {}).get("duration_s")
    if number(known):
        return float(known)
    if path.suffix.lower() in IMAGE_SUFFIXES:
        return None
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    completed = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    try:
        return float(completed.stdout.strip()) if completed.returncode == 0 else None
    except ValueError:
        return None


def validate_transition(errors: list[dict], value: object, location: str, layer_duration: float) -> None:
    if value == "cut":
        return
    if not isinstance(value, dict) or value.get("type") != "fade":
        add(errors, "invalid_transition", location, "must be 'cut' or a fade object")
        return
    duration = value.get("duration_s")
    if not number(duration) or duration <= 0 or duration * 2 > layer_duration + 0.001:
        add(errors, "invalid_transition_duration", location, "fade must be positive and no longer than half the layer slot")


def validate_brand_runtime(errors: list[dict], project: Path, plan_project: object) -> None:
    manifest_path = project / "content-manifest.yaml"
    if not manifest_path.is_file():
        return
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        add(errors, "invalid_manifest", "content-manifest.yaml", "must contain a YAML object")
        return
    if manifest.get("project") != plan_project:
        add(errors, "manifest_project_mismatch", "content-manifest.yaml.project", "manifest and edit plan project values differ")
    if manifest.get("format") == "internal-training-longform":
        if manifest.get("script", {}).get("status") != "source_led_internal_edit":
            add(errors, "internal_edit_source_missing", "content-manifest.yaml.script.status", "must identify the approved source-led internal edit")
        if manifest.get("approvals", {}).get("transcript_edit") != "approved":
            add(errors, "internal_transcript_edit_not_approved", "content-manifest.yaml.approvals.transcript_edit", "must be approved before editing")
        if manifest.get("publish", {}).get("visibility") != "internal_only":
            add(errors, "internal_visibility_missing", "content-manifest.yaml.publish.visibility", "must remain internal only")
        return
    if manifest.get("script", {}).get("locked") is not True:
        add(errors, "script_not_locked", "content-manifest.yaml.script.locked", "must be true before editing")
    # No Visual Production Sheet gate: the Google Sheet was retired on 2026-10-18 (Sid).
    for field in ("scenes", "assets"):
        value = manifest.get(field)
        if not isinstance(value, list) or not value:
            add(errors, f"manifest_{field}_empty", f"content-manifest.yaml.{field}", "must be populated before editing")

    runtime = manifest.get("brand_runtime")
    if not isinstance(runtime, dict):
        add(errors, "brand_runtime_missing", "content-manifest.yaml.brand_runtime", "must declare the channel component runtime")
        return
    required = set(runtime.get("required_components", []))
    if not REQUIRED_BRAND_COMPONENTS.issubset(required):
        add(errors, "brand_components_incomplete", "content-manifest.yaml.brand_runtime.required_components", f"must include {sorted(REQUIRED_BRAND_COMPONENTS)}")
    if runtime.get("status") != "verified":
        add(errors, "brand_runtime_not_verified", "content-manifest.yaml.brand_runtime.status", "must be verified")
    receipt_path = project_file(project, runtime.get("receipt_path"))
    if not receipt_path or not receipt_path.is_file():
        add(errors, "brand_receipt_missing", "content-manifest.yaml.brand_runtime.receipt_path", "must resolve to an existing project file")
        return
    receipt = load(receipt_path)
    if receipt.get("project") != plan_project or receipt.get("status") != "verified" or receipt.get("missing_components"):
        add(errors, "brand_receipt_invalid", "content-manifest.yaml.brand_runtime.receipt_path", "receipt must match the project and verify every required component")
    receipt_components = {
        "chapter-transition" if str(item.get("component_id", "")).startswith("chapter-transition-") else item.get("component_id")
        for item in receipt.get("outputs", [])
        if isinstance(item, dict)
    }
    if not REQUIRED_BRAND_COMPONENTS.issubset(receipt_components):
        add(errors, "brand_receipt_components_missing", "content-manifest.yaml.brand_runtime.receipt_path", "receipt outputs do not cover the required component family")
    for index, output in enumerate(receipt.get("outputs", [])):
        if not isinstance(output, dict):
            add(errors, "brand_output_invalid", f"brand_receipt.outputs[{index}]", "must be an object")
            continue
        output_path = project_file(project, output.get("path"))
        if not output_path or not output_path.is_file():
            add(errors, "brand_output_missing", f"brand_receipt.outputs[{index}].path", "must resolve to an existing project file")
        elif output.get("sha256") != digest(output_path):
            add(errors, "brand_output_hash_mismatch", f"brand_receipt.outputs[{index}].sha256", "does not match the current file")
    locked_sha = manifest.get("script", {}).get("sha256")
    if locked_sha and receipt.get("script_sha256") != locked_sha:
        add(errors, "brand_receipt_stale", "content-manifest.yaml.brand_runtime", "brand assets were not rendered from the current locked script")
    design_sha = manifest.get("design_system", {}).get("sha256") if isinstance(manifest.get("design_system"), dict) else None
    if design_sha and receipt.get("design_system_sha256") != design_sha:
        add(errors, "brand_receipt_design_stale", "content-manifest.yaml.brand_runtime", "brand assets were not rendered from the selected design-system version")



def validate_join_word_ends(errors: list[dict], warnings: list[dict], project: Path, plan: dict, sources: dict) -> list[dict]:
    """Fail cuts that end while high-band speech (a fricative word ending) is still sounding."""
    segments = [segment for segment in plan.get("segments") or [] if isinstance(segment, dict)]
    strict = bool(plan.get("speech_tightening") or plan.get("boundary_refinement"))

    def span(segment: dict) -> tuple[str, float, float] | None:
        start, end = segment.get("source_in_s"), segment.get("source_out_s")
        if not number(start) or not number(end) or end <= start:
            return None
        if segment.get("audio_source_id"):
            audio_in = segment.get("audio_source_in_s")
            if not number(audio_in):
                return None
            return segment["audio_source_id"], float(audio_in), float(audio_in) + end - start
        source = sources.get(segment.get("source_id"))
        if not source or not source.get("metadata", {}).get("has_audio", strict):
            return None
        return segment["source_id"], float(start), float(end)

    joins: list[dict] = []
    for index in range(len(segments) - 1):
        location = f"segments[{index}].source_out_s"
        current, following = span(segments[index]), span(segments[index + 1])
        if current is None:
            continue
        if following and following[0] == current[0] and abs(current[2] - following[1]) < band.CONTIGUOUS_TOLERANCE_S:
            continue
        path = project_file(project, sources.get(current[0], {}).get("path"))
        try:
            if not path or not path.is_file():
                raise RuntimeError("audio source file is missing")
            high, broad = band.cached_band_profile(path).pre_cut_peak(current[2])
        except RuntimeError as exc:
            (errors if strict else warnings).append({
                "code": "join_audio_unverified",
                "location": location,
                "message": f"could not measure word-end energy before the cut: {exc}",
            })
            continue
        retake = segments[index].get("retake_join")
        retake_valid = isinstance(retake, dict) and isinstance(retake.get("note"), str) and bool(retake["note"].strip())
        hot = high is not None and high > band.JOIN_HIGH_BAND_LIMIT_DB
        joins.append({
            "from_segment": segments[index].get("segment_id"),
            "to_segment": segments[index + 1].get("segment_id"),
            "audio_source_id": current[0],
            "cut_s": round(current[2], 6),
            "pre_high_band_db": None if high is None else round(high, 2),
            "pre_broadband_db": None if broad is None else round(broad, 2),
            "hot": hot,
            "retake_join": retake_valid,
        })
        if retake is not None and not retake_valid:
            add(errors, "invalid_retake_join", f"segments[{index}].retake_join", "must be an object with a non-empty note")
        if hot and not retake_valid:
            add(
                errors,
                "join_word_end_clipped",
                location,
                f"high-band (>{band.HIGH_BAND_HZ} Hz) energy reaches +{high:.1f} dB over floor in the last "
                f"{int(band.JOIN_WINDOW_S * 1000)} ms before the cut; run refine_speech_boundaries.py or mark a "
                "deliberate retake join with retake_join.note",
            )
        elif hot:
            warnings.append({"code": "retake_join_hot", "location": location, "message": retake["note"]})
    return joins


def main() -> int:
    args = parse_args()
    plan_path = args.plan.expanduser().resolve()
    plan = load(plan_path)
    project = plan_path.parent.parent.resolve()
    inventory_path = (args.inventory or project / plan.get("inventory_path", "edit/source-inventory.json")).resolve()
    inventory = load(inventory_path)
    errors: list[dict] = []
    warnings: list[dict] = []

    validate_brand_runtime(errors, project, plan.get("project"))

    if plan.get("schema_version") != 2:
        add(errors, "schema_version", "schema_version", "must equal 2")
    if plan.get("project") != inventory.get("project"):
        add(errors, "project_mismatch", "project", "plan and inventory project values differ")

    reference_value = plan.get("reference_profile_path")
    if reference_value is not None:
        reference_path = project_file(project, reference_value)
        if not reference_path or not reference_path.is_file():
            add(errors, "missing_reference_profile", "reference_profile_path", "must resolve inside the project")
        else:
            profile = load(reference_path)
            if profile.get("project") != plan.get("project"):
                add(errors, "reference_project_mismatch", "reference_profile_path", "profile project does not match plan")
            if profile.get("approval", {}).get("status") != "approved":
                add(errors, "reference_not_approved", "reference_profile_path", "reference profile must be approved")
            reference_validator = Path(__file__).with_name("validate_reference_profile.py")
            reference_report = (
                Path(tempfile.gettempdir()) / f"youtube-reference-profile-{os.getpid()}.json"
                if args.read_only
                else project / "edit/verification/reference-profile-validation.json"
            )
            reference_validation = subprocess.run(
                [
                    sys.executable,
                    str(reference_validator),
                    str(reference_path),
                    "--require-approved",
                    "--report",
                    str(reference_report),
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            if reference_validation.returncode != 0:
                add(errors, "invalid_reference_profile", "reference_profile_path", "profile failed structural validation")

    output = plan.get("output")
    if not isinstance(output, dict):
        add(errors, "missing_output", "output", "must be an object")
        output = {}
    for field in ("width", "height", "fps"):
        if not number(output.get(field)) or output[field] <= 0:
            add(errors, "invalid_output", f"output.{field}", "must be a positive number")

    sources = {source.get("source_id"): source for source in inventory.get("sources", [])}
    inventory_by_path = {source.get("path"): source for source in inventory.get("sources", []) if source.get("path")}
    segment_ids: set[str] = set()
    branded_segment_hashes: dict[str, str] = {}
    assembled_duration = 0.0
    segments = plan.get("segments")
    if not isinstance(segments, list) or not segments:
        add(errors, "missing_segments", "segments", "must contain at least one segment")
        segments = []

    for index, segment in enumerate(segments):
        location = f"segments[{index}]"
        identifier = segment.get("segment_id")
        if not identifier or identifier in segment_ids:
            add(errors, "duplicate_segment_id", f"{location}.segment_id", "must be present and unique")
        else:
            segment_ids.add(identifier)
        if segment.get("transition", "cut") != "cut":
            add(errors, "unsupported_segment_transition", f"{location}.transition", "version 2 supports cut only")
        source = sources.get(segment.get("source_id"))
        if source is None:
            add(errors, "unknown_source", f"{location}.source_id", "does not resolve in inventory")
            continue
        source_path_value = str(source.get("path", ""))
        branded_segment = (
            identifier and str(identifier).startswith(("signal-cut", "chapter-", "episode-title", "end-screen"))
        ) or source_path_value.startswith("b-roll/channel-kit/")
        if branded_segment:
            if not segment.get("asset_id"):
                add(errors, "missing_segment_asset_id", f"{location}.asset_id", "branded base segments require registered asset identity")
            if segment.get("asset_origin") not in ALLOWED_ASSET_ORIGINS:
                add(errors, "invalid_segment_asset_origin", f"{location}.asset_origin", f"must be one of {sorted(ALLOWED_ASSET_ORIGINS)}")
            if segment.get("asset_origin") == "shared-library":
                if not isinstance(segment.get("library_asset_id"), str) or not re.fullmatch(r"ytlib-[a-z0-9]+(?:-[a-z0-9]+)+", segment["library_asset_id"]):
                    add(errors, "invalid_segment_library_asset_id", f"{location}.library_asset_id", "must be a stable ytlib ID")
                if not isinstance(segment.get("library_version"), int) or isinstance(segment.get("library_version"), bool) or segment["library_version"] < 1:
                    add(errors, "invalid_segment_library_version", f"{location}.library_version", "must be a positive integer")
            source_hash = source.get("sha256")
            if isinstance(source_hash, str):
                previous = branded_segment_hashes.get(source_hash)
                if previous and not segment.get("reuse_approved"):
                    add(errors, "duplicate_branded_segment_render", location, f"same rendered bytes already used by {previous}; render the intended props or explicitly approve exact reuse")
                branded_segment_hashes[source_hash] = identifier or location
        start = segment.get("source_in_s")
        end = segment.get("source_out_s")
        if not number(start) or not number(end) or start < 0 or end <= start:
            add(errors, "invalid_range", location, "source range must satisfy 0 <= in < out")
            continue
        duration = source.get("metadata", {}).get("duration_s")
        if number(duration) and end > duration + 0.001:
            add(errors, "range_out_of_bounds", f"{location}.source_out_s", f"exceeds source duration {duration}")
        assembled_duration += end - start
        audio_id = segment.get("audio_source_id")
        if audio_id is not None and audio_id not in sources:
            add(errors, "unknown_audio_source", f"{location}.audio_source_id", "does not resolve in inventory")
        elif audio_id is not None:
            audio_source = sources[audio_id]
            audio_start = segment.get("audio_source_in_s")
            if not number(audio_start) or audio_start < 0:
                add(errors, "invalid_audio_range", f"{location}.audio_source_in_s", "must be a non-negative number")
            else:
                audio_duration = audio_source.get("metadata", {}).get("duration_s")
                if number(audio_duration) and audio_start + (end - start) > audio_duration + 0.001:
                    add(errors, "audio_range_out_of_bounds", location, "synchronized audio range exceeds source duration")
            if not audio_source.get("metadata", {}).get("has_audio"):
                add(errors, "audio_stream_missing", f"{location}.audio_source_id", "selected source has no audio stream")

    join_checks = validate_join_word_ends(errors, warnings, project, plan, sources)

    layer_ids: set[str] = set()
    reuse_keys: dict[tuple, str] = {}
    layers = plan.get("layers", [])
    if not isinstance(layers, list):
        add(errors, "invalid_layers", "layers", "must be an array")
        layers = []
    for index, layer in enumerate(layers):
        location = f"layers[{index}]"
        identifier = layer.get("layer_id")
        if not identifier or identifier in layer_ids:
            add(errors, "duplicate_layer_id", f"{location}.layer_id", "must be present and unique")
        else:
            layer_ids.add(identifier)
        if layer.get("type") not in ALLOWED_LAYER_TYPES:
            add(errors, "invalid_layer_type", f"{location}.type", f"must be one of {sorted(ALLOWED_LAYER_TYPES)}")
        if not layer.get("asset_id"):
            add(errors, "missing_asset_id", f"{location}.asset_id", "is required")
        asset_origin = layer.get("asset_origin")
        if asset_origin not in ALLOWED_ASSET_ORIGINS:
            add(errors, "invalid_asset_origin", f"{location}.asset_origin", f"must be one of {sorted(ALLOWED_ASSET_ORIGINS)}")
        elif asset_origin == "shared-library":
            library_asset_id = layer.get("library_asset_id")
            library_version = layer.get("library_version")
            if not isinstance(library_asset_id, str) or not re.fullmatch(r"ytlib-[a-z0-9]+(?:-[a-z0-9]+)+", library_asset_id):
                add(errors, "invalid_library_asset_id", f"{location}.library_asset_id", "must be a stable ytlib ID")
            if not isinstance(library_version, int) or isinstance(library_version, bool) or library_version < 1:
                add(errors, "invalid_library_version", f"{location}.library_version", "must be a positive integer")
            if not isinstance(layer.get("reuse_reason"), str) or not layer["reuse_reason"].strip():
                add(errors, "missing_library_reuse_reason", f"{location}.reuse_reason", "must explain why this shared asset is reused")
        path = project_file(project, layer.get("path"))
        if not path or not path.is_file():
            add(errors, "missing_layer_file", f"{location}.path", "must resolve to an existing project file")

        start = layer.get("timeline_start_s")
        end = layer.get("timeline_end_s")
        slot_duration = float(end - start) if number(start) and number(end) and end > start else 0.0
        if not number(start) or not number(end) or start < 0 or end <= start:
            add(errors, "invalid_layer_range", location, "timeline range must satisfy 0 <= start < end")
        elif end > assembled_duration + 0.001:
            add(errors, "layer_out_of_bounds", f"{location}.timeline_end_s", "exceeds assembled duration")

        for field in ("x", "y", "width", "height", "z_index"):
            if not number(layer.get(field)):
                add(errors, "invalid_layer_geometry", f"{location}.{field}", "must be numeric")
        if all(number(layer.get(field)) for field in ("x", "y", "width", "height")):
            width = output.get("width", 0)
            height = output.get("height", 0)
            if layer["width"] <= 0 or layer["height"] <= 0:
                add(errors, "invalid_layer_geometry", location, "width and height must be positive")
            if layer["x"] < 0 or layer["y"] < 0 or layer["x"] + layer["width"] > width or layer["y"] + layer["height"] > height:
                add(errors, "layer_outside_frame", location, "layer rectangle must stay inside output frame")

        if layer.get("fit") not in ALLOWED_FITS:
            add(errors, "invalid_fit", f"{location}.fit", f"must be one of {sorted(ALLOWED_FITS)}")
        if layer.get("crop_anchor") not in ALLOWED_ANCHORS:
            add(errors, "invalid_crop_anchor", f"{location}.crop_anchor", f"must be one of {sorted(ALLOWED_ANCHORS)}")
        speed = layer.get("speed")
        if not number(speed) or not 0.25 <= speed <= 4.0:
            add(errors, "invalid_speed", f"{location}.speed", "must be between 0.25 and 4.0")
            speed = 1.0
        opacity = layer.get("opacity")
        if not number(opacity) or not 0.0 <= opacity <= 1.0:
            add(errors, "invalid_opacity", f"{location}.opacity", "must be between 0.0 and 1.0")
        if layer.get("loop_policy") not in ALLOWED_LOOPS:
            add(errors, "invalid_loop_policy", f"{location}.loop_policy", f"must be one of {sorted(ALLOWED_LOOPS)}")
        if layer.get("audio_policy") not in ALLOWED_AUDIO:
            add(errors, "invalid_audio_policy", f"{location}.audio_policy", f"must be one of {sorted(ALLOWED_AUDIO)}")
        if layer.get("audio_policy") == "mix" and not 0.5 <= speed <= 2.0:
            add(errors, "unsupported_audio_speed", f"{location}.speed", "mixed layer audio supports speed from 0.5 to 2.0")

        if layer.get("narrative_role") not in ALLOWED_ROLES:
            add(errors, "invalid_narrative_role", f"{location}.narrative_role", f"must be one of {sorted(ALLOWED_ROLES)}")
        if not isinstance(layer.get("script_beat"), str) or not layer.get("script_beat").strip():
            add(errors, "missing_script_beat", f"{location}.script_beat", "must explain the spoken beat served")
        provenance = layer.get("provenance")
        if not isinstance(provenance, dict) or not provenance.get("source") or not provenance.get("owner"):
            add(errors, "missing_provenance", f"{location}.provenance", "must include source and owner")
        rights = layer.get("rights")
        if not isinstance(rights, dict) or rights.get("status") not in ALLOWED_RIGHTS or not rights.get("note"):
            add(errors, "invalid_rights", f"{location}.rights", "must include an allowed status and note")

        validate_transition(errors, layer.get("transition_in"), f"{location}.transition_in", slot_duration)
        validate_transition(errors, layer.get("transition_out"), f"{location}.transition_out", slot_duration)

        if path and path.suffix.lower() not in IMAGE_SUFFIXES:
            source_in = layer.get("source_in_s")
            source_out = layer.get("source_out_s")
            if not number(source_in) or not number(source_out) or source_in < 0 or source_out <= source_in:
                add(errors, "invalid_layer_source_range", location, "video layers require 0 <= source_in_s < source_out_s")
            else:
                duration = media_duration(path, inventory_by_path, project)
                if duration is not None and source_out > duration + 0.001:
                    add(errors, "layer_source_out_of_bounds", f"{location}.source_out_s", f"exceeds source duration {duration}")
                if layer.get("loop_policy") == "allow" and duration is not None and (abs(source_in) > 0.001 or abs(source_out - duration) > 0.05):
                    add(errors, "partial_range_loop_unsupported", location, "looping currently requires the complete source range")
                visible_duration = (source_out - source_in) / speed
                if visible_duration + 0.001 < slot_duration and layer.get("loop_policy") != "allow":
                    add(errors, "implicit_loop_required", location, "source range is shorter than slot; shorten slot or explicitly allow looping")
                reuse_key = (str(path), round(float(source_in), 3), round(float(source_out), 3))
                if reuse_key in reuse_keys and not layer.get("reuse_approved"):
                    add(errors, "unapproved_exact_reuse", location, f"same source range already used by {reuse_keys[reuse_key]}")
                else:
                    reuse_keys[reuse_key] = identifier or location

        if layer.get("audio_policy") == "mix" and path:
            inventory_source = inventory_by_path.get(path.relative_to(project).as_posix())
            if inventory_source and not inventory_source.get("metadata", {}).get("has_audio"):
                add(errors, "layer_audio_missing", f"{location}.audio_policy", "selected layer source has no audio")

    expected = output.get("expected_duration_s")
    if expected is not None and number(expected):
        tolerance = float(output.get("duration_tolerance_s", 0.15))
        if abs(expected - assembled_duration) > tolerance:
            add(errors, "expected_duration_mismatch", "output.expected_duration_s", f"segments total {assembled_duration:.6f}s")
    else:
        warnings.append({"code": "expected_duration_missing", "message": f"derived duration is {assembled_duration:.6f}s"})

    report = {
        "schema_version": 2,
        "plan": str(plan_path),
        "inventory": str(inventory_path),
        "valid": not errors,
        "assembled_duration_s": round(assembled_duration, 6),
        "join_word_end_checks": join_checks,
        "errors": errors,
        "warnings": warnings,
    }
    report_path = (args.report or project / "edit/verification/edit-plan-validation.json").resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"valid": not errors, "errors": len(errors), "warnings": len(warnings), "report": str(report_path)}))
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
