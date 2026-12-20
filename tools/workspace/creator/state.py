"""Inspect creator roots and revalidate private destinations immediately before IO."""
from __future__ import annotations

from dataclasses import replace
from functools import cache
from pathlib import Path
import json
import re
import stat
import unicodedata

from tools.shared.creator_context import ConfigError, CreatorContext
from tools.workspace.creator.selection import LauncherBinding
from tools.workspace.creator.topology import VolumePath, probe as _topology

_MARKER = ".creator-owner.json"
_COMPONENT = re.compile(r"[a-z0-9][a-z0-9_.-]{0,127}")


def bind_launcher(ctx: CreatorContext, binding: LauncherBinding) -> CreatorContext:
    """Apply an explicitly loaded private launcher binding to its selected config."""
    if binding.config_path != ctx.config.origin:
        raise ConfigError("selection_conflict", "binding.config_path")
    return replace(ctx, _legacy_embedded=binding.legacy_adapter)


def _fold(path: Path) -> Path:
    # Protect existing and prospective names on case/normalization-insensitive volumes.
    return Path(unicodedata.normalize("NFC", str(path)).casefold())


def _overlaps(a: Path, b: Path) -> bool:
    a, b = _fold(a), _fold(b)
    return a.is_relative_to(b) or b.is_relative_to(a)


def _checked(path: Path) -> Path:
    if path.anchor != "/" or ".." in path.parts:
        raise ConfigError("unsafe_path", "path")
    try:
        for part in (*reversed(path.parents), path):
            if part.is_symlink():
                raise ConfigError("unsafe_path", "path")
    except OSError:
        raise ConfigError("unavailable", "path") from None
    return path


def _storage(ctx, kind):
    return tuple(ctx.config.origin.parent / value for value in ctx.config.data["storage"][kind])


def _layout(ctx):
    workspace, state, engine = map(_checked, (ctx.workspace_root, ctx.state_root, ctx.engine_root))
    embedded = ctx._legacy_embedded and workspace == engine / "workspace"
    if _overlaps(workspace, engine) and not embedded:
        raise ConfigError("root_overlap", "workspace.root")
    if _overlaps(state, engine) and not (embedded and state.is_relative_to(workspace)):
        raise ConfigError("root_overlap", "workspace.state_root")
    if _overlaps(state, workspace) and (state == workspace or not state.is_relative_to(workspace)):
        raise ConfigError("root_overlap", "workspace.state_root")
    return workspace, state, engine


def context_path(ctx: CreatorContext, kind: str) -> Path:
    """Inspect a root. Indexed media/model roots follow declaration order."""
    workspace, state, engine = _layout(ctx)
    if kind in {"workspace", "state", "engine"}:
        return {"workspace": workspace, "state": state, "engine": engine}[kind]
    if kind == "archive":
        archive = ctx.archive_root
        if archive is None or not _checked(archive).is_dir():
            raise ConfigError("unavailable", "workspace.archive_root")
        if any(_overlaps(archive, root) for root in (workspace, state, engine)):
            raise ConfigError("root_overlap", "workspace.archive_root")
        return archive
    match = re.fullmatch(r"(media|model):([0-9]{1,8})", kind)
    if match:
        roots = _storage(ctx, match[1] + "_roots")
        index = int(match[2])
        if index < len(roots):
            source = _checked(roots[index])
            if not source.is_dir():
                raise ConfigError("unavailable", "storage")
            return source
    raise ConfigError("unknown_kind", "path")


def _same_volume_overlap(a: VolumePath, b: VolumePath):
    same_device = a.device == b.device or (a.fsid is not None and a.fsid == b.fsid)
    return same_device and _overlaps(a.address, b.address)


def _check_write_topology(ctx, target, root):
    # Snapshot observations only for this check; never reuse across writes.
    locate = cache(_topology)
    destination = locate(target)
    owned = locate(root)
    if _fold(destination.address) != _fold(owned.address / target.relative_to(root)):
        raise ConfigError("mount_crossing", "path")
    for part in (target, *target.parents):
        if part == root:
            break
        if locate(part)[:2] != owned[:2]:
            raise ConfigError("mount_crossing", "path")

    engine = locate(ctx.engine_root)
    workspace = locate(ctx.workspace_root)
    state = locate(ctx.state_root)
    embedded = ctx._legacy_embedded and ctx.workspace_root == ctx.engine_root / "workspace"
    for path, location in ((ctx.workspace_root, workspace), (ctx.state_root, state)):
        if _same_volume_overlap(location, engine):
            if not (embedded and path.is_relative_to(ctx.workspace_root)
                    and location[:2] == engine[:2]
                    and location.address == engine.address / path.relative_to(ctx.engine_root)):
                raise ConfigError("root_overlap", "path")
    if _same_volume_overlap(state, workspace):
        if (not ctx.state_root.is_relative_to(ctx.workspace_root)
                or state[:2] != workspace[:2]
                or state.address != workspace.address / ctx.state_root.relative_to(ctx.workspace_root)):
            raise ConfigError("root_overlap", "workspace.state_root")
    if root == ctx.archive_root:
        archive = owned
        if any(_same_volume_overlap(archive, location) for location in (engine, workspace, state)):
            raise ConfigError("root_overlap", "workspace.archive_root")
    for protected in (ctx.config.origin, *_storage(ctx, "media_roots"), *_storage(ctx, "model_roots")):
        if _same_volume_overlap(destination, locate(protected)):
            raise ConfigError("readonly", "path")


def _owner(ctx, directory):
    marker = directory / _MARKER
    try:
        info = marker.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 or info.st_nlink != 1:
            raise ConfigError("owner_unavailable", "path")
        with marker.open("rb") as stream:
            record = json.loads(stream.read(1025))
    except (OSError, ValueError, RecursionError):
        raise ConfigError("owner_unavailable", "path") from None
    if record != {"creator_id": ctx.creator_id, "workspace_id": ctx.workspace_id}:
        raise ConfigError("owner_mismatch", "path")


def validate_write_target(ctx: CreatorContext, target: Path) -> Path:
    """Authorize a leaf destination at the point of use. Does not create anything."""
    workspace, state, _ = _layout(ctx)
    target = _checked(target)
    if any(_fold(Path(part)).name == _MARKER for part in target.parts):
        raise ConfigError("protected_path", "path")
    if _overlaps(target, _checked(ctx.config.origin)):
        raise ConfigError("protected_path", "path")
    for source in (*_storage(ctx, "media_roots"), *_storage(ctx, "model_roots")):
        if _overlaps(target, _checked(source)):
            raise ConfigError("readonly", "storage")
    archive = ctx.archive_root
    if archive is not None and _overlaps(target, archive):
        root = context_path(ctx, "archive")
    elif target.is_relative_to(state):
        root = state
    elif target.is_relative_to(workspace):
        root = workspace
    else:
        raise ConfigError("outside_root", "path")
    if (not target.is_relative_to(root) or target == root
            or (root == workspace and _overlaps(target, state))):
        raise ConfigError("protected_path", "path")
    _check_write_topology(ctx, target, root)
    _owner(ctx, root)
    # A nested private root can carry its own, conflicting owner.
    for parent in target.parents:
        if parent != root and ((parent / _MARKER).exists() or (parent / _MARKER).is_symlink()):
            _owner(ctx, parent)
    try:
        info = target.lstat()
    except FileNotFoundError:
        return target
    except OSError:
        raise ConfigError("unavailable", "path") from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ConfigError("protected_path", "path")
    return target


def state_path(ctx: CreatorContext, namespace: str, key: str) -> Path:
    """Return an owner-checked path for two portable ASCII components."""
    for component in (namespace, key):
        if not isinstance(component, str) or not _COMPONENT.fullmatch(component):
            raise ConfigError("invalid_component", "state")
    if namespace == "refresh":
        digest = ctx.connection_digests.get(key)
        if digest is None:
            raise ConfigError("unknown_connection", "state")
        return validate_write_target(ctx, ctx.state_root / namespace / key / digest)
    return validate_write_target(ctx, ctx.state_root / namespace / key)
