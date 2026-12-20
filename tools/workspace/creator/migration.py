"""Explicit v1 preview and create-only v2 staging."""
from collections.abc import Mapping
from copy import deepcopy
import json
from pathlib import Path

from tools.shared.creator_context import ConfigError, MigrationProposal
from tools.workspace import creator_config as v1
from tools.workspace.creator import transaction
from tools.workspace.creator.schema import decode_json, validate_v2_data


def _absolute_paths(data, base):
    def absolute(value):
        return str(base / value) if value is not None else None

    workspace = data["workspace"]
    for key in ("root", "state_root", "archive_root"):
        workspace[key] = absolute(workspace[key])
    for brand in data["brands"].values():
        brand["taste"] = {k: absolute(v) for k, v in brand["taste"].items()}
        brand["targets"] = absolute(brand["targets"])
        if brand["read_along"]:
            record = brand["read_along"]
            record["path"] = absolute(record["path"])
    for key in ("media_roots", "model_roots"):
        data["storage"][key] = list(map(absolute, data["storage"][key]))
    data["policy"] = {k: absolute(v) for k, v in data["policy"].items()}


def propose_migration(v1_path: Path, selections: Mapping) -> MigrationProposal:
    raw, identity = transaction.read(v1_path)
    try:
        old = v1.validate_config(decode_json(raw, field="source"))
    except v1.ConfigError:
        raise ConfigError("invalid_v1", "source") from None
    if not isinstance(selections, Mapping) or set(selections) - {"config", "reviewed_brand_root", "account_channels"}:
        raise ConfigError("invalid_fields", "selections")
    unresolved = []
    config = deepcopy(selections.get("config"))
    if config is None:
        unresolved.extend(("creator.id", "workspace.id", "workspace.state_root", "brands", "channels",
                           "connections", "storage", "capabilities", "policy"))
    else:
        validate_v2_data(config, v1_path)
        config["creator"].update(old["creator"])
        config["workspace"].update(root=old["paths"]["workspace"], archive_root=old["paths"]["archive"])
        _absolute_paths(config, v1_path.parent)
        validate_v2_data(config, v1_path)
    if selections.get("reviewed_brand_root") != old["paths"]["brand"]:
        unresolved.append("paths.brand")
    accounts = selections.get("account_channels", {})
    if not isinstance(accounts, Mapping) or set(accounts) - old["accounts"].keys():
        raise ConfigError("invalid_fields", "account_channels")
    for platform, legacy_account in old["accounts"].items():
        if legacy_account is not None:
            chosen = accounts.get(platform)
            channel = config["channels"].get(chosen, {}) if config and isinstance(chosen, str) else {}
            if channel.get("platform") != platform or not channel.get("subject_id"):
                unresolved.append("accounts." + platform)
    for key, model in old["models"].items():
        if any(value is not None for value in model.values()):
            unresolved.append("models." + key)
    if any(value is not None for value in old["presenter"].values()):
        unresolved.append("presenter")
    if old["providers"]:
        unresolved.append("providers")
    if config is None:
        config = {"version": 2, "creator": old["creator"], "workspace": {
            "root": str(v1_path.parent / old["paths"]["workspace"]),
            "archive_root": str(v1_path.parent / old["paths"]["archive"]),
        }}
    payload = (json.dumps(config, sort_keys=True, indent=2) + "\n").encode()
    return MigrationProposal(transaction.digest(raw), payload, tuple(sorted(unresolved)), v1_path, identity)


def _boundary(phase):
    """Interruption point for stage qualification."""


def stage_migration(proposal: MigrationProposal, destination: Path) -> Path:
    if proposal.unresolved_fields:
        raise ConfigError("unresolved", "migration")
    validate_v2_data(decode_json(proposal.proposed_bytes, field="candidate"), destination)

    def revalidate():
        raw, identity = transaction.read(proposal.source_path)
        if transaction.digest(raw) != proposal.source_digest or identity != proposal.source_identity:
            raise ConfigError("source_changed", "source")
        if destination.exists() or destination.is_symlink():
            raise ConfigError("destination_exists", "destination")

    transaction.install(destination, proposal.proposed_bytes, revalidate, replace=False, boundary=_boundary)
    return destination
