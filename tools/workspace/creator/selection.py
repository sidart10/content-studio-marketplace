"""Choose an explicit configuration and its brand and optional channel."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
import re

from tools.shared.creator_context import ConfigError, CreatorConfig, CreatorContext
from tools.workspace.creator.schema import canonical_digest, read_regular_json, valid_path


@dataclass(frozen=True)
class LauncherBinding:
    version: int
    config_path: Path
    generation: int
    engine_digest: str
    legacy_adapter: bool = False
    activation_id: str | None = None


def load_binding(path: Path) -> LauncherBinding:
    """Read a private launcher binding. A relative config path uses the binding directory."""
    path = Path(path).absolute()
    data = read_regular_json(path, field="binding")
    return parse_binding(data, path)


def parse_binding(data: object, path: Path) -> LauncherBinding:
    """Decode one snapshot using the private binding location as its base."""
    required = {"version", "config_path", "generation", "engine_digest"}
    if not isinstance(data, dict) or not required <= data.keys() <= required | {"legacy_adapter", "activation_id"}:
        raise ConfigError("invalid_fields", "binding")
    if type(data["version"]) is not int or data["version"] != 1:
        raise ConfigError("unsupported_version", "binding.version")
    if not valid_path(data["config_path"]):
        raise ConfigError("invalid_fields", "binding.config_path")
    if type(data["generation"]) is not int or data["generation"] < 0:
        raise ConfigError("invalid_fields", "binding.generation")
    if not isinstance(data["engine_digest"], str) or not re.fullmatch(r"[0-9a-f]{64}", data["engine_digest"]):
        raise ConfigError("invalid_fields", "binding.engine_digest")
    if type(data.get("legacy_adapter", False)) is not bool:
        raise ConfigError("invalid_fields", "binding.legacy_adapter")
    if "activation_id" in data and not (isinstance(data["activation_id"], str) and re.fullmatch(r"[0-9a-f]{64}", data["activation_id"])):
        raise ConfigError("invalid_fields", "binding.activation_id")
    return LauncherBinding(**(data | {"config_path": path.parent / data["config_path"]}))


def resolve_selection(cli_path: Path | None, binding_path: Path | None) -> Path:
    """Return an explicit config path. Relative CLI input uses the caller's directory."""
    explicit = Path(cli_path).absolute() if cli_path is not None else None
    bound = load_binding(binding_path).config_path if binding_path is not None else None
    if explicit is not None and bound is not None and explicit != bound:
        raise ConfigError("selection_conflict", "config_path")
    selected = explicit if explicit is not None else bound
    if selected is None:
        raise ConfigError("selection_required", "config_path")
    return selected


def _plain_json(value):
    if isinstance(value, Mapping):
        return {key: _plain_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain_json(item) for item in value]
    return value


def select_context(config: CreatorConfig, *, engine_root: Path,
                   brand_id: str | None, channel_id: str | None) -> CreatorContext:
    """Select a brand and leave the channel unset unless explicitly selected."""
    data = config.data
    if brand_id is None:
        if len(data["brands"]) != 1:
            raise ConfigError("brand_required", "brand_id")
        brand_id = next(iter(data["brands"]))
    if brand_id not in data["brands"]:
        raise ConfigError("unknown_brand", "brand_id")
    brand = data["brands"][brand_id]
    channel = None
    if channel_id is not None:
        channel = data["channels"].get(channel_id)
        if channel is None:
            raise ConfigError("unknown_channel", "channel_id")
        if channel["brand_id"] != brand_id:
            raise ConfigError("channel_brand_mismatch", "channel_id")
    workspace = data["workspace"]
    base = config.origin.parent
    return CreatorContext(
        config=config, creator_id=data["creator"]["id"], workspace_id=workspace["id"],
        brand_id=brand_id, channel_id=channel_id, engine_root=Path(engine_root).absolute(),
        workspace_root=base / workspace["root"], state_root=base / workspace["state_root"],
        archive_root=None if workspace["archive_root"] is None else base / workspace["archive_root"],
        brand=brand, channel=channel, taste={key: base / value for key, value in brand["taste"].items()},
        targets=base / brand["targets"],
        connection_digests={
            key: canonical_digest({"id": key, "connection": _plain_json(connection)})
            for key, connection in data["connections"].items()
        },
    )
