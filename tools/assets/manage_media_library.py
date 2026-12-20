#!/usr/bin/env python3
"""Search, register, audit, and rebuild the governed shared media library."""

from __future__ import annotations

if not __package__:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))


import argparse
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


from tools.shared.venv import reexec_in_workspace_venv as _reexec_in_workspace_venv  # noqa: E402
from tools.shared.io import now_utc_z as now  # noqa: E402
try:
    from tools.shared import semantic  # noqa: E402
except (ImportError, ModuleNotFoundError):
    semantic = None
_SEMANTIC_UNAVAILABLE = "semantic search unavailable (optional local embedding module not installed); using keyword search"


_reexec_in_workspace_venv("yaml")

try:
    import yaml
except ImportError as exc:  # pragma: no cover - explicit environment failure
    raise SystemExit("error: PyYAML is required for media-library manifest validation") from exc


ASSET_ID = re.compile(r"^ytlib-[a-z0-9]+(?:-[a-z0-9]+)+$")
SHA256 = re.compile(r"^[a-f0-9]{64}$")
ORIGIN_PROJECT = re.compile(r"^(?:VID|PROJ)-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
VIDEO_PROJECT = re.compile(r"^VID-\d{4}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
ALLOWED_STATUS = {"candidate", "approved", "deprecated"}
ALLOWED_CLASSIFICATIONS = {"episode-only", "library-candidate", "shared-library"}
ALLOWED_RIGHTS = {"owned", "licensed", "permission", "fair-use-review", "generated"}
ALLOWED_LOOPS = {"forbid", "allow"}
AUDIO_ASSET_TYPES = {"sound-effect", "sonic-identity", "music", "ambience", "room-tone", "voice"}
AUDIO_TIMING_ANCHORS = {"onset", "peak", "tail", "loop"}
AUDIO_TAIL_BEHAVIORS = {"quiet", "decay", "hard-cut", "loop"}
SENSITIVE_PATTERNS = (
    re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|client[_-]?secret|password)\b\s*[:=]\s*[^\s,]{8,}"),
    re.compile(r"(?i)\bbearer\s+[a-z0-9._~+/=-]{12,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    for command in ("search", "register", "audit", "rebuild"):
        sub = subparsers.add_parser(command)
        sub.add_argument("--workspace-root", required=True, type=Path)
        sub.add_argument("--library-root", type=Path)

    search = subparsers.choices["search"]
    search.add_argument("--query", required=True)
    search.add_argument("--asset-type")
    search.add_argument("--narrative-role")
    search.add_argument("--aspect-ratio")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--semantic", action="store_true", help="rank by meaning (EmbeddingGemma 2, tools.shared.semantic); "
                        "falls back to keywords when the analysis venv is missing")

    register = subparsers.choices["register"]
    register.add_argument("--record", required=True, type=Path)
    register.add_argument("--master", required=True, type=Path)
    register.add_argument("--preview", type=Path)

    audit = subparsers.choices["audit"]
    audit.add_argument("--manifest", required=True, type=Path)
    audit.add_argument("--gate", choices=("planning", "production", "editing", "packaging"), default="planning")
    audit.add_argument("--report", type=Path)

    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected object: {path}")
    return value


def load_yaml(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected YAML mapping: {path}")
    return value


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolved_roots(args: argparse.Namespace) -> tuple[Path, Path]:
    workspace = args.workspace_root.expanduser().resolve()
    if not workspace.is_dir():
        raise ValueError(f"workspace root does not exist: {workspace}")
    banks = workspace / "banks" if (workspace / "banks").is_dir() else workspace / "4-Resources"
    library = (args.library_root.expanduser().resolve() if args.library_root else banks / "media-library")
    try:
        library.relative_to(workspace)
    except ValueError as exc:
        raise ValueError("library root must resolve inside the workspace") from exc
    return workspace, library


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_string(value: Any, location: str, errors: list[dict[str, str]]) -> None:
    if not isinstance(value, str) or not value.strip():
        errors.append({"code": "missing_string", "location": location})


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def sensitive_text(value: Any) -> bool:
    if isinstance(value, str):
        return any(pattern.search(value) for pattern in SENSITIVE_PATTERNS)
    if isinstance(value, list):
        return any(sensitive_text(item) for item in value)
    if isinstance(value, dict):
        return any(sensitive_text(item) for item in value.values())
    return False


def validate_record(record: dict[str, Any], library: Path, require_files: bool = True) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    if record.get("schema_version") != 1:
        errors.append({"code": "record_schema_version", "location": "schema_version"})
    asset_id = record.get("asset_id")
    if not isinstance(asset_id, str) or not ASSET_ID.fullmatch(asset_id):
        errors.append({"code": "invalid_library_asset_id", "location": "asset_id"})
    version = record.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        errors.append({"code": "invalid_library_version", "location": "version"})
    if record.get("status") not in ALLOWED_STATUS:
        errors.append({"code": "invalid_record_status", "location": "status"})
    for field in ("title", "description", "asset_type"):
        require_string(record.get(field), field, errors)

    asset_type = record.get("asset_type")
    is_audio = asset_type in AUDIO_ASSET_TYPES
    discovery = record.get("discovery")
    if not isinstance(discovery, dict):
        errors.append({"code": "missing_discovery", "location": "discovery"})
    else:
        required_discovery = ["concepts", "narrative_roles", "style", "formats"]
        if not is_audio:
            required_discovery.append("aspect_ratios")
        for field in required_discovery:
            if not isinstance(discovery.get(field), list) or not discovery[field]:
                errors.append({"code": "missing_discovery_tags", "location": f"discovery.{field}"})
        require_string(discovery.get("renderer"), "discovery.renderer", errors)

    if is_audio:
        profile = record.get("audio_profile")
        if not isinstance(profile, dict):
            errors.append({"code": "missing_audio_profile", "location": "audio_profile"})
        else:
            for field in ("family", "category"):
                require_string(profile.get(field), f"audio_profile.{field}", errors)
            for field in ("roles", "character"):
                if not isinstance(profile.get(field), list) or not profile[field]:
                    errors.append({"code": "missing_audio_profile_tags", "location": f"audio_profile.{field}"})
            if profile.get("timing_anchor") not in AUDIO_TIMING_ANCHORS:
                errors.append({"code": "invalid_audio_timing_anchor", "location": "audio_profile.timing_anchor"})
            if profile.get("tail_behavior") not in AUDIO_TAIL_BEHAVIORS:
                errors.append({"code": "invalid_audio_tail_behavior", "location": "audio_profile.tail_behavior"})
            if not isinstance(profile.get("dialogue_safe"), bool):
                errors.append({"code": "invalid_audio_dialogue_safe", "location": "audio_profile.dialogue_safe"})
            if not is_number(profile.get("recommended_gain_db")):
                errors.append({"code": "invalid_audio_gain", "location": "audio_profile.recommended_gain_db"})
            repeats = profile.get("max_repeats_per_minute")
            if not isinstance(repeats, int) or isinstance(repeats, bool) or repeats < 0:
                errors.append({"code": "invalid_audio_repeat_limit", "location": "audio_profile.max_repeats_per_minute"})

    origin = record.get("origin")
    if not isinstance(origin, dict):
        errors.append({"code": "missing_origin", "location": "origin"})
    else:
        project = origin.get("project")
        if not isinstance(project, str) or not ORIGIN_PROJECT.fullmatch(project):
            errors.append({"code": "invalid_origin_project", "location": "origin.project"})
        require_string(origin.get("episode_asset_id"), "origin.episode_asset_id", errors)

    production = record.get("production")
    if not isinstance(production, dict):
        errors.append({"code": "missing_production", "location": "production"})
    else:
        require_string(production.get("renderer"), "production.renderer", errors)
        if not production.get("prompt") and not production.get("prompt_ref") and production.get("renderer") not in {"camera", "screen-recording", "practical"}:
            errors.append({"code": "missing_prompt_or_recipe", "location": "production"})

    files = record.get("files")
    master = files.get("master") if isinstance(files, dict) else None
    if not isinstance(master, dict):
        errors.append({"code": "missing_master", "location": "files.master"})
    else:
        if is_audio:
            audio_specs = {
                "duration_s": lambda value: is_number(value) and value > 0,
                "sample_rate_hz": lambda value: isinstance(value, int) and not isinstance(value, bool) and value >= 8000,
                "bit_depth": lambda value: isinstance(value, int) and not isinstance(value, bool) and value >= 16,
                "channels": lambda value: isinstance(value, int) and not isinstance(value, bool) and value >= 1,
                "integrated_lufs": lambda value: is_number(value) and value <= 0,
                "true_peak_dbtp": lambda value: is_number(value) and value <= 0,
            }
            require_string(master.get("codec"), "files.master.codec", errors)
            for field, valid in audio_specs.items():
                if not valid(master.get(field)):
                    errors.append({"code": "invalid_audio_master_metadata", "location": f"files.master.{field}"})
        if require_files:
            master_path = master.get("path")
            master_hash = master.get("sha256")
            if not isinstance(master_path, str) or not master_path:
                errors.append({"code": "missing_master_path", "location": "files.master.path"})
            else:
                resolved = (library / master_path).resolve()
                try:
                    resolved.relative_to(library.resolve())
                except ValueError:
                    errors.append({"code": "master_outside_library", "location": "files.master.path"})
                else:
                    if not resolved.is_file():
                        errors.append({"code": "missing_master_file", "location": "files.master.path"})
                    elif isinstance(master_hash, str) and SHA256.fullmatch(master_hash) and checksum(resolved) != master_hash:
                        errors.append({"code": "master_checksum_mismatch", "location": "files.master.sha256"})
            if not isinstance(master_hash, str) or not SHA256.fullmatch(master_hash):
                errors.append({"code": "invalid_master_checksum", "location": "files.master.sha256"})

    provenance = record.get("provenance")
    if not isinstance(provenance, dict):
        errors.append({"code": "missing_provenance", "location": "provenance"})
    else:
        require_string(provenance.get("owner"), "provenance.owner", errors)
        require_string(provenance.get("source"), "provenance.source", errors)

    rights = record.get("rights")
    if not isinstance(rights, dict) or rights.get("status") not in ALLOWED_RIGHTS or not rights.get("note"):
        errors.append({"code": "invalid_rights", "location": "rights"})

    policy = record.get("reuse_policy")
    if not isinstance(policy, dict):
        errors.append({"code": "missing_reuse_policy", "location": "reuse_policy"})
    else:
        if policy.get("scope") not in {"channel", "limited"}:
            errors.append({"code": "invalid_reuse_scope", "location": "reuse_policy.scope"})
        if policy.get("loop_policy") not in ALLOWED_LOOPS:
            errors.append({"code": "invalid_reuse_loop", "location": "reuse_policy.loop_policy"})
        for field in ("derivatives_allowed", "exact_reuse_allowed"):
            if not isinstance(policy.get(field), bool):
                errors.append({"code": "invalid_reuse_boolean", "location": f"reuse_policy.{field}"})

    freshness = record.get("freshness")
    if not isinstance(freshness, dict) or freshness.get("class") not in {"evergreen", "time-sensitive"}:
        errors.append({"code": "invalid_freshness", "location": "freshness"})

    review = record.get("review")
    if not isinstance(review, dict):
        errors.append({"code": "missing_review", "location": "review"})
    elif record.get("status") == "approved":
        if review.get("status") != "approved" or review.get("approved_by") != "Sid" or not review.get("approved_at"):
            errors.append({"code": "missing_sid_approval", "location": "review"})

    if sensitive_text(record):
        errors.append({"code": "sensitive_prompt_or_metadata", "location": "record"})
    return errors


def record_paths(library: Path) -> list[Path]:
    return sorted((library / "records").glob("*.json")) if (library / "records").is_dir() else []


def load_records(library: Path, require_files: bool = True) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    records: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    identities: set[tuple[str, int]] = set()
    for path in record_paths(library):
        try:
            record = load_json(path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append({"code": "invalid_record_json", "location": str(path), "message": str(exc)})
            continue
        local_errors = validate_record(record, library, require_files=require_files)
        for error in local_errors:
            error["record"] = path.name
        errors.extend(local_errors)
        identity = (str(record.get("asset_id")), int(record.get("version", 0) or 0))
        if identity in identities:
            errors.append({"code": "duplicate_library_version", "location": path.name})
        identities.add(identity)
        records.append(record)
    return records, errors


def manifest_paths(workspace: Path) -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    buckets = (("projects", "active"), ("archive", "archived")) if (workspace / "projects").is_dir() else (("1-Projects", "active"), ("5-Archive", "archived"))
    for bucket, lifecycle in buckets:
        parent = workspace / bucket
        if not parent.is_dir():
            continue
        for project in sorted(parent.glob("VID-*")):
            manifest = project / "content-manifest.yaml"
            if manifest.is_file():
                found.append((manifest, lifecycle))
    return found


def validate_manifest(
    manifest: dict[str, Any],
    records: dict[tuple[str, int], dict[str, Any]],
    gate: str,
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    errors: list[dict[str, str]] = []
    usage: list[dict[str, Any]] = []
    project = manifest.get("project")
    if not isinstance(project, str) or not VIDEO_PROJECT.fullmatch(project):
        errors.append({"code": "invalid_manifest_project", "location": "project"})

    library = manifest.get("media_library")
    if not isinstance(library, dict) or library.get("schema_version") != 1:
        errors.append({"code": "missing_media_library_block", "location": "media_library"})
        return errors, usage

    search = library.get("search")
    if gate in {"production", "editing", "packaging"}:
        if not isinstance(search, dict) or search.get("status") != "completed":
            errors.append({"code": "library_search_not_completed", "location": "media_library.search.status"})
        else:
            queries = search.get("queries")
            if not isinstance(queries, list) or not any(isinstance(item, str) and item.strip() for item in queries):
                errors.append({"code": "missing_library_search_query", "location": "media_library.search.queries"})
            if not search.get("searched_at"):
                errors.append({"code": "missing_library_search_time", "location": "media_library.search.searched_at"})

    assets = manifest.get("assets", [])
    if not isinstance(assets, list):
        errors.append({"code": "invalid_manifest_assets", "location": "assets"})
        return errors, usage

    candidates: set[str] = set()
    for index, asset in enumerate(assets):
        location = f"assets[{index}]"
        if not isinstance(asset, dict):
            errors.append({"code": "invalid_manifest_asset", "location": location})
            continue
        classification = asset.get("reuse_classification")
        if classification not in ALLOWED_CLASSIFICATIONS:
            errors.append({"code": "missing_reuse_classification", "location": f"{location}.reuse_classification"})
            continue
        if classification == "library-candidate":
            if asset.get("id"):
                candidates.add(str(asset["id"]))
            continue
        if classification != "shared-library":
            continue
        library_id = asset.get("library_asset_id")
        version = asset.get("library_version")
        if not isinstance(library_id, str) or not ASSET_ID.fullmatch(library_id):
            errors.append({"code": "invalid_library_asset_id", "location": f"{location}.library_asset_id"})
            continue
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            errors.append({"code": "invalid_library_version", "location": f"{location}.library_version"})
            continue
        record = records.get((library_id, version))
        if not record or record.get("status") != "approved":
            errors.append({"code": "unresolved_library_version", "location": location})
        for field in ("reuse_reason", "scene_id", "narrative_role", "script_beat"):
            require_string(asset.get(field), f"{location}.{field}", errors)
        usage.append(
            {
                "library_asset_id": library_id,
                "library_version": version,
                "project": project,
                "episode_asset_id": asset.get("id"),
                "scene_id": asset.get("scene_id"),
                "narrative_role": asset.get("narrative_role"),
                "script_beat": asset.get("script_beat"),
                "source_range": asset.get("source_range"),
                "transformations": asset.get("transformations"),
                "reuse_reason": asset.get("reuse_reason"),
            }
        )

    if gate == "packaging":
        promotion = library.get("promotion_review")
        if not isinstance(promotion, dict) or promotion.get("status") != "completed":
            errors.append({"code": "promotion_review_not_completed", "location": "media_library.promotion_review.status"})
        else:
            promoted = {str(item) for item in promotion.get("promoted_asset_ids", [])}
            rejected = {str(item) for item in promotion.get("rejected_asset_ids", [])}
            declared = {str(item) for item in promotion.get("candidate_asset_ids", [])}
            if candidates != declared:
                errors.append({"code": "promotion_candidate_mismatch", "location": "media_library.promotion_review.candidate_asset_ids"})
            unresolved = candidates - promoted - rejected
            if unresolved:
                errors.append({"code": "undisposed_library_candidates", "location": "media_library.promotion_review", "message": ", ".join(sorted(unresolved))})
            if not promotion.get("reviewed_at"):
                errors.append({"code": "missing_promotion_review_time", "location": "media_library.promotion_review.reviewed_at"})
    return errors, usage


def command_search(args: argparse.Namespace, library: Path) -> int:
    records, errors = load_records(library)
    if errors:
        print(json.dumps({"passed": False, "errors": errors}))
        return 1
    tokens = [token for token in re.findall(r"[a-z0-9]+", args.query.lower()) if len(token) > 1]
    pool: list[dict[str, Any]] = []
    for record in records:
        if record.get("status") != "approved":
            continue
        discovery = record.get("discovery", {})
        if args.asset_type and record.get("asset_type") != args.asset_type:
            continue
        if args.narrative_role and args.narrative_role not in discovery.get("narrative_roles", []):
            continue
        if args.aspect_ratio and args.aspect_ratio not in discovery.get("aspect_ratios", []):
            continue
        pool.append(record)
    mode, note = "keyword", None
    matches: list[tuple[float, dict[str, Any]]] = []
    if args.semantic:
        docs = [(str(i), " ".join(str(x) for x in (r.get("title"), r.get("asset_type"), r.get("description"),
                                                   json.dumps(r.get("discovery", {}), ensure_ascii=False)) if x))
                for i, r in enumerate(pool)]
        ranked = semantic.rank(args.query, docs, "media-library") if semantic is not None else None
        if ranked is None:
            note = semantic.NOTE if semantic is not None else _SEMANTIC_UNAVAILABLE
        else:
            mode = "semantic"
            matches = [(score, pool[int(i)]) for i, score in ranked]
    if mode == "keyword":
        for record in pool:
            haystack = json.dumps(record, ensure_ascii=False).lower()
            score = sum(haystack.count(token) for token in tokens)
            if score:
                matches.append((score, record))
        matches.sort(key=lambda item: (-item[0], item[1]["asset_id"], item[1]["version"]))
    payload = [
        {
            "asset_id": record["asset_id"],
            "version": record["version"],
            "title": record["title"],
            "asset_type": record["asset_type"],
            "score": score,
            "preview": (record.get("files", {}).get("preview") or {}).get("path"),
            "rights": record.get("rights", {}).get("status"),
            "reuse_policy": record.get("reuse_policy"),
        }
        for score, record in matches[: max(1, args.limit)]
    ]
    result = {"passed": True, "query": args.query, "mode": mode, "matches": payload}
    if note:
        result["note"] = note
    print(json.dumps(result, ensure_ascii=False))
    return 0


def command_register(args: argparse.Namespace, library: Path) -> int:
    record_path = args.record.expanduser().resolve()
    master = args.master.expanduser().resolve()
    preview = args.preview.expanduser().resolve() if args.preview else None
    if not master.is_file() or (preview and not preview.is_file()):
        raise ValueError("master and optional preview must exist")
    record = load_json(record_path)
    preflight_errors = validate_record(record, library, require_files=False)
    preflight_errors = [error for error in preflight_errors if error["code"] not in {"missing_master_path", "invalid_master_checksum"}]
    if record.get("status") != "approved":
        preflight_errors.append({"code": "register_requires_approved_status", "location": "status"})
    if preflight_errors:
        print(json.dumps({"passed": False, "errors": preflight_errors}))
        return 1
    asset_id = record["asset_id"]
    version = record["version"]
    version_dir = library / "masters" / asset_id / f"v{version:03d}"
    target_master = version_dir / master.name
    target_record = library / "records" / f"{asset_id}--v{version:03d}.json"
    target_preview = library / "previews" / asset_id / f"v{version:03d}-{preview.name}" if preview else None
    if target_master.exists() or target_record.exists() or (target_preview and target_preview.exists()):
        raise FileExistsError("refusing to overwrite an existing library master or record")
    version_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(master, target_master)
    record.setdefault("files", {})["master"].update(
        {
            "path": target_master.relative_to(library).as_posix(),
            "sha256": checksum(target_master),
            "filename": target_master.name,
        }
    )
    if preview:
        assert target_preview is not None
        target_preview.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(preview, target_preview)
        record["files"]["preview"] = {
            "path": target_preview.relative_to(library).as_posix(),
            "sha256": checksum(target_preview),
        }
    final_errors = validate_record(record, library)
    if final_errors:
        target_master.unlink(missing_ok=True)
        if target_preview:
            target_preview.unlink(missing_ok=True)
        print(json.dumps({"passed": False, "errors": final_errors}))
        return 1
    write_json(target_record, record)
    print(json.dumps({"passed": True, "record": str(target_record), "master": str(target_master)}))
    return 0


def command_audit(args: argparse.Namespace, library: Path) -> int:
    records, record_errors = load_records(library)
    record_map = {(record["asset_id"], record["version"]): record for record in records}
    manifest_path = args.manifest.expanduser().resolve()
    manifest = load_yaml(manifest_path)
    manifest_errors, usage = validate_manifest(manifest, record_map, args.gate)
    errors = record_errors + manifest_errors
    report = {
        "schema_version": 1,
        "manifest": str(manifest_path),
        "gate": args.gate,
        "passed": not errors,
        "library_records": len(records),
        "library_usages": len(usage),
        "errors": errors,
    }
    if args.report:
        write_json(args.report.expanduser().resolve(), report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not errors else 1


def command_rebuild(workspace: Path, library: Path) -> int:
    library.mkdir(parents=True, exist_ok=True)
    records, errors = load_records(library)
    record_map = {(record["asset_id"], record["version"]): record for record in records}
    usage: list[dict[str, Any]] = []
    legacy_manifests: list[str] = []
    for manifest_path, lifecycle in manifest_paths(workspace):
        manifest = load_yaml(manifest_path)
        if not isinstance(manifest.get("media_library"), dict):
            legacy_manifests.append(str(manifest_path.relative_to(workspace)))
            continue  # legacy manifests become blocking when audited for a production or later gate
        manifest_errors, manifest_usage = validate_manifest(manifest, record_map, "planning")
        for error in manifest_errors:
            error["manifest"] = str(manifest_path)
        errors.extend(manifest_errors)
        for item in manifest_usage:
            item["lifecycle"] = lifecycle
            item["manifest"] = str(manifest_path.relative_to(workspace))
        usage.extend(manifest_usage)
    if errors:
        print(json.dumps({"passed": False, "errors": errors}, ensure_ascii=False))
        return 1
    generated_at = now()
    sorted_records = sorted(records, key=lambda item: (item["asset_id"], item["version"]))
    write_json(
        library / "catalog.json",
        {"schema_version": 1, "generated": True, "generated_at": generated_at, "assets": sorted_records},
    )
    usage.sort(key=lambda item: (item["library_asset_id"], item["library_version"], item["project"], str(item.get("scene_id"))))
    write_json(
        library / "usage-index.json",
        {"schema_version": 1, "generated": True, "generated_at": generated_at, "usage": usage},
    )
    lines = ["<!-- GENERATED by studio-plugin manage_media_library.py. Do not edit by hand. -->", "", "# Shared media catalog", ""]
    if not sorted_records:
        lines.append("No approved reusable assets are registered yet.")
    else:
        lines.extend(["| Asset | Version | Type | Concepts | Uses |", "|---|---:|---|---|---:|"])
        counts: dict[tuple[str, int], int] = {}
        for item in usage:
            key = (item["library_asset_id"], item["library_version"])
            counts[key] = counts.get(key, 0) + 1
        for record in sorted_records:
            concepts = ", ".join(record.get("discovery", {}).get("concepts", []))
            key = (record["asset_id"], record["version"])
            lines.append(f"| `{record['asset_id']}` | {record['version']} | {record['asset_type']} | {concepts} | {counts.get(key, 0)} |")
    (library / "catalog.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "records": len(records), "usages": len(usage), "legacy_manifests_skipped": legacy_manifests, "generated_at": generated_at}))
    return 0


def main() -> int:
    args = parse_args()
    workspace, library = resolved_roots(args)
    if args.command == "search":
        return command_search(args, library)
    if args.command == "register":
        return command_register(args, library)
    if args.command == "audit":
        return command_audit(args, library)
    return command_rebuild(workspace, library)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileExistsError, OSError, ValueError, json.JSONDecodeError, yaml.YAMLError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
