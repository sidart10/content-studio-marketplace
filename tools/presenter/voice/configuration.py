"""Describe independently selected presenter settings without starting a runtime."""
from pathlib import Path

from tools.shared.creator_context import ConfigError, CreatorContext
from tools.workspace.creator.state import (
    _fold, _overlaps, _owner, _same_volume_overlap, context_path,
)
from tools.workspace.creator.topology import probe


def _model_reason(ctx, raw):
    base = ctx.config.origin.parent
    path = base / Path(raw)
    roots = [base / value for value in ctx.config.data["storage"]["model_roots"]]
    selected = [root for root in roots if path.is_relative_to(root)]
    if not selected:
        return "model_outside_roots"
    root = max(selected, key=lambda item: len(item.parts))
    workspace = context_path(ctx, "workspace")
    engine = ctx.engine_root
    embedded = (ctx._legacy_embedded and workspace == engine / "workspace"
                and root.is_relative_to(workspace))
    if _overlaps(root, engine) and not embedded:
        raise ConfigError("root_overlap", "storage.model_roots")

    installed = probe(engine)
    for part in (*reversed(path.parents), path):
        # Check each boundary before descending into anything it owns.
        if part.is_symlink() or part.name == "..":
            raise ConfigError("unsafe_path", "storage.model_roots")
        if part.is_relative_to(root):
            location = probe(part)
            if _same_volume_overlap(location, installed) and not (
                embedded and location[:2] == installed[:2]
                and location.address == installed.address / part.relative_to(engine)
            ):
                raise ConfigError("root_overlap", "storage.model_roots")
            if part == root:
                owned = location
            elif (location[:2] != owned[:2] or
                  _fold(location.address) != _fold(owned.address / part.relative_to(root))):
                raise ConfigError("mount_crossing", "storage.model_roots")
        marker = part / ".creator-owner.json"
        if marker.exists() or marker.is_symlink():
            _owner(ctx, part)
    if not (path.is_dir() or path.is_file()):
        return "model_missing"
    return None


def presenter_settings(ctx: CreatorContext, capability: str) -> dict:
    if capability not in {"voice", "avatar", "read_along"}:
        raise ConfigError("unknown_capability", "presenter")
    record = ctx.brand[capability]
    storage = ctx.config.data["storage"]
    result = dict(status="unconfigured" if record is None else "configured",
                  settings=None if record is None else dict(record),
                  review_destinations=dict(storage.get("review_destinations", {})),
                  policy_refs=dict(ctx.config.data["policy"]), authorized=False, reasons=[])
    if record is None:
        return result
    if capability == "read_along":
        result["status"] = "unavailable"
        raw = record["path"]
        reason = "model_missing" if raw is None else _model_reason(ctx, raw)
        if reason:
            result["reasons"].append(reason)
        result["reasons"].append("runtime_unavailable")
    return result
