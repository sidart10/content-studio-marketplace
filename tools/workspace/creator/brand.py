"""Read the selected brand's explicitly declared private editorial material."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

from tools.shared.creator_context import ConfigError, CreatorContext
from tools.workspace.creator.state import (
    _checked, _fold, _owner, _overlaps, _same_volume_overlap, context_path,
)
from tools.workspace.creator.topology import probe


def _reference(ctx, target):
    workspace = context_path(ctx, "workspace")
    engine = ctx.engine_root
    base = _checked(ctx.config.origin.parent)
    target = _checked(target)
    # Prefer the workspace boundary even when its parent holds the configuration.
    if target.is_relative_to(workspace):
        root = workspace
    elif target.is_relative_to(base):
        root = base
    else:
        raise ConfigError("outside_root", "brand")
    embedded = ctx._legacy_embedded and root == workspace == engine / "workspace"
    if _overlaps(root, engine) and not embedded:
        raise ConfigError("root_overlap", "brand")
    owned, installed = probe(root), probe(engine)
    if _same_volume_overlap(owned, installed) and not (
        embedded and owned[:2] == installed[:2] and owned.address == installed.address / "workspace"
    ):
        raise ConfigError("root_overlap", "brand")
    if not embedded:
        _owner(ctx, root)
    if target == root or _fold(target) == _fold(ctx.config.origin) or _fold(target).name == ".creator-owner.json":
        raise ConfigError("protected_path", "brand")
    for part in (target, *target.parents):
        if part == root:
            break
        here = probe(part)
        if here[:2] != owned[:2] or _fold(here.address) != _fold(owned.address / part.relative_to(root)):
            raise ConfigError("mount_crossing", "brand")
    for parent in target.parents:
        marker = parent / ".creator-owner.json"
        if marker.exists() or marker.is_symlink():
            _owner(ctx, parent)
    try:
        info = target.lstat()
        if target.samefile(ctx.config.origin):
            raise ConfigError("protected_path", "brand")
    except OSError:
        raise ConfigError("unavailable", "brand") from None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ConfigError("protected_path", "brand")
    if not os.access(target, os.R_OK):
        raise ConfigError("unreadable_reference", "brand")
    return target


def brand_bundle(ctx: CreatorContext) -> dict[str, Path]:
    """Use namespaced roles so a taste key can never replace the targets file."""
    return {**{f"taste.{k}": _reference(ctx, v) for k, v in ctx.taste.items()},
            "targets": _reference(ctx, ctx.targets)}


def writing_inputs(ctx: CreatorContext) -> dict[str, Path]:
    """Check declared host input metadata without opening the editorial files."""
    if "writing" not in ctx.config.data["capabilities"]:
        raise ConfigError("capability_unrequested", "writing")
    return brand_bundle(ctx)


def writing_context(ctx: CreatorContext, brief: str) -> str:
    """Private input for the selected write-social-posts drafting branch."""
    inputs = writing_inputs(ctx)
    lines = [f"Writing brief\n{brief}", f"Creator {ctx.creator_id}, brand {ctx.brand_id}",
             f"Source {ctx.config.origin} ({ctx.config_digest})"]
    for role, path in inputs.items():
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeError, OSError):
            raise ConfigError("unreadable_reference", "brand") from None
        lines.append(f"{role} ({path})\n{content}")
    lines.extend(["Private policy references\n" + json.dumps(dict(ctx.config.data["policy"])),
                  "No consequential authorization. Draft only."])
    return "\n\n".join(lines)
