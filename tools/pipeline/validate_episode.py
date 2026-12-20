#!/usr/bin/env python3
"""Validate one governed VID project at its current or requested lifecycle stage.

The default pass is read-only and suitable for agents and warning-only hooks.
Use ``--deep`` to compose the dedicated edit-plan validator when an edit plan
exists. A non-zero exit reports drift; it never changes approval state.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout
from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402
from tools.shared.hashing import sha256_file as digest  # noqa: E402
try:
    from tools.workspace.offload import locate as locate_offloaded  # noqa: E402
except ImportError:
    def locate_offloaded(_project: Path, path: Path) -> Path:
        return path


_reexec_in_workspace_venv("yaml")

import yaml


PLUGIN = engine_root() / "studio-plugin"
sys.path.insert(0, str(PLUGIN))


STAGES = ("research", "script", "visuals", "production", "edit", "packaging", "publish")
STAGE_RANK = {stage: index for index, stage in enumerate(STAGES)}
LIFECYCLE_PHASES = (
    "research",
    "angle_approved",
    "script_drafting",
    "script_locked",
    "timing_ready",
    "visual_planning",
    "asset_production",
    "integration_review",
    "integration_approved",
    "editing",
    "rough_cut_review",
    "rough_cut_approved",
    "packaging",
    "publish_ready",
    "published",
    "measurement",
    "archived",
)
PHASE_TO_STAGE = {
    "research": "research",
    "angle": "research",
    "angle_approved": "research",
    "script": "script",
    "scripting": "script",
    "script_drafting": "script",
    "script_locked": "script",
    "timing_ready": "visuals",
    "visual_planning": "visuals",
    "visuals": "visuals",
    "asset_production": "production",
    "production": "production",
    "integration_review": "production",
    "integration_approved": "production",
    "editing": "edit",
    "edit": "edit",
    "review": "edit",
    "rough_cut_review": "edit",
    "rough_cut_approved": "edit",
    "packaging": "packaging",
    "publish_ready": "publish",
    "publish": "publish",
    "published": "publish",
    "measurement": "publish",
    "archived": "publish",
}
PROJECT_RE = re.compile(r"VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*")
SHA256_RE = re.compile(r"[0-9a-f]{64}")
REQUIRED_BRAND_COMPONENTS = {
    "episode-title",
    "chapter-transition",
    "lower-third",
    "captions",
    "end-screen",
}
ALLOWED_ASPECTS = {"16:9", "9:16", "1:1"}
INACTIVE_SCENE_STATES = {"deferred", "omitted", "not_applicable", "intentional_hold"}
LEGACY_CHANNEL_PROFILE = "sid-youtube-editorial-tactile"
ASSET_ONTOLOGY_CONTRACT = "episode-asset-v1"
ASSET_LIFECYCLE_STATES = {
    "planned",
    "proof",
    "candidate",
    "approved",
    "current",
    "superseded",
    "rejected",
    "archived",
}
ARCHIVED_ASSET_STATES = {"superseded", "rejected", "archived"}
ACTIVE_ASSET_STATES = ASSET_LIFECYCLE_STATES - ARCHIVED_ASSET_STATES
EPISODE_MEDIA_NAME_RE = re.compile(
    r"[a-z0-9]+(?:-[a-z0-9]+)*--"
    r"[a-z0-9]+(?:-[a-z0-9]+)*--"
    r"(?:16x9|9x16|1x1|na)--"
    r"(?:r\d{3}|t\d{2})\.[a-z0-9]+"
)
PRODUCTION_PROFILES = {"lean", "standard", "flagship"}
# video_format: footage-vlog lets a footage-led vlog keep its visual plan local and skip the channel component kit,
# each with a written reason; every other gate (approvals, timing, integration pass, cut QA) still applies.
FOOTAGE_VLOG = "footage-vlog"
INTEGRATION_DURATION_SECONDS = {
    "lean": (45, 90),
    "standard": (90, 150),
    "flagship": (180, 300),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--stage", choices=("auto", *STAGES), default="auto")
    parser.add_argument(
        "--transition-request",
        type=Path,
        help="read-only JSON request proving an adjacent lifecycle transition against the current manifest revision",
    )
    parser.add_argument("--deep", action="store_true", help="also run the dedicated edit-plan validator read-only")
    parser.add_argument("--report", type=Path, help="optional JSON report path; omitted means no filesystem writes")
    return parser.parse_args()


def load_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected YAML object: {path}")
    return payload


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def add(items: list[dict[str, str]], code: str, location: str, message: str) -> None:
    items.append({"code": code, "location": location, "message": message})


def repo_root(project: Path) -> Path | None:
    for parent in (project, *project.parents):
        if (parent / "creator.json").is_file():
            return parent
        if (parent / "AGENTS.md").is_file() and any((parent / name).is_dir() for name in ("workspace", "beru-workspace")):
            return parent
    return None


def resolve_path(project: Path, value: object, *, allow_repo_path: bool = False) -> Path | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if Path(raw).is_absolute():
        return None
    root = repo_root(project)
    if root and (root / "workspace").is_dir() and not (root / "beru-workspace").exists() and raw.startswith("beru-workspace/"):
        raw = "workspace/" + raw.removeprefix("beru-workspace/")
    if allow_repo_path and root and (raw.startswith(("workspace/", "beru-workspace/")) or (root / "creator.json").is_file()):
        split_cand = (root / raw).resolve()
        if (root / "creator.json").is_file() and split_cand.exists():
            candidate = split_cand
        elif raw.startswith(("workspace/", "beru-workspace/")):
            candidate = split_cand
        else:
            candidate = (project / raw).resolve()
    else:
        candidate = (project / raw).resolve()
    allowed_roots = [project.resolve()]
    if allow_repo_path and root:
        allowed_roots.append(root.resolve())
    if not any(candidate == allowed or allowed in candidate.parents for allowed in allowed_roots):
        return None
    return locate_offloaded(project, candidate)


def approved(value: object) -> bool:
    return isinstance(value, str) and (value.startswith("approved") or value.startswith("not_applicable"))


SUPERSEDING_ROUTES = {"editing.final_master"}
_route_proofs: dict[tuple[str, str], str | None] = {}


def superseded_by_route(
    project: Path,
    manifest: dict[str, Any],
    location: str,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> bool:
    """Accept a pilot gate as historical only when the route that replaced it is proven.

    A superseded block names its replacement and a reconciliation receipt; the receipt must
    bind this project to the exact final master bytes. Returns False when the block is not
    marked superseded, so the caller runs its normal checks.
    """
    state = manifest.get(location)
    if not isinstance(state, dict) or state.get("status") != "superseded":
        return False
    route = state.get("superseded_by")
    if route not in SUPERSEDING_ROUTES:
        add(errors, "superseded_route_invalid", f"{location}.superseded_by", f"must be one of {sorted(SUPERSEDING_ROUTES)}")
        return True
    receipt_state = state.get("reconciliation_receipt")
    key = (str(project.resolve()), json.dumps(receipt_state, sort_keys=True, default=str))
    if key not in _route_proofs:
        _route_proofs[key] = route_proof_problem(project, manifest, receipt_state)
    problem = _route_proofs[key]
    if problem:
        add(errors, "superseded_route_unproven", f"{location}.reconciliation_receipt", problem)
    else:
        add(warnings, "pilot_gate_superseded", location, f"historical pilot record; superseded by {route}")
    return True


def route_proof_problem(project: Path, manifest: dict[str, Any], receipt_state: object) -> str | None:
    if not isinstance(receipt_state, dict):
        return "must identify the reconciliation receipt path and SHA-256"
    receipt_path = resolve_path(project, receipt_state.get("path"))
    if not receipt_path or not receipt_path.is_file():
        return "receipt must exist inside the project"
    if receipt_state.get("sha256") != digest(receipt_path):
        return "receipt SHA-256 does not match the current file"
    try:
        receipt = load_json(receipt_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return f"receipt is not valid JSON: {exc}"
    editing = manifest.get("editing")
    master = editing.get("final_master") if isinstance(editing, dict) else None
    if not isinstance(master, dict):
        return "editing.final_master must identify the exact final master"
    master_path = resolve_path(project, master.get("path"))
    if not master_path or not master_path.is_file():
        return "editing.final_master.path must exist inside the project"
    master_sha = digest(master_path)
    if master.get("sha256") != master_sha:
        return "editing.final_master.sha256 does not match the current file"
    if receipt.get("project") != project.name or receipt.get("final_master_sha256") != master_sha:
        return "receipt must bind this project to the current final master SHA-256"
    return None


def historical_asset(item: dict[str, Any]) -> bool:
    """A superseded pilot record kept for provenance; its original path is never rewritten."""
    return item.get("historical") is True and item.get("lifecycle_status") in ARCHIVED_ASSET_STATES


def validate_transition_request(
    project: Path,
    manifest_path: Path,
    manifest: dict[str, Any],
    request_path: Path,
    errors: list[dict[str, str]],
) -> dict[str, Any]:
    """Authorize, but never perform, one lifecycle transition."""
    try:
        request = load_json(request_path.expanduser().resolve())
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        add(errors, "transition_request_invalid", "transition_request", str(exc))
        return {"allowed": False}

    current = str(manifest.get("phase") or "")
    source = str(request.get("from_phase") or "")
    target = str(request.get("to_phase") or "")
    if current not in LIFECYCLE_PHASES:
        add(errors, "lifecycle_phase_invalid", "phase", "must be a canonical lifecycle phase")
    if source != current:
        add(errors, "transition_source_mismatch", "transition_request.from_phase", "must equal the manifest phase")
    if target not in LIFECYCLE_PHASES:
        add(errors, "transition_target_invalid", "transition_request.to_phase", "must be a canonical lifecycle phase")

    expected_revision = digest(manifest_path)
    if request.get("canonical_revision") != expected_revision:
        add(
            errors,
            "transition_revision_stale",
            "transition_request.canonical_revision",
            "must equal the exact current content-manifest.yaml SHA-256",
        )
    capability = request.get("requesting_capability")
    if not isinstance(capability, str) or not capability.strip():
        add(errors, "transition_capability_missing", "transition_request.requesting_capability", "must identify the requesting skill or tool")

    if current in LIFECYCLE_PHASES and target in LIFECYCLE_PHASES:
        current_rank = LIFECYCLE_PHASES.index(current)
        target_rank = LIFECYCLE_PHASES.index(target)
        if target_rank > current_rank + 1:
            add(errors, "transition_skip_forbidden", "transition_request.to_phase", "forward transitions must be adjacent")
        elif target_rank == current_rank:
            add(errors, "transition_noop", "transition_request.to_phase", "must differ from the current phase")
        elif target_rank < current_rank:
            invalidates = request.get("invalidates")
            required_invalidations = set(LIFECYCLE_PHASES[target_rank + 1 : current_rank + 1])
            if not isinstance(invalidates, list) or set(invalidates) != required_invalidations:
                add(
                    errors,
                    "backward_transition_invalidation_missing",
                    "transition_request.invalidates",
                    f"backward transitions must invalidate exactly these downstream phase surfaces: {sorted(required_invalidations)}",
                )

    receipts = request.get("gate_receipts")
    if target in LIFECYCLE_PHASES and current in LIFECYCLE_PHASES:
        if LIFECYCLE_PHASES.index(target) > LIFECYCLE_PHASES.index(current):
            pointers = request.get("artifact_pointers")
            pointer_hashes: dict[str, str] = {}
            if not isinstance(pointers, list) or not pointers:
                add(errors, "transition_artifact_pointer_missing", "transition_request.artifact_pointers", "forward transitions require exact artifact pointers")
            else:
                for index, pointer in enumerate(pointers):
                    _, pointer_sha = exact_file(
                        project,
                        pointer,
                        f"transition_request.artifact_pointers[{index}]",
                        errors,
                    )
                    artifact_id = pointer.get("artifact_id") if isinstance(pointer, dict) else None
                    if not isinstance(artifact_id, str) or not artifact_id.strip():
                        add(errors, "transition_artifact_identity_missing", f"transition_request.artifact_pointers[{index}].artifact_id", "must bind an artifact identity")
                    elif pointer_sha:
                        pointer_hashes[artifact_id] = pointer_sha
            if not isinstance(receipts, list) or not receipts:
                add(errors, "transition_gate_receipt_missing", "transition_request.gate_receipts", "forward transitions require immutable gate receipt identities")
            else:
                for index, receipt in enumerate(receipts):
                    location = f"transition_request.gate_receipts[{index}]"
                    receipt_path = resolve_path(project, receipt.get("path")) if isinstance(receipt, dict) else None
                    if receipt_path and receipt_path.is_file():
                        try:
                            payload = load_json(receipt_path)
                        except (OSError, ValueError, json.JSONDecodeError) as exc:
                            add(errors, "transition_gate_receipt_invalid", location, str(exc))
                        else:
                            artifact_id = receipt.get("artifact_id")
                            rubric = receipt.get("rubric")
                            if (
                                not isinstance(artifact_id, str)
                                or artifact_id not in pointer_hashes
                                or not isinstance(rubric, str)
                                or not rubric.strip()
                                or payload.get("artifact_id") != artifact_id
                                or payload.get("rubric") != rubric
                                or payload.get("applies_to_phase") != target
                            ):
                                add(errors, "transition_gate_receipt_unrelated", location, "receipt must bind the requested phase, rubric, and exact artifact identity")
                            else:
                                validate_human_receipt(
                                    project,
                                    receipt,
                                    pointer_hashes[artifact_id],
                                    rubric,
                                    errors,
                                    location,
                                )
                    else:
                        exact_file(
                        project,
                        receipt,
                        location,
                        errors,
                    )

    conditional = request.get("conditional_gates", [])
    if not isinstance(conditional, list):
        add(errors, "conditional_gates_invalid", "transition_request.conditional_gates", "must be a list")
    else:
        for index, gate in enumerate(conditional):
            if not isinstance(gate, dict) or gate.get("status") not in {"satisfied", "waived"}:
                add(
                    errors,
                    "conditional_gate_unresolved",
                    f"transition_request.conditional_gates[{index}]",
                    "each applicable gate must be satisfied or explicitly waived",
                )
    return {
        "allowed": not any(item["code"].startswith("transition_") or item["code"].startswith("lifecycle_") or item["code"].startswith("conditional_") for item in errors),
        "from_phase": current,
        "to_phase": target,
        "canonical_revision": expected_revision,
    }


def validate_asset_ontology(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
    *,
    production: bool,
) -> None:
    ontology = manifest.get("asset_ontology")
    if not isinstance(ontology, dict):
        if production:
            add(
                warnings,
                "asset_ontology_legacy_missing",
                "asset_ontology",
                "legacy project has no episode-asset-v1 pointer; reconcile before creating or revising more media",
            )
        return
    expected = {
        "schema_version": 1,
        "contract": ASSET_ONTOLOGY_CONTRACT,
        "archive_root": "_archive",
        "duplicate_policy": "alias-or-receipt",
        "deletion_policy": "explicit-human-approval",
    }
    for field, value in expected.items():
        if ontology.get(field) != value:
            add(errors, "asset_ontology_invalid", f"asset_ontology.{field}", f"must equal {value!r}")

    primary_groups: dict[tuple[str, str, str], list[str]] = {}
    current_groups: dict[tuple[str, str, str], list[str]] = {}
    for collection_name in ("assets", "render_outputs"):
        collection = manifest.get(collection_name)
        if collection is None:
            continue
        if not isinstance(collection, list):
            add(errors, "asset_collection_invalid", collection_name, "must be a list")
            continue
        seen_paths: dict[str, str] = {}
        for index, item in enumerate(collection):
            if not isinstance(item, dict):
                continue
            location = f"{collection_name}[{index}]"
            item_id = item.get("id") or item.get("asset_id") or location
            path_value = item.get("path")
            path_is_archive = isinstance(path_value, str) and (
                path_value == "_archive" or path_value.startswith("_archive/")
            )
            lifecycle = item.get("lifecycle_status")
            contract = item.get("naming_contract")

            if lifecycle is not None and lifecycle not in ASSET_LIFECYCLE_STATES:
                add(
                    errors,
                    "asset_lifecycle_invalid",
                    f"{location}.lifecycle_status",
                    f"must be one of {sorted(ASSET_LIFECYCLE_STATES)}",
                )
            if item.get("historical") is True and not historical_asset(item):
                add(
                    errors,
                    "historical_asset_invalid",
                    f"{location}.lifecycle_status",
                    "historical records must be superseded, rejected, or archived",
                )
            if historical_asset(item) and not str(item.get("historical_note") or "").strip():
                add(errors, "historical_note_missing", f"{location}.historical_note", "say why this record is historical")
            if lifecycle in ARCHIVED_ASSET_STATES and not path_is_archive and not historical_asset(item):
                add(
                    errors,
                    "archived_asset_on_active_surface",
                    f"{location}.path",
                    "superseded, rejected, and archived assets must live under _archive/",
                )
            if lifecycle in ACTIVE_ASSET_STATES and path_is_archive:
                add(
                    errors,
                    "active_asset_in_archive",
                    f"{location}.path",
                    "planned, proof, candidate, approved, and current assets cannot live under _archive/",
                )
            if item.get("primary") is True and lifecycle in ARCHIVED_ASSET_STATES:
                add(
                    errors,
                    "archived_asset_primary",
                    f"{location}.primary",
                    "an archived asset cannot remain primary",
                )

            if contract == ASSET_ONTOLOGY_CONTRACT:
                for field in ("lifecycle_status", "asset_role", "aspect_ratio"):
                    if not item.get(field):
                        add(errors, "asset_ontology_field_missing", f"{location}.{field}", "is required by episode-asset-v1")
                if not isinstance(item.get("revision"), int) and not isinstance(item.get("take"), int):
                    add(errors, "asset_revision_missing", location, "requires an integer revision or take")
                if isinstance(path_value, str) and not path_is_archive:
                    filename = Path(path_value).name
                    if not EPISODE_MEDIA_NAME_RE.fullmatch(filename):
                        add(
                            errors,
                            "asset_filename_invalid",
                            f"{location}.path",
                            "must match <scene-id>--<asset-role>--<aspect-token>--rNNN.ext or --tNN.ext",
                        )
                if item.get("primary") is True:
                    group = (
                        str(item.get("scene_id") or item.get("scene") or ""),
                        str(item.get("asset_role") or ""),
                        str(item.get("aspect_ratio") or ""),
                    )
                    primary_groups.setdefault(group, []).append(str(item_id))
                if lifecycle == "current":
                    group = (
                        str(item.get("scene_id") or item.get("scene") or ""),
                        str(item.get("asset_role") or ""),
                        str(item.get("aspect_ratio") or ""),
                    )
                    if all(group):
                        current_groups.setdefault(group, []).append(str(item_id))

            if isinstance(path_value, str) and not item.get("alias_of"):
                prior = seen_paths.get(path_value)
                if prior:
                    add(
                        warnings,
                        "duplicate_manifest_path",
                        f"{location}.path",
                        f"same non-alias path is also registered by {prior}",
                    )
                else:
                    seen_paths[path_value] = str(item_id)

    for group, ids in primary_groups.items():
        if len(ids) > 1:
            add(
                errors,
                "multiple_primary_assets",
                "assets/render_outputs",
                f"scene/role/aspect group {group!r} has multiple primaries: {ids}",
            )
    for group, ids in current_groups.items():
        if len(ids) > 1:
            add(
                errors,
                "multiple_current_assets",
                "assets/render_outputs",
                f"scene/role/aspect group {group!r} has multiple current Asset Versions: {ids}",
            )


def validate_design_system(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
) -> bool:
    state = manifest.get("design_system")
    if not isinstance(state, dict):
        add(errors, "design_system_missing", "design_system", "must point to the exact external design profile used by renderers")
        return False
    if state.get("schema_version") != 1:
        add(errors, "design_system_contract_version", "design_system.schema_version", "must equal 1")

    source = resolve_path(project, state.get("source"), allow_repo_path=True)
    if not source or not source.is_file():
        add(errors, "design_system_source_missing", "design_system.source", "must resolve to an existing repository-local JSON profile")
        return False
    recorded_sha = state.get("sha256")
    actual_sha = digest(source)
    if not isinstance(recorded_sha, str) or not SHA256_RE.fullmatch(recorded_sha):
        add(errors, "design_system_hash_missing", "design_system.sha256", "must contain the exact profile SHA-256")
    elif recorded_sha != actual_sha:
        add(errors, "design_system_hash_stale", "design_system.sha256", "does not match the current design profile bytes")

    try:
        profile = load_json(source)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        add(errors, "design_system_invalid", "design_system.source", str(exc))
        return False
    if profile.get("schema_version") != 1:
        add(errors, "design_system_profile_version", "design_system.source", "profile schema_version must equal 1")
    for field in ("profile_id", "release"):
        if state.get(field) != profile.get(field):
            add(errors, "design_system_identity_mismatch", f"design_system.{field}", "must match the referenced profile")
    if manifest.get("brand_profile") != profile.get("profile_id"):
        add(errors, "brand_profile_mismatch", "brand_profile", "must match design_system.profile_id")
    if manifest.get("brand_version") != profile.get("release"):
        add(errors, "brand_version_mismatch", "brand_version", "must match design_system.release")
    overrides = state.get("overrides")
    if not isinstance(overrides, dict):
        add(errors, "design_system_overrides_invalid", "design_system.overrides", "must be an object, even when empty")
    return True


def stage_at_least(stage: str, target: str) -> bool:
    return STAGE_RANK[stage] >= STAGE_RANK[target]


def strategy_fields(manifest: dict[str, Any], warnings: list[dict[str, str]]) -> None:
    """Light check of the optional strategy block (pillar 1-4, funnel stage) the content calendar reads."""
    strategy = manifest.get("strategy")
    if not isinstance(strategy, dict) or not strategy.get("pillar") or not strategy.get("stage"):
        add(warnings, "strategy_missing", "strategy", "no pillar/stage; the calendar falls back to the idea bank (set strategy: {pillar, stage, reason})")
        return
    if str(strategy["pillar"]) not in {"1", "2", "3", "4"}:
        add(warnings, "strategy_pillar_invalid", "strategy.pillar", "pillar must be 1-4 (audience-profile.md)")
    if strategy["stage"] not in {"tofu", "mofu", "bofu"}:
        add(warnings, "strategy_stage_invalid", "strategy.stage", "stage must be tofu, mofu or bofu")


def derive_stage(manifest: dict[str, Any], requested: str, warnings: list[dict[str, str]]) -> str:
    if requested != "auto":
        return requested
    phase = str(manifest.get("phase", "research"))
    stage = PHASE_TO_STAGE.get(phase)
    if stage:
        return stage
    add(warnings, "unknown_phase", "phase", f"{phase!r} is not mapped; validated as research")
    return "research"


# `phase` is hand-edited and can lag behind what already happened. Aliases place the short phase names on the
# lifecycle so evidence can be compared with them; an unknown phase counts as research.
PHASE_ALIASES = {
    "angle": "research",
    "script": "script_drafting",
    "scripting": "script_drafting",
    "visuals": "visual_planning",
    "production": "asset_production",
    "edit": "editing",
    "review": "rough_cut_review",
    "publish": "publish_ready",
}
RELEASES_REL = Path("2-Areas/content-creation/releases.yaml")


def lifecycle_rank(phase: object) -> int:
    name = PHASE_ALIASES.get(str(phase), str(phase))
    return LIFECYCLE_PHASES.index(name) if name in LIFECYCLE_PHASES else 0


def find_releases(project: Path) -> Path | None:
    """releases.yaml lives in the active workspace layout (split releases.yaml or embedded Area)."""
    for parent in project.parents:
        if (parent / "creator.json").is_file():
            cand = parent / "releases.yaml"
            return cand if cand.is_file() else None
        candidate = parent / RELEASES_REL
        if candidate.is_file():
            return candidate
    layout = resolve_layout()
    return layout.releases_path if layout.releases_path.is_file() else None


def phase_evidence(project: Path, manifest: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(location, evidence, lifecycle phase it implies) for every sign that the project got further than `phase`."""
    found: list[tuple[str, str, str]] = []
    approvals = manifest.get("approvals") or {}
    if str(approvals.get("rough_cut") or "").startswith("approved"):
        found.append(("approvals.rough_cut", "rough cut approved", "rough_cut_approved"))
    if str(approvals.get("packaging") or "").startswith("approved"):
        found.append(("approvals.packaging", "packaging approved", "packaging"))
    master = project / "exports/master"
    if master.is_dir():
        files = sorted(p.name for p in master.iterdir() if p.is_file() and not p.name.startswith("."))
        if files:
            found.append(("exports/master", f"{len(files)} file(s) in exports/master/ (e.g. {files[0]})", "publish_ready"))
    releases = find_releases(project)
    if releases:
        # Only a confirmed live post proves publication. An `unmatched` row is a post the daily check found but nobody has
        # tied to this video's master yet (its master is never guessed), so it is reported for confirmation, not counted.
        rows = [row for row in (load_yaml(releases).get("rows") or []) if isinstance(row, dict) and row.get("vid") == project.name
                and row.get("status") in ("live", "broken")]
        if rows:
            platforms = sorted({str(row.get("platform")) for row in rows})
            found.append((str(RELEASES_REL), f"{len(rows)} release row(s) in releases.yaml ({', '.join(platforms)})", "published"))
    return found


def validate_phase_evidence(project: Path, manifest: dict[str, Any], stage: str, warnings: list[dict[str, str]]) -> str:
    """Warn when evidence shows a later phase than `phase`; return the furthest stage that phase or evidence shows."""
    releases = find_releases(project)
    if releases:
        unmatched = [r for r in (load_yaml(releases).get("rows") or []) if isinstance(r, dict) and r.get("vid") == project.name
                     and r.get("status") == "unmatched"]
        for r in unmatched:
            add(warnings, "release_unmatched", str(RELEASES_REL),
                f"{r.get('release_id')} looks like this video but isn't tied to a master yet; confirm it, then releases.py record it")
    phase = manifest.get("phase", "research")
    current = lifecycle_rank(phase)
    furthest = stage
    for location, evidence, implied in phase_evidence(project, manifest):
        if LIFECYCLE_PHASES.index(implied) > current:
            add(warnings, "phase_behind_evidence", location, f"phase is {phase!r} but {evidence} implies {implied}")
        implied_stage = PHASE_TO_STAGE[implied]
        if STAGE_RANK[implied_stage] > STAGE_RANK[furthest]:
            furthest = implied_stage
    return furthest


def validate_angle(manifest: dict[str, Any], stage: str, errors: list[dict[str, str]]) -> None:
    """From the script stage on (long-form, Shorts and footage vlogs alike) the angle must carry Sid's approval."""
    angle = (manifest.get("approvals") or {}).get("topic_and_angle")
    if stage_at_least(stage, "script") and not str(angle or "").startswith("approved"):
        add(errors, "angle_not_approved", "approvals.topic_and_angle", f"is {angle!r} but the project has reached the {stage} stage (by phase or evidence); must start with 'approved'")


def validate_script(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> tuple[Path | None, str | None, list[str]]:
    state = manifest.get("script")
    if not isinstance(state, dict):
        add(errors, "script_contract_missing", "script", "must be an object")
        return None, None, []
    path = resolve_path(project, state.get("path"))
    if not path or not path.is_file():
        add(errors, "script_missing", "script.path", "must resolve to an existing project file")
        return None, None, []
    if state.get("locked") is not True:
        add(errors, "script_not_locked", "script.locked", "must be true at this lifecycle stage")
    actual_sha = digest(path)
    recorded_sha = state.get("sha256")
    if not isinstance(recorded_sha, str) or not SHA256_RE.fullmatch(recorded_sha):
        add(errors, "script_hash_missing", "script.sha256", "must contain the locked script SHA-256")
    elif recorded_sha != actual_sha:
        add(errors, "script_hash_stale", "script.sha256", "does not match the current script bytes")

    text = path.read_text(encoding="utf-8")
    titles = [match.strip() for match in re.findall(r"^#\s+(.+?)\s*$", text, re.MULTILINE)]
    if len(titles) != 1:
        add(errors, "script_h1_count", str(path.relative_to(project)), f"requires exactly one H1; found {len(titles)}")
    elif len(titles[0]) > 80:
        add(warnings, "long_episode_title", str(path.relative_to(project)), "H1 exceeds 80 characters; test title-card fit")
    chapters = [match.strip() for match in re.findall(r"^##\s+(?:Chapter\s+\d+\s*[-:–—]\s*)?(.+?)\s*$", text, re.MULTILINE | re.IGNORECASE)]
    if not chapters:
        add(warnings, "chapters_missing", str(path.relative_to(project)), "no H2 chapters found; the episode renderer cannot derive chapter cards")
    duplicates = sorted({chapter for chapter in chapters if chapters.count(chapter) > 1})
    if duplicates:
        add(warnings, "duplicate_chapter_titles", str(path.relative_to(project)), f"duplicate headings: {duplicates}")
    if any(len(chapter) > 48 for chapter in chapters):
        add(warnings, "long_chapter_title", str(path.relative_to(project)), "one or more H2 headings exceed the 48-character Signal Cut contract")
    return path, actual_sha, chapters


def validate_visuals(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
    *,
    production: bool,
) -> None:
    # The per-video Visual Production Google Sheet was retired on 2026-10-18 (Sid: "Why do we need a Google Sheet for
    # visual production?"). visual-plan.md plus the manifest's scenes and assets are the plan; an old
    # `visual_production_sheet` block in a manifest is history and is not checked.
    if not approved((manifest.get("approvals") or {}).get("visual_direction")):
        add(errors, "visual_direction_not_approved", "approvals.visual_direction", "must record explicit approval")
    visual_plan = project / "visual-plan.md"
    if not visual_plan.is_file():
        add(errors, "visual_plan_missing", "visual-plan.md", "must exist for visual planning and later stages")

    scenes = manifest.get("scenes")
    assets = manifest.get("assets")
    if not isinstance(scenes, list) or not scenes:
        add(errors, "scenes_empty", "scenes", "must contain the script-aligned scene plan")
        scenes = []
    if not isinstance(assets, list) or not assets:
        add(errors, "assets_empty", "assets", "must contain registered requirements or produced assets")
        assets = []

    scene_ids: set[str] = set()
    for index, scene in enumerate(scenes):
        location = f"scenes[{index}]"
        if not isinstance(scene, dict):
            add(errors, "scene_invalid", location, "must be an object")
            continue
        scene_id = scene.get("id")
        if not isinstance(scene_id, str) or not scene_id or scene_id in scene_ids:
            add(errors, "scene_id_invalid", f"{location}.id", "must be present and unique")
        else:
            scene_ids.add(scene_id)
        for field in ("purpose", "visual_type", "renderer", "status"):
            if not isinstance(scene.get(field), str) or not scene[field].strip():
                add(errors, "scene_field_missing", f"{location}.{field}", "must be non-empty")
        aspects = scene.get("aspect_ratios")
        if not isinstance(aspects, list) or not aspects:
            add(errors, "scene_aspects_missing", f"{location}.aspect_ratios", "must name at least one aspect ratio")
        elif any(aspect not in ALLOWED_ASPECTS for aspect in aspects):
            add(errors, "scene_aspect_invalid", f"{location}.aspect_ratios", f"allowed values are {sorted(ALLOWED_ASPECTS)}")
        if scene.get("status") not in INACTIVE_SCENE_STATES and not scene.get("script_span"):
            add(warnings, "scene_script_span_missing", f"{location}.script_span", "record the exact spoken beat this scene serves")

    asset_ids: set[str] = set()
    covered_scenes: set[str] = set()
    for index, asset in enumerate(assets):
        location = f"assets[{index}]"
        if not isinstance(asset, dict):
            add(errors, "asset_invalid", location, "must be an object")
            continue
        asset_id = asset.get("id") or asset.get("asset_id")
        if not isinstance(asset_id, str) or not asset_id or asset_id in asset_ids:
            add(errors, "asset_id_invalid", f"{location}.id", "must be present and unique")
        else:
            asset_ids.add(asset_id)
        scene_id = asset.get("scene_id")
        if isinstance(scene_id, str):
            covered_scenes.add(scene_id)
            if scene_ids and scene_id not in scene_ids:
                add(errors, "asset_scene_unknown", f"{location}.scene_id", "does not resolve to a manifest scene")
        classification = asset.get("reuse_classification")
        if classification == "shared-library":
            if not asset.get("library_asset_id") or not isinstance(asset.get("library_version"), int) or not asset.get("reuse_reason"):
                add(errors, "shared_asset_identity_incomplete", location, "requires library_asset_id, positive integer library_version, and reuse_reason")
        asset_path = asset.get("path")
        if production and asset_path:
            resolved = resolve_path(project, asset_path, allow_repo_path=True)
            if (not resolved or not resolved.is_file()) and historical_asset(asset):
                add(warnings, "historical_asset_not_on_disk", f"{location}.path", "historical record; original path kept as provenance")
            elif not resolved or not resolved.is_file():
                add(errors, "asset_file_missing", f"{location}.path", "must resolve to an existing project or repository file")

    for scene in scenes:
        if not isinstance(scene, dict) or not isinstance(scene.get("id"), str):
            continue
        if production and scene.get("status") not in INACTIVE_SCENE_STATES and scene["id"] not in covered_scenes:
            add(warnings, "scene_asset_unregistered", f"scenes.{scene['id']}", "no manifest asset currently points to this scene")

    derivatives = str((manifest.get("packaging") or {}).get("derivatives", "pending"))
    if derivatives not in {"pending", "not_requested", "not_applicable"} and scenes:
        if not any("9:16" in (scene.get("aspect_ratios") or []) for scene in scenes if isinstance(scene, dict)):
            add(warnings, "vertical_plan_missing", "scenes", "derivatives are planned but no scene declares 9:16")


SOCIAL_STATUSES = {"draft", "approved", "scheduled", "published", "rejected"}


def validate_social(project: Path, manifest: dict[str, Any], errors: list[dict[str, str]]) -> None:
    """Light structural check of packaging.social; social-derivatives owns the deep check (hashes, copy guards)."""
    social = (manifest.get("packaging") or {}).get("social")
    if social is None:
        return
    if not isinstance(social, list):
        add(errors, "social_entries_invalid", "packaging.social", "must be a list")
        return
    for index, entry in enumerate(social):
        location = f"packaging.social[{index}]"
        if not isinstance(entry, dict) or not entry.get("path") or not entry.get("id"):
            add(errors, "social_entry_incomplete", location, "needs id and path")
            continue
        if entry.get("status") not in SOCIAL_STATUSES:
            add(errors, "social_status_unknown", f"{location}.status", f"must be one of {sorted(SOCIAL_STATUSES)}")
        if entry.get("status") in {"scheduled", "published"} and not entry.get("release_receipt"):
            add(errors, "social_publish_without_receipt", location, "scheduled or published needs a publish-video release receipt")
        resolved = resolve_path(project, entry["path"])
        if not resolved or not resolved.exists():
            add(errors, "social_file_missing", f"{location}.path", "must resolve to an existing file or folder in the project")


def validate_brand_runtime(
    project: Path,
    manifest: dict[str, Any],
    script_sha: str | None,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    if superseded_by_route(project, manifest, "brand_runtime", errors, warnings):
        return
    runtime = manifest.get("brand_runtime")
    if (manifest.get("video_format") == FOOTAGE_VLOG and isinstance(runtime, dict)
            and runtime.get("status") == "not_applicable"):
        # A footage-led vlog may deliberately use plain titles instead of the channel component kit.
        if not str(runtime.get("reason") or "").strip():
            add(errors, "brand_runtime_na_reason_missing", "brand_runtime.reason", "not_applicable needs a written reason")
        elif not approved((manifest.get("approvals") or {}).get("visual_direction")):
            add(errors, "brand_runtime_na_without_visual_approval", "approvals.visual_direction",
                "skipping the channel kit needs the visual direction that replaces it approved")
        else:
            add(warnings, "brand_runtime_not_applicable", "brand_runtime", "footage-vlog: channel component kit not used (" + str(runtime["reason"])[:80] + ")")
        return
    if isinstance(runtime, dict) and runtime.get("status") == "retired":
        # The July 2026 Remotion Core Video Kit is retired (2026-10-18): the live looks are the sketchnote and editorial
        # styles rendered in HyperFrames, so a video declares the kit retired with a reason instead of verifying it.
        if not str(runtime.get("reason") or "").strip():
            add(errors, "brand_runtime_retired_reason_missing", "brand_runtime.reason", "status retired needs a written reason")
        else:
            add(warnings, "brand_runtime_retired", "brand_runtime", "channel component kit retired (" + str(runtime["reason"])[:80] + ")")
        return
    if not isinstance(runtime, dict):
        add(errors, "brand_runtime_missing", "brand_runtime", "must declare and verify the channel component runtime")
        return
    required = set(runtime.get("required_components") or [])
    if not REQUIRED_BRAND_COMPONENTS.issubset(required):
        add(errors, "brand_components_incomplete", "brand_runtime.required_components", f"must include {sorted(REQUIRED_BRAND_COMPONENTS)}")
    if runtime.get("status") != "verified":
        add(errors, "brand_runtime_not_verified", "brand_runtime.status", "must equal verified")
    recorded_script_sha = runtime.get("verified_script_sha256")
    if script_sha and recorded_script_sha != script_sha:
        add(errors, "brand_runtime_stale", "brand_runtime.verified_script_sha256", "must match the locked script")
    receipt_path = resolve_path(project, runtime.get("receipt_path"))
    if not receipt_path or not receipt_path.is_file():
        add(errors, "brand_receipt_missing", "brand_runtime.receipt_path", "must resolve to an existing project file")
        return
    try:
        receipt = load_json(receipt_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        add(errors, "brand_receipt_invalid", "brand_runtime.receipt_path", str(exc))
        return
    if receipt.get("project") != project.name or receipt.get("status") != "verified" or receipt.get("missing_components"):
        add(errors, "brand_receipt_invalid", "brand_runtime.receipt_path", "must verify this project with no missing components")
    if script_sha and receipt.get("script_sha256") != script_sha:
        add(errors, "brand_receipt_stale", "brand_runtime.receipt_path", "receipt script hash does not match the locked script")
    design_sha = (manifest.get("design_system") or {}).get("sha256") if isinstance(manifest.get("design_system"), dict) else None
    if design_sha and receipt.get("design_system_sha256") != design_sha:
        add(errors, "brand_receipt_design_stale", "brand_runtime.receipt_path", "receipt design-system hash does not match the selected profile")
    components = {
        "chapter-transition" if str(item.get("component_id", "")).startswith("chapter-transition-") else item.get("component_id")
        for item in receipt.get("outputs", [])
        if isinstance(item, dict)
    }
    if not REQUIRED_BRAND_COMPONENTS.issubset(components):
        add(errors, "brand_receipt_components_missing", "brand_runtime.receipt_path", "receipt lacks one or more required component families")
    for index, output in enumerate(receipt.get("outputs", [])):
        if not isinstance(output, dict):
            add(errors, "brand_output_invalid", f"brand_receipt.outputs[{index}]", "must be an object")
            continue
        output_path = resolve_path(project, output.get("path"))
        if not output_path or not output_path.is_file():
            add(errors, "brand_output_missing", f"brand_receipt.outputs[{index}].path", "must exist inside the project")
        elif output.get("sha256") != digest(output_path):
            add(errors, "brand_output_hash_mismatch", f"brand_receipt.outputs[{index}].sha256", "does not match the current file")


def exact_file(
    project: Path,
    state: object,
    location: str,
    errors: list[dict[str, str]],
    *,
    allow_repo_path: bool = False,
) -> tuple[Path | None, str | None]:
    if not isinstance(state, dict):
        add(errors, f"{location.replace('.', '_')}_missing", location, "must identify an exact file and SHA-256")
        return None, None
    path = resolve_path(project, state.get("path"), allow_repo_path=allow_repo_path)
    recorded_sha = state.get("sha256")
    if not path or not path.is_file():
        add(errors, f"{location.replace('.', '_')}_missing", f"{location}.path", "must resolve to an existing file")
        return None, recorded_sha if isinstance(recorded_sha, str) else None
    actual_sha = digest(path)
    if not isinstance(recorded_sha, str) or not SHA256_RE.fullmatch(recorded_sha):
        add(errors, f"{location.replace('.', '_')}_hash_missing", f"{location}.sha256", "must contain the exact file SHA-256")
    elif recorded_sha != actual_sha:
        add(errors, f"{location.replace('.', '_')}_hash_stale", f"{location}.sha256", "does not match the current file bytes")
    return path, actual_sha


def validate_timing_authority(
    project: Path,
    manifest: dict[str, Any],
    script_sha: str | None,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> str | None:
    if superseded_by_route(project, manifest, "timing_authority", errors, warnings):
        return None
    timing = manifest.get("timing_authority")
    if not isinstance(timing, dict):
        add(
            errors,
            "scratch_narration_missing",
            "timing_authority",
            "asset production requires a complete scratch narration, transcript, and word-level timing map",
        )
        return None
    if timing.get("schema_version") != 1:
        add(errors, "timing_authority_version", "timing_authority.schema_version", "must equal 1")
    if timing.get("status") != "verified":
        add(errors, "scratch_narration_unverified", "timing_authority.status", "must equal verified")
    if script_sha and timing.get("script_sha256") != script_sha:
        add(
            errors,
            "timing_script_hash_mismatch",
            "timing_authority.script_sha256",
            "must match the exact locked Script Version",
        )
    _, narration_sha = exact_file(project, timing.get("narration"), "timing_authority.narration", errors)
    transcript_path, _ = exact_file(project, timing.get("transcript"), "timing_authority.transcript", errors)
    transcript = timing.get("transcript")
    if not isinstance(transcript, dict) or transcript.get("word_timestamps") != "verified":
        add(
            errors,
            "word_timestamps_unverified",
            "timing_authority.transcript.word_timestamps",
            "must equal verified",
        )
    if transcript_path:
        try:
            payload = load_json(transcript_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            add(errors, "timing_transcript_invalid", "timing_authority.transcript.path", str(exc))
        else:
            timebase = payload.get("timebase")
            words = payload.get("words")
            if (
                not isinstance(timebase, dict)
                or not isinstance(timebase.get("numerator"), int)
                or not isinstance(timebase.get("denominator"), int)
                or timebase.get("numerator", 0) <= 0
                or timebase.get("denominator", 0) <= 0
            ):
                add(errors, "timing_timebase_invalid", "timing_authority.transcript", "requires a positive integer timebase")
            if not isinstance(words, list) or not words:
                add(errors, "word_timestamps_empty", "timing_authority.transcript", "must contain word-level timestamp records")
    return narration_sha


def validate_human_receipt(
    project: Path,
    state: object,
    expected_artifact_sha: str | None,
    expected_rubric: str,
    errors: list[dict[str, str]],
    location: str,
) -> None:
    receipt_path, receipt_sha = exact_file(project, state, location, errors)
    if not receipt_path or not receipt_sha:
        return
    try:
        receipt = load_json(receipt_path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        add(errors, "review_receipt_invalid", f"{location}.path", str(exc))
        return
    if receipt.get("rubric") != expected_rubric:
        add(errors, "review_receipt_rubric_mismatch", f"{location}.path", f"must use {expected_rubric!r}")
    if expected_artifact_sha and receipt.get("artifact_sha256") != expected_artifact_sha:
        add(errors, "review_receipt_artifact_mismatch", f"{location}.path", "does not approve the exact artifact bytes")
    validator = Path(__file__).resolve().parent / "validate_human_review.py"
    rubrics = PLUGIN / "evals/human-rubrics.json"
    completed = subprocess.run(
        [
            sys.executable,
            str(validator),
            "--rubrics",
            str(rubrics),
            "--review",
            str(receipt_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        message = completed.stdout.strip() or completed.stderr.strip() or f"validator exited {completed.returncode}"
        add(errors, "review_receipt_invalid", f"{location}.path", message[-1200:])


def duration_seconds(state: object) -> float | None:
    if not isinstance(state, dict):
        return None
    units = state.get("units")
    timebase = state.get("timebase")
    if (
        not isinstance(units, int)
        or units <= 0
        or not isinstance(timebase, dict)
        or not isinstance(timebase.get("numerator"), int)
        or not isinstance(timebase.get("denominator"), int)
        or timebase.get("numerator", 0) <= 0
        or timebase.get("denominator", 0) <= 0
    ):
        return None
    return units * timebase["numerator"] / timebase["denominator"]


def validate_dependencies(
    manifest: dict[str, Any],
    script_sha: str | None,
    integration_sha: str | None,
    errors: list[dict[str, str]],
) -> None:
    dependencies = manifest.get("dependencies")
    if not isinstance(dependencies, list) or not dependencies:
        add(errors, "dependency_graph_missing", "dependencies", "must contain resolved lineage for production outputs")
        return
    for index, edge in enumerate(dependencies):
        location = f"dependencies[{index}]"
        if not isinstance(edge, dict):
            add(errors, "dependency_invalid", location, "must be an object")
            continue
        if edge.get("status") != "resolved":
            add(errors, "dependency_unresolved", f"{location}.status", "must equal resolved")
        if (
            script_sha
            and str(edge.get("source_id", "")).startswith("script-version")
            and edge.get("source_sha256") != script_sha
        ):
            add(
                errors,
                "locked_script_dependency_mismatch",
                f"{location}.source_sha256",
                "does not match the locked Script Version",
            )
        if (
            integration_sha
            and edge.get("target_id") == (manifest.get("integration_pass") or {}).get("id")
            and edge.get("target_sha256") != integration_sha
        ):
            add(
                errors,
                "integration_dependency_mismatch",
                f"{location}.target_sha256",
                "does not match the Integration Pass render",
            )


def validate_integration_pass(
    project: Path,
    manifest: dict[str, Any],
    script_sha: str | None,
    narration_sha: str | None,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> str | None:
    profile = str(manifest.get("production_profile") or "standard").lower()
    if profile not in PRODUCTION_PROFILES:
        add(errors, "production_profile_invalid", "production_profile", f"must be one of {sorted(PRODUCTION_PROFILES)}")
        profile = "standard"
    elif "production_profile" not in manifest:
        add(warnings, "production_profile_defaulted", "production_profile", "legacy project defaults to standard; persist the selection")

    if superseded_by_route(project, manifest, "integration_pass", errors, warnings):
        if not superseded_by_route(project, manifest, "dependencies", errors, warnings):
            validate_dependencies(manifest, script_sha, None, errors)
        return None
    state = manifest.get("integration_pass")
    if not isinstance(state, dict):
        add(errors, "integration_pass_missing", "integration_pass", "must define the representative edit before scaling production")
        validate_dependencies(manifest, script_sha, None, errors)
        return None
    if state.get("schema_version") != 1:
        add(errors, "integration_pass_version", "integration_pass.schema_version", "must equal 1")
    if state.get("status") != "approved":
        add(errors, "integration_pass_blocked", "integration_pass.status", "must equal approved")
    render_state = state.get("render")
    render_path_value = render_state.get("path") if isinstance(render_state, dict) else None
    if isinstance(render_path_value, str) and (
        render_path_value == "_archive" or render_path_value.startswith("_archive/")
    ):
        add(errors, "integration_asset_archived", "integration_pass.render.path", "current Integration media cannot resolve from _archive/")
    _, integration_sha = exact_file(project, render_state, "integration_pass.render", errors)
    if script_sha and state.get("script_sha256") != script_sha:
        add(errors, "integration_script_hash_mismatch", "integration_pass.script_sha256", "must match the locked Script Version")
    if narration_sha and state.get("narration_sha256") != narration_sha:
        add(
            errors,
            "integration_narration_hash_mismatch",
            "integration_pass.narration_sha256",
            "must match the exact timing-authority narration",
        )
    seconds = duration_seconds(state.get("duration"))
    if seconds is None:
        add(errors, "integration_duration_invalid", "integration_pass.duration", "requires positive integer units and timebase")
    else:
        minimum, maximum = INTEGRATION_DURATION_SECONDS[profile]
        if not minimum <= seconds <= maximum:
            add(
                errors,
                "integration_duration_out_of_profile",
                "integration_pass.duration",
                f"{profile} requires {minimum}-{maximum} representative seconds; found {seconds:g}",
            )
    validate_human_receipt(
        project,
        state.get("review_receipt"),
        integration_sha,
        "integration-pass",
        errors,
        "integration_pass.review_receipt",
    )
    if not approved((manifest.get("approvals") or {}).get("integration_pass")):
        add(errors, "integration_pass_not_approved", "approvals.integration_pass", "must record explicit Sid approval")
    validate_dependencies(manifest, script_sha, integration_sha, errors)
    return integration_sha


def validate_edit(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
    *,
    deep: bool,
) -> None:
    editing = manifest.get("editing")
    if not isinstance(editing, dict):
        add(errors, "editing_contract_missing", "editing", "must be an object")
        return
    plan_value = (editing.get("edit_plan") or {}).get("path") if isinstance(editing.get("edit_plan"), dict) else None
    plan_path = resolve_path(project, plan_value) or (project / "edit/edit-plan.json")
    if not plan_path.is_file():
        add(errors, "edit_plan_missing", "editing.edit_plan.path", "must resolve to an existing edit plan")
        return
    validate_edit_gates(project, editing, errors, warnings)
    if not deep:
        add(warnings, "deep_edit_validation_not_run", str(plan_path.relative_to(project)), "rerun with --deep before rendering")
        return
    validator = PLUGIN / "skills/edit-youtube-video/scripts/validate_edit_plan.py"
    with tempfile.TemporaryDirectory(prefix="youtube-episode-validation-") as tmp:
        report = Path(tmp) / "edit-plan-validation.json"
        completed = subprocess.run(
            [sys.executable, str(validator), str(plan_path), "--report", str(report), "--read-only"],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode != 0:
            message = completed.stdout.strip() or completed.stderr.strip() or f"validator exited {completed.returncode}"
            add(errors, "edit_plan_invalid", str(plan_path.relative_to(project)), message[-1200:])



def validate_edit_gates(project: Path, editing: dict[str, Any], errors: list[dict[str, str]], warnings: list[dict[str, str]]) -> None:
    """The raw-to-final runbook gates (edit-youtube-video/references/raw-to-final-runbook.md), checked with qa_gate.py:
    recording check before editing, Sid's plain-cut watch before graphics, and a cleared review render."""
    scripts = PLUGIN / "skills/edit-youtube-video/scripts"
    sys.path.insert(0, str(scripts))
    try:
        from tools.editing.longform import qa_gate
    except Exception as exc:  # pragma: no cover - plugin layout problem
        add(warnings, "edit_gates_unavailable", str(scripts), str(exc)); return
    legacy = qa_gate.legacy(str(project))
    if not legacy and not (project / "a-roll/recording-check/report.md").is_file():
        add(errors, "recording_check_missing", "a-roll/recording-check/report.md", "run check_recording.py on the shoot before editing")
    if editing.get("graphics_plan") and not legacy:
        ok, msg = qa_gate.graphics_ok(str(project))
        if not ok: add(errors, "plain_watch_missing", "editing.graphics_plan", msg)
    review = editing.get("review_render")
    path = review.get("path") if isinstance(review, dict) else review
    match = re.search(r"(?:^|[-_/])(v\d+[a-z0-9]*)(?=[-_.])", str(path or ""), re.I)
    if match:
        ok, msg = qa_gate.check(str(project), match.group(1).lower())
        if not ok: add(errors, "review_render_not_cleared", "editing.review_render", msg)

def table_rows(markdown: str) -> int:
    rows = 0
    for line in markdown.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|") or stripped.count("|") < 4:
            continue
        if "---" in stripped or "Variant" in stripped:
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) >= 3 and cells[0] and cells[1] and cells[2]:
            rows += 1
    return rows


def validate_packaging(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
    *,
    require_approval: bool,
) -> None:
    packaging = manifest.get("packaging")
    if not isinstance(packaging, dict):
        add(errors, "packaging_contract_missing", "packaging", "must be an object")
        return
    for field in ("title", "thumbnail", "description"):
        value = packaging.get(field)
        if value in {None, "pending", "not_started", "references_required"}:
            add(errors, "packaging_field_incomplete", f"packaging.{field}", "must be completed before packaging passes")
    candidates = [project / "publish/publish-package.md", project / "publish/package.md"]
    package_path = next((path for path in candidates if path.is_file()), None)
    if not package_path:
        add(errors, "publish_package_missing", "publish/", "requires publish-package.md or package.md")
    else:
        text = package_path.read_text(encoding="utf-8")
        for heading in ("Selected promise", "Title-thumbnail pairs", "Description", "Chapters", "Approval"):
            if not re.search(rf"^##+\s+{re.escape(heading)}\s*$", text, re.MULTILINE | re.IGNORECASE):
                add(errors, "package_section_missing", str(package_path.relative_to(project)), f"missing {heading!r} section")
        if table_rows(text) < 3:
            add(errors, "title_thumbnail_variants_missing", str(package_path.relative_to(project)), "requires at least three completed title-thumbnail pairs")
        for label in ("Viewer", "Delivered result"):
            match = re.search(rf"^-\s+{re.escape(label)}:[ \t]*(.*?)[ \t]*$", text, re.MULTILINE | re.IGNORECASE)
            if not match or not match.group(1).strip():
                add(errors, "package_promise_incomplete", str(package_path.relative_to(project)), f"{label} must be completed")
    if require_approval and not approved((manifest.get("approvals") or {}).get("packaging")):
        add(errors, "packaging_not_approved", "approvals.packaging", "must have explicit human approval before publish")


CHANNEL_CHECKLIST_REL = Path("2-Areas/content-creation/channel-prepublish.yaml")


def find_channel_checklist(project: Path) -> Path | None:
    """The channel checklist lives in the active workspace layout (split root or embedded Area)."""
    for parent in project.parents:
        if (parent / "creator.json").is_file():
            for rel in ("channel-prepublish.yaml", "brand/channel-prepublish.yaml"):
                cand = parent / rel
                if cand.is_file():
                    return cand
            return None
        candidate = parent / CHANNEL_CHECKLIST_REL
        if candidate.is_file():
            return candidate
    return None


def validate_channel_checklist(project: Path, manifest: dict[str, Any], errors: list[dict[str, str]], problems) -> None:
    """channel.* items are channel settings, tracked once per channel, not per video."""
    path = find_channel_checklist(project)
    if path is None:
        add(errors, "channel_prepublish_missing", str(CHANNEL_CHECKLIST_REL), "channel-level checklist not found above the project")
        return
    data = load_yaml(path)
    channels = data.get("channels") or {}
    channel = (manifest.get("publish") or {}).get("channel") or data.get("default_channel")
    entry = channels.get(channel)
    location = f"{CHANNEL_CHECKLIST_REL}#{channel}"
    if not isinstance(entry, dict):
        add(errors, "channel_prepublish_unknown_channel", "publish.channel", f"{channel!r} is not listed in {CHANNEL_CHECKLIST_REL}")
        return
    open_items = problems({"sections": entry.get("sections") or {}})
    if open_items:
        add(errors, "channel_prepublish_item_open", location, f"channel-level, fix once for {channel}: " + "; ".join(open_items))


def validate_prepublish_checklist(
    project: Path,
    manifest: dict[str, Any],
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    from tools.posting.prepublish_check import problems  # noqa: E402

    path = project / "publish/prepublish-checklist.yaml"
    if not path.is_file():
        add(errors, "prepublish_checklist_missing", "publish/prepublish-checklist.yaml", "run publish-video/scripts/prepublish_check.py init")
    else:
        data = load_yaml(path)
        sections = dict(data.get("sections") or {})
        if sections.pop("channel", None):
            add(warnings, "per_video_channel_items_ignored", "publish/prepublish-checklist.yaml",
                f"channel.* items are read from {CHANNEL_CHECKLIST_REL}; the per-video copies are ignored")
        for problem in problems({**data, "sections": sections}, project):
            add(errors, "prepublish_item_open", "publish/prepublish-checklist.yaml", problem)
    validate_channel_checklist(project, manifest, errors, problems)


def validate_publish(project: Path, manifest: dict[str, Any], errors: list[dict[str, str]], warnings: list[dict[str, str]]) -> None:
    validate_prepublish_checklist(project, manifest, errors, warnings)
    if not approved((manifest.get("approvals") or {}).get("rough_cut")):
        add(errors, "rough_cut_not_approved", "approvals.rough_cut", "must have explicit human approval")
    publish = manifest.get("publish")
    if not isinstance(publish, dict) or publish.get("requires_explicit_send_it") is not True:
        add(errors, "publish_guard_missing", "publish.requires_explicit_send_it", "must remain true")
    else:
        add(warnings, "explicit_publish_approval_required", "approvals.publish", "validation never grants permission to upload or publish")


# Canonical manifest publish keys (WC-18, 2026-10-15). Legacy spellings are still read, with a warning, never an error.
PUBLISH_KEYS = ("url", "published_at", "video_id")
LEGACY_PUBLISH_KEYS = {"published_url": "url", "youtube_url": "url", "youtube_video_id": "video_id"}


def publish_fields(manifest: dict[str, Any], warnings: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Read publish.url / published_at / video_id, falling back to legacy keys (each reported as a warning)."""
    publish = manifest.get("publish")
    if not isinstance(publish, dict):
        return {key: None for key in PUBLISH_KEYS}
    fields = {key: publish.get(key) for key in PUBLISH_KEYS}
    for legacy, canonical in LEGACY_PUBLISH_KEYS.items():
        value = publish.get(legacy)
        if value in (None, ""):
            continue
        if fields.get(canonical) in (None, ""):
            fields[canonical] = value
        if warnings is not None:
            same = publish.get(canonical) in (None, "", value)
            add(warnings, "legacy_publish_key", f"publish.{legacy}",
                f"read as publish.{canonical}; rename it to {canonical}" + ("" if same else f" (differs from publish.{canonical})"))
    if warnings is not None and fields.get("url") not in (None, "") and not isinstance(fields["url"], str):
        add(warnings, "publish_key_type", "publish.url", "should be a string")
    return fields


SHORT_FORMAT = "youtube-short"


def _run_json(cmd: list[str]) -> tuple[int, dict[str, Any]]:
    done = subprocess.run(cmd, check=False, capture_output=True, text=True)
    text = done.stdout.strip()
    start = text.find("{")
    try:
        return done.returncode, json.loads(text[start:]) if start >= 0 else {}
    except json.JSONDecodeError:
        return done.returncode, {"raw": text[-800:] or done.stderr[-800:]}


def validate_short(
    project: Path,
    manifest: dict[str, Any],
    stage: str,
    errors: list[dict[str, str]],
    warnings: list[dict[str, str]],
) -> None:
    """The Short route (format youtube-short). A Short is governed by its own artifacts instead of the long-form
    gates (Remotion brand receipt, scratch narration, integration pass, edit plan, visual production sheet):
    a locked short-script.json with Sid's lock, an approved short-visual-plan.json that passes its checker, a
    verified review render that Sid approved, Short packaging and the pre-publish checklist."""
    skills = PLUGIN / "skills"
    approvals = manifest.get("approvals") or {}
    add(warnings, "short_route", "format", "youtube-short: long-form gates (brand runtime, timing authority, integration pass, edit plan) do not apply")
    # A Short routed through the long-form skills leaves their files behind (2026-10-17 audit: the router sent Shorts to
    # write-video-script at the script stage). Shorts are written by write-short-script into short-script.json.
    for name, owner in (("script-packet.json", "write-video-script"), ("script-preview.md", "write-video-script")):
        if (project / name).is_file():
            add(errors, "short_has_longform_file", name,
                f"{name} is a long-form {owner} output; a Short's script lives in short-script.json (write-short-script). "
                "Move the long-form file to _archive/ once its content is carried over.")
    if stage_at_least(stage, "script"):
        script_path, script_sha, _ = validate_script(project, manifest, errors, [])
        packet = resolve_path(project, (manifest.get("script") or {}).get("packet_path"))
        if not packet or not packet.is_file():
            add(errors, "short_packet_missing", "script.packet_path", "must resolve to short-script.json")
        elif script_path:
            code, report = _run_json([sys.executable, str(skills / "write-short-script/scripts/validate_short_script.py"),
                                      "--packet", str(packet), "--script", str(script_path)])
            if code != 0 or report.get("passed") is False:
                codes = [f.get("code") for f in report.get("failures", [])] or [report.get("raw", "validator failed")]
                add(errors, "short_script_invalid", str(packet.relative_to(project)), f"validate_short_script.py failed: {codes}")
            lock = (load_json(packet).get("approvals") or {}).get("script_lock") or {}
            if lock.get("status") != "approved" or lock.get("approved_by") != "Sid":
                add(errors, "short_script_not_locked_by_sid", "short-script.json approvals.script_lock", "Sid must approve the lock")
            elif lock.get("script_sha256") != script_sha:
                add(errors, "short_lock_hash_stale", "short-script.json approvals.script_lock", "lock hash does not match script.md")
        if not approved(approvals.get("script")):
            add(errors, "script_not_approved", "approvals.script", "must record explicit approval")
    if stage_at_least(stage, "visuals"):
        plan_state = manifest.get("visual_plan") or {}
        plan = resolve_path(project, plan_state.get("path") or "short-visual-plan.json")
        if not plan or not plan.is_file():
            add(errors, "short_visual_plan_missing", "visual_plan.path", "must resolve to short-visual-plan.json")
        else:
            data = load_json(plan)
            if (data.get("approval") or {}).get("status") != "approved":
                add(errors, "short_visual_plan_not_approved", "short-visual-plan.json approval", "Sid must approve the plan")
            if manifest.get("visual_style") != data.get("visual_style"):
                add(errors, "visual_style_mismatch", "visual_style", "manifest and short-visual-plan.json must name the same style")
            cmd = [sys.executable, str(skills / "plan-short-visuals/scripts/check_visual_plan.py"), str(plan)]
            packet = resolve_path(project, (manifest.get("script") or {}).get("packet_path"))
            if packet and packet.is_file():
                cmd += ["--script", str(packet)]
            code, report = _run_json(cmd)
            if code != 0 or report.get("ok") is False:
                add(errors, "short_visual_plan_invalid", str(plan.relative_to(project)), f"check_visual_plan.py failed: {[e.get('code') for e in report.get('errors', [])]}")
        if not approved(approvals.get("visual_direction")):
            add(errors, "visual_direction_not_approved", "approvals.visual_direction", "must record explicit approval")
        validate_asset_ontology(project, manifest, errors, warnings, production=stage_at_least(stage, "production"))
    if stage_at_least(stage, "edit"):
        review = (manifest.get("editing") or {}).get("review_render") or {}
        path = resolve_path(project, review.get("path") if isinstance(review, dict) else review)
        if not path or not path.is_file():
            add(errors, "short_review_render_missing", "editing.review_render.path", "must resolve to the reviewed cut")
        else:
            if isinstance(review, dict) and review.get("sha256") and review["sha256"] != digest(path):
                add(errors, "short_review_render_hash_stale", "editing.review_render.sha256", "does not match the file")
            # The sidecar sits beside the manifest's path; the render itself may be on the SSD (offload.json).
            rel_verify = Path(review.get("path") if isinstance(review, dict) else review).with_suffix(".verify.json").as_posix()
            verify = locate_offloaded(project, (project / rel_verify).resolve())
            if not verify.is_file():  # sketchnote and collage Shorts are checked by qa_short_cut.py (<cut>.qa.json), as qa_gate accepts
                qa = locate_offloaded(project, (project / rel_verify[: -len(".verify.json")]).resolve().with_suffix(".qa.json"))
                if qa.is_file():
                    verify, rel_verify = qa, rel_verify[: -len(".verify.json")] + ".qa.json"
            if not verify.is_file():
                add(errors, "short_verify_missing", rel_verify, "run tools/editing/editorial/verify_short_render.py (or the sketchnote cut QA)")
            elif load_json(verify).get("failures"):
                add(errors, "short_verify_failed", rel_verify, f"verify failures: {load_json(verify)['failures']}")
        if not approved(approvals.get("rough_cut")):
            add(errors, "rough_cut_not_approved", "approvals.rough_cut", "must have explicit human approval")
    validate_social(project, manifest, errors)
    if stage_at_least(stage, "packaging"):
        packaging = manifest.get("packaging") or {}
        for field in ("title", "thumbnail", "description"):
            if packaging.get(field) in {None, "pending", "not_started", "references_required"}:
                add(errors, "packaging_field_incomplete", f"packaging.{field}", "must be completed (thumbnail = the Short's cover)")
        story = manifest.get("story") or {}
        if isinstance(packaging.get("title"), str) and story.get("side"):   # Sid's repeated correction (ticket #47)
            from tools.review.corrections import title_subject
            for f in title_subject(packaging["title"], story.get("subject") or [], story.get("side") or []):
                add(errors, "title_names_side_character", "packaging.title", f"{f['message']} (Sid: {f['sid_said']})")
        package = project / "publish/publish-package.md"
        if not package.is_file():
            add(errors, "publish_package_missing", "publish/publish-package.md", "a Short's package needs Title, Cover, Captions and Approval sections")
        else:
            text = package.read_text(encoding="utf-8")
            for heading in ("Title", "Cover", "Captions", "Approval"):
                if not re.search(rf"^##+\s+{heading}\b", text, re.MULTILINE | re.IGNORECASE):
                    add(errors, "package_section_missing", "publish/publish-package.md", f"missing {heading!r} section")
        if stage_at_least(stage, "publish") and not approved(approvals.get("packaging")):
            add(errors, "packaging_not_approved", "approvals.packaging", "must have explicit human approval before publish")
    if stage_at_least(stage, "publish"):
        validate_publish(project, manifest, errors, warnings)


def reconcile_gates_not_recorded(manifest: dict[str, Any], errors: list[dict[str, str]], warnings: list[dict[str, str]]) -> None:
    """A video that went live before its manifest caught up is moved to `published` by `phase.py reconcile`, which keeps
    a snapshot of the gate errors open at that moment (`phase_history[-1].gates_not_recorded`, code -> count). Those
    exact errors are history: they become `gate_not_recorded_before_publish` warnings, and nothing is marked approved.
    Any error beyond the snapshot (a new code, or more of the same) still fails."""
    if not isinstance(manifest, dict) or manifest.get("phase") not in ("published", "measurement", "archived"):
        return
    history = manifest.get("phase_history") or []
    entry = next((h for h in reversed(history) if isinstance(h, dict) and h.get("reconciled_from")), None)
    if not entry or not isinstance(entry.get("gates_not_recorded"), dict):
        return
    budget = {str(k): int(v) for k, v in entry["gates_not_recorded"].items()}
    kept = []
    for e in errors:
        if budget.get(e["code"], 0) > 0:
            budget[e["code"]] -= 1
            add(warnings, "gate_not_recorded_before_publish", e["location"],
                f"{e['code']}: {e['message']} (open when the video went live; reconciled {entry.get('at')} from {entry['reconciled_from']})")
        else:
            kept.append(e)
    errors[:] = kept


LANGUAGE_STATUSES = ("planned", "script_draft", "script_approved", "narrated", "cut_review", "cut_approved", "mastered",
                     "published")
LANGUAGE_PATH_KEYS = (("script", "path"), ("script", "captions_roman"), ("script", "lines_tts"), ("narration", "path"),
                      ("twin", "path"), ("review_render", "path"), ("publish", "instagram_caption"))


def validate_languages(project: Path, manifest: dict[str, Any], errors: list[dict[str, str]],
                       warnings: list[dict[str, str]]) -> None:
    """The optional `languages:` block (tools/pipeline/language_version.py): known statuses, referenced paths exist,
    a master's sha256 matches its verify.json. Projects without the block are unaffected."""
    langs = manifest.get("languages")
    if langs is None:
        return
    if not isinstance(langs, dict):
        add(errors, "languages_invalid", "languages", "must be a mapping of language -> version")
        return
    for lang, entry in langs.items():
        loc = f"languages.{lang}"
        if lang != "hinglish":
            add(warnings, "language_unknown", loc, "only hinglish is a known language version")
        if not isinstance(entry, dict):
            add(errors, "language_entry_invalid", loc, "must be a mapping")
            continue
        units = [(loc, entry)]
        parts = entry.get("parts")
        if isinstance(parts, dict):
            units += [(f"{loc}.parts.{k}", v) for k, v in parts.items()]
        elif parts is not None:
            add(errors, "language_parts_invalid", f"{loc}.parts", "must be a mapping of part -> version")
        for uloc, unit in units:
            if not isinstance(unit, dict):
                add(errors, "language_entry_invalid", uloc, "must be a mapping")
                continue
            status = unit.get("status")
            if status is not None and status not in LANGUAGE_STATUSES:
                add(errors, "language_status_unknown", f"{uloc}.status", f"must be one of {list(LANGUAGE_STATUSES)}")
            if uloc == loc and status is None and not isinstance(parts, dict):
                add(errors, "language_status_missing", f"{uloc}.status", "a language version needs a status")
            base = unit.get("path")
            # a planned version (seeded on every new voice-clone explainer) has no folder until localize-hinglish starts
            if base and status != "planned" and not (project / base).is_dir():
                add(errors, "language_path_missing", f"{uloc}.path", f"{base} is not a folder in the project")
            for section, key in LANGUAGE_PATH_KEYS:
                value = (unit.get(section) or {}).get(key) if isinstance(unit.get(section), dict) else None
                if value and not (project / value).exists():
                    add(errors, "language_file_missing", f"{uloc}.{section}.{key}", f"{value} does not exist")
            master = unit.get("master")
            if isinstance(master, dict) and master.get("path"):
                mpath = project / master["path"]
                if not mpath.exists():
                    add(errors, "language_master_missing", f"{uloc}.master.path", f"{master['path']} does not exist")
                else:
                    verify = mpath.with_suffix(".verify.json")
                    if verify.is_file() and master.get("sha256"):
                        try:
                            vsha = load_json(verify).get("sha256")
                        except (OSError, ValueError, json.JSONDecodeError):
                            vsha = None
                        if vsha and vsha != master["sha256"]:
                            add(errors, "language_master_sha_mismatch", f"{uloc}.master.sha256",
                                "does not match the master's verify.json")
            if status in ("mastered", "published") and not (isinstance(master, dict) and master.get("path")):
                add(errors, "language_master_unrecorded", f"{uloc}.master", f"status {status} needs a recorded master")


def main() -> int:
    args = parse_args()
    project = args.project.expanduser().resolve()
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    transition: dict[str, Any] | None = None
    manifest_path = project / "content-manifest.yaml"

    if not project.is_dir() or not PROJECT_RE.fullmatch(project.name):
        add(errors, "project_name_invalid", "project", "must be an existing VID-YYYY-MM-lowercase-kebab directory")
        manifest: dict[str, Any] = {}
        stage = args.stage if args.stage != "auto" else "research"
    else:
        try:
            manifest = load_yaml(manifest_path)
        except (OSError, ValueError, yaml.YAMLError) as exc:
            add(errors, "manifest_invalid", "content-manifest.yaml", str(exc))
            manifest = {}
        stage = derive_stage(manifest, args.stage, warnings)

    if manifest:
        if args.transition_request:
            transition = validate_transition_request(project, manifest_path, manifest, args.transition_request, errors)
        manifest_schema = manifest.get("schema_version")
        if manifest_schema not in {5, 6}:
            add(errors, "manifest_schema_version", "schema_version", "must equal 5 or 6")
        if manifest.get("project") != project.name:
            add(errors, "manifest_project_mismatch", "project", "must match the project directory name")
        publish = manifest.get("publish")
        if not isinstance(publish, dict) or publish.get("requires_explicit_send_it") is not True:
            add(errors, "publish_guard_missing", "publish.requires_explicit_send_it", "must remain true")
        publish_fields(manifest, warnings)

        if manifest_schema == 6:
            is_channel_project = validate_design_system(project, manifest, errors)
        else:
            is_channel_project = manifest.get("brand_profile") == LEGACY_CHANNEL_PROFILE
            if is_channel_project:
                add(warnings, "legacy_design_system_pointer", "schema_version", "schema 5 uses the old implicit brand pointer; migrate to schema 6 before changing the design profile")
        evidence_stage = validate_phase_evidence(project, manifest, stage, warnings)
        if is_channel_project:
            validate_angle(manifest, evidence_stage, errors)
            strategy_fields(manifest, warnings)   # pillar and stage are a channel matter
        if not is_channel_project:
            add(warnings, "non_channel_profile", "brand_profile", "personal-channel stage gates skipped for this project profile")
        elif manifest.get("format") == SHORT_FORMAT:
            validate_short(project, manifest, stage, errors, warnings)
        else:
            script_path: Path | None = None
            script_sha: str | None = None
            if stage_at_least(stage, "script"):
                script_path, script_sha, _ = validate_script(project, manifest, errors, warnings)
                if not approved((manifest.get("approvals") or {}).get("script")):
                    add(errors, "script_not_approved", "approvals.script", "must record explicit approval")
            if stage_at_least(stage, "visuals"):
                validate_visuals(project, manifest, errors, warnings, production=stage_at_least(stage, "production"))
                validate_asset_ontology(
                    project,
                    manifest,
                    errors,
                    warnings,
                    production=stage_at_least(stage, "production"),
                )
            if stage_at_least(stage, "production"):
                search_status = ((manifest.get("media_library") or {}).get("search") or {}).get("status")
                if search_status not in {"completed", "approved"}:
                    add(errors, "media_library_search_incomplete", "media_library.search.status", "must be completed before production")
                validate_brand_runtime(project, manifest, script_sha, errors, warnings)
                narration_sha = validate_timing_authority(project, manifest, script_sha, errors, warnings)
                validate_integration_pass(project, manifest, script_sha, narration_sha, errors, warnings)
            if stage_at_least(stage, "edit"):
                validate_edit(project, manifest, errors, warnings, deep=args.deep)
            validate_social(project, manifest, errors)
            if stage_at_least(stage, "packaging"):
                validate_packaging(project, manifest, errors, require_approval=stage_at_least(stage, "publish"))
            if stage_at_least(stage, "publish"):
                validate_publish(project, manifest, errors, warnings)

    if manifest:
        validate_languages(project, manifest, errors, warnings)
    reconcile_gates_not_recorded(manifest, errors, warnings)

    report = {
        "schema_version": 1,
        "project": project.name,
        "stage": stage,
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "transition": transition,
    }
    if args.report:
        report_path = args.report.expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(json.dumps({"valid": False, "fatal": str(exc)}))
        raise SystemExit(2)
