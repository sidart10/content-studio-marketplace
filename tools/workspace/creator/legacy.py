"""Offline comparison of explicitly declared, non-secret legacy evidence."""
import ast
from collections.abc import Mapping
from pathlib import Path

from tools.analytics.creator_routes import registry_path
from tools.shared.creator_context import ConfigError, CreatorContext
from tools.workspace.creator.schema import read_regular_json
from tools.workspace.creator.selection import load_binding
from tools.workspace.creator.state import bind_launcher


SOURCES = {
    "workspace_root": "workspace.root", "state_root": "workspace.state_root",
    "archive_root": "workspace.archive_root", "timezone": "creator.timezone",
    "channel_platform": "channel.platform", "subject_type": "channel.subject_type",
    "subject_id": "channel.subject_id", "handle": "channel.handle",
    "taste": "brand.taste", "targets": "brand.targets", "voice": "brand.voice",
    "avatar": "brand.avatar", "read_along": "brand.read_along",
    "review_destinations": "storage.review_destinations", "budget": "policy.budget",
    "media_roots": "storage.media_roots", "model_roots": "storage.model_roots",
    "release_registry": "workspace.derived_release_registry",
}


def resolved_fields(ctx: CreatorContext) -> dict:
    base = ctx.config.origin.parent

    def path(value):
        return str(base / value) if value is not None else None

    channel = ctx.channel or {}
    storage = ctx.config.data["storage"]
    read_along = ctx.brand["read_along"]
    return {
        "release_registry": str(registry_path(ctx)), "workspace_root": str(ctx.workspace_root), "state_root": str(ctx.state_root),
        "archive_root": path(ctx.archive_root), "timezone": ctx.config.data["creator"]["timezone"],
        "channel_platform": channel.get("platform"), "subject_type": channel.get("subject_type"),
        "subject_id": channel.get("subject_id"), "handle": channel.get("handle"),
        "taste": {key: str(value) for key, value in ctx.taste.items()}, "targets": str(ctx.targets),
        "voice": ctx.brand["voice"], "avatar": ctx.brand["avatar"],
        "read_along": dict(read_along, path=path(read_along["path"])) if read_along else None,
        "media_roots": [path(value) for value in storage["media_roots"]],
        "model_roots": [path(value) for value in storage["model_roots"]],
        "review_destinations": storage.get("review_destinations", {}),
        "budget": path(ctx.config.data["policy"].get("budget")),
    }


def _written_names(node):
    # Count writes conservatively even in nested or conditional scopes.
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return (node.id,)
    if isinstance(node, ast.alias):
        return (node.asname or node.name.split(".")[0],)
    if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.ExceptHandler,
                         ast.MatchAs, ast.MatchStar)):
        return (node.name,)
    if isinstance(node, ast.MatchMapping):
        return (node.rest,)
    return ()


def _release_defaults(path: Path) -> tuple[dict, set]:
    """Read simple release-module declarations as syntax. Never import that module."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError):
        raise ConfigError("source_unreadable", "legacy.releases") from None
    values = {}
    names = {"LOCAL_TZ": ("ZoneInfo", "timezone"),
             "REGISTRY_REL": ("Path", "release_registry"),
             "DEFAULT_BACKUP_ROOT": ("Path", "archive_root")}
    written = [name for node in ast.walk(tree) for name in _written_names(node)]
    wildcard = "*" in written
    unresolved = {field for name, (_, field) in names.items() if name in written or wildcard}
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target, call = node.targets[0], node.value
        if not isinstance(target, ast.Name) or target.id not in names:
            continue
        if wildcard or written.count(target.id) != 1:
            continue
        constructor, field = names[target.id]
        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                and call.func.id == constructor and not call.keywords and len(call.args) == 1
                and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)):
            values[field] = call.args[0].value
            unresolved.discard(field)
    return values, unresolved


def legacy_snapshot(declared_inputs: Mapping[str, Path]) -> dict:
    """Merge reviewed legacy-evidence.json extracts; disagreements remain unresolved."""
    values = {}
    conflicts = set()
    unsupported = set()
    for role, source in declared_inputs.items():
        path = Path(source)
        native = role == "release_defaults"
        if (not path.is_absolute() or path.name != ("releases.py" if native else "legacy-evidence.json")
                or ".." in path.parts or path.resolve() != path
                or any(p.lower() in {".treg", "keychains", ".ssh", ".aws", ".gnupg"}
                       for p in path.parts)):
            raise ConfigError("invalid_source", "legacy.inputs")
        if native and (not path.is_file() or path.parts[-3:] != ("tools", "posting", "releases.py")):
            raise ConfigError("invalid_source", "legacy.inputs")
        if native:
            document, unsupported = _release_defaults(path)
        else:
            document = read_regular_json(path, field="legacy.inputs")
        if not isinstance(document, dict) or document.keys() - SOURCES.keys():
            raise ConfigError("invalid_fields", "legacy.inputs")
        for key, value in document.items():
            if key in values and values[key] != value:
                conflicts.add(key)
            values[key] = value
    for key in conflicts | unsupported:
        values.pop(key, None)
    values["_conflicts"] = sorted(conflicts)
    values["_unsupported"] = sorted(unsupported)
    return values


def bound_legacy_snapshot(ctx: CreatorContext, binding_path: Path | None,
                          declared_inputs: Mapping[str, Path]) -> dict:
    if binding_path is None:
        raise ConfigError("legacy_opt_in_required", "binding")
    selected = bind_launcher(ctx, load_binding(binding_path))
    if not selected._legacy_embedded:
        raise ConfigError("legacy_opt_in_required", "binding")
    return legacy_snapshot(declared_inputs)


def compare_resolution(legacy: Mapping, candidate: CreatorContext) -> list[dict]:
    legacy = dict(legacy)
    registry = legacy.get("release_registry")
    registry_needs_root = isinstance(registry, str) and not Path(registry).is_absolute()
    if registry_needs_root:
        root = legacy.get("workspace_root")
        if isinstance(root, str) and Path(root).is_absolute():
            legacy["release_registry"] = str(Path(root) / registry)
            registry_needs_root = False
    rows = []
    for field, value in resolved_fields(candidate).items():
        status = "unresolved"
        if field in legacy.get("_unsupported", ()):
            reason = "unsupported_source_write"
        elif field in legacy.get("_conflicts", ()):
            reason = "conflicting_evidence"
        elif field not in legacy or legacy[field] is None:
            reason = "missing_evidence"
        elif field == "release_registry" and registry_needs_root:
            reason = "legacy_workspace_unknown"
        elif value is None:
            reason = "candidate_unset"
        elif field == "subject_id" and legacy[field] == value:
            reason = "identity_unverified"
        elif legacy[field] == value:
            status, reason = "match", "same_declaration"
        else:
            status, reason = "different", "declarations_differ"
        rows.append({"field": field, "status": status, "reason": reason})
    return rows
