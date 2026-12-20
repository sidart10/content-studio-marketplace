"""Bind offline processes to an explicit creator selection."""
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
import json
import os
import sys

from tools.shared.creator_context import ConfigError, CreatorContext
from tools.shared.paths import engine_root
from tools.workspace.creator.schema import canonical_digest, load_v2
from tools.workspace.creator.selection import select_context
from tools.workspace.creator.state import context_path, validate_write_target


# Each entry owns an exact argument shape and a trusted child program.
_CHILD_PROGRAMS = MappingProxyType({
    "context-probe": (("inspect",), "import sys; sys.path.insert(0, sys.argv[1]); "
                      "from tools.workspace.creator.execution import _probe; sys.exit(_probe())"),
})
CHILD_CAPABILITIES = _CHILD_PROGRAMS.keys()


def _current(ctx: CreatorContext) -> CreatorContext:
    if ctx.engine_root != engine_root() or ctx._legacy_embedded:
        raise ConfigError("engine_unavailable", "execution.engine")
    selected = select_context(load_v2(ctx.config.origin), engine_root=engine_root(),
                              brand_id=ctx.brand_id, channel_id=ctx.channel_id)
    if selected != ctx:
        raise ConfigError("binding_mismatch", "execution.context")
    return selected


def bind_service(ctx: CreatorContext) -> str:
    """Freeze the effective selection for later comparison at each request."""
    ctx = _current(ctx)
    return canonical_digest({
        "origin": str(ctx.config.origin), "config": ctx.config_digest,
        "creator": ctx.creator_id, "workspace": ctx.workspace_id, "brand": ctx.brand_id,
        "channel": ctx.channel_id, "connections": dict(ctx.connection_digests),
        "roots": [str(context_path(ctx, key)) for key in ("engine", "workspace", "state")],
        "archive": str(ctx.archive_root) if ctx.archive_root is not None else None,
    })


def verify_service(binding: str, ctx: CreatorContext) -> None:
    if bind_service(ctx) != binding:
        raise ConfigError("binding_mismatch", "execution.context")


def build_child_env(ctx: CreatorContext, base: Mapping[str, str]) -> dict[str, str]:
    """Construct every value explicitly. No ambient variable is required."""
    binding = bind_service(ctx)
    env = {"CREATOR_CONFIG": str(ctx.config.origin), "CREATOR_BRAND": ctx.brand_id,
           "CREATOR_CHANNEL": ctx.channel_id or "", "CREATOR_BINDING": binding}
    for name, key in (("HOME", "home"), ("TMPDIR", "tmp")):
        directory = ctx.state_root / "runtime" / key
        # Validate a prospective leaf so the directory and its marker are checked.
        validate_write_target(ctx, directory / "runtime-check")
        if not directory.is_dir():
            raise ConfigError("runtime_unavailable", "execution.runtime")
        env[name] = str(directory)
    return env


def capability_env(ctx: CreatorContext, capability: str) -> dict[str, str]:
    """Validate the requested route and produce its currently usable environment."""
    if capability not in _CHILD_PROGRAMS:
        raise ConfigError("unmigrated", "execution.capability")
    if capability not in ctx.config.data["capabilities"]:
        raise ConfigError("not_requested", "execution.capability")
    if ctx._legacy_embedded:
        raise ConfigError("legacy_launcher_unmigrated", "execution.capability")
    return build_child_env(ctx, {})


def prepare_child(ctx: CreatorContext, capability: str,
                  argv: tuple[str, ...]) -> tuple[tuple[str, ...], dict[str, str]]:
    env = capability_env(ctx, capability)
    accepted, program = _CHILD_PROGRAMS[capability]
    if argv != accepted:
        raise ConfigError("unsupported_command", "execution.argv")
    # Isolated mode ignores cwd, PYTHON* overrides and the user site. Only
    # installed engine code and this interpreter's trusted dependencies run.
    return (sys.executable, "-I", "-B", "-c", program, str(engine_root())), env


def _probe() -> int:
    try:
        ctx = select_context(load_v2(Path(os.environ["CREATOR_CONFIG"])), engine_root=engine_root(),
                             brand_id=os.environ["CREATOR_BRAND"],
                             channel_id=os.environ["CREATOR_CHANNEL"] or None)
        env = capability_env(ctx, "context-probe")
        if env["CREATOR_BINDING"] != os.environ["CREATOR_BINDING"]:
            raise ConfigError("binding_mismatch", "execution.context")
        if any(os.environ.get(key) != env[key] for key in ("HOME", "TMPDIR")):
            raise ConfigError("binding_mismatch", "execution.runtime")
    except (ConfigError, KeyError):
        return 1
    print(json.dumps({"creator": ctx.creator_id, "workspace": ctx.workspace_id,
                      "brand": ctx.brand_id, "channel": ctx.channel_id}))
    return 0
