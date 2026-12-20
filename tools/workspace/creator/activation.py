"""Explicit offline planning and compare-and-replace of a private launcher binding."""
from dataclasses import asdict, fields
import json
from pathlib import Path
import re

from tools.shared.creator_context import ActivationProposal, ConfigError
from tools.workspace import creator_config as v1
from tools.workspace.creator import transaction
from tools.workspace.creator.schema import decode_json, validate_v2_data
from tools.workspace.creator.selection import parse_binding


def _boundary(phase):
    """Interruption point for transaction qualification."""


def _metadata(record):
    for key in ("engine_version", "workspace_id", "idle_reference", "approval_reference", "recovery_reference"):
        value = getattr(record, key)
        if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,255}", value):
            raise ConfigError("missing_or_invalid", key)
    for field in ("reader_versions", "candidate_reader_versions"):
        versions = getattr(record, field)
        if not versions or any(type(v) is not int or v < 1 for v in versions):
            raise ConfigError("invalid_fields", field)
    if type(record.expected_generation) is not int or record.expected_generation < 0:
        raise ConfigError("invalid_fields", "generation")
    if len(record.identities) != 2:
        raise ConfigError("missing_or_invalid", "identities")
    if not isinstance(record.engine_source_digest, str) or not re.fullmatch("[0-9a-f]{64}", record.engine_source_digest):
        raise ConfigError("invalid_fields", "engine_source_digest")


def _inputs(binding_path, rollback_reference, candidate_reference, state_reference):
    backup, backup_id = transaction.read(rollback_reference)
    old = parse_binding(decode_json(backup, field="rollback"), binding_path)
    original, original_id = transaction.read(old.config_path)
    candidate, candidate_id = transaction.read(candidate_reference)
    selected = validate_v2_data(decode_json(candidate, field="candidate"), candidate_reference)
    workspace = selected.origin.parent / selected.data["workspace"]["root"]
    workspace_identity = transaction.identity(workspace)
    if not workspace.is_dir():
        raise ConfigError("invalid_fields", "workspace.root")
    state, state_id = transaction.read(state_reference)
    paths = (binding_path, rollback_reference, old.config_path, candidate_reference, state_reference)
    if len({transaction.identity(p)[0][-1] for p in paths}) != len(paths):
        raise ConfigError("overlapping_inputs", "activation")
    # Reader requirements may grow after activation. Check the current declaration
    # each time, while keeping the path and directory identity fixed.
    identities = (transaction.identity(binding_path.parent), backup_id, original_id, candidate_id,
                  state_id[0][:-1], state_id[1], workspace_identity)
    return backup, old, original, transaction.digest(candidate), selected, decode_json(state, field="state"), identities


def _check_workspace(record, old, original, selected, state, *, rollback):
    previous = decode_json(original, field="rollback.config")
    if not isinstance(state, dict) or set(state) != {"workspace_id", "required_reader_version"}:
        raise ConfigError("invalid_fields", "state")
    required = state["required_reader_version"]
    if type(required) is not int or required < 1:
        raise ConfigError("invalid_fields", "state")
    if state["workspace_id"] != record.workspace_id or selected.data["workspace"]["id"] != record.workspace_id:
        raise ConfigError("workspace_changed", "workspace_id")
    if not isinstance(previous, dict) or type(previous.get("version")) is not int:
        raise ConfigError("unsupported_reader_use_recovery_reference", "rollback")
    if required not in record.reader_versions or previous["version"] not in record.reader_versions:
        raise ConfigError("unsupported_reader_use_recovery_reference", "rollback")
    if previous["version"] == 2:
        before = validate_v2_data(previous, old.config_path)
        if (before.data["workspace"]["id"] != record.workspace_id
                or before.origin.parent / before.data["workspace"]["root"]
                != selected.origin.parent / selected.data["workspace"]["root"]):
            raise ConfigError("workspace_changed", "workspace_id")
    elif previous["version"] == 1 and old.legacy_adapter:
        try:
            previous = v1.validate_config(previous)
        except v1.ConfigError:
            raise ConfigError("invalid_v1", "rollback") from None
        before_root = old.config_path.parent / previous["paths"]["workspace"]
        after_root = selected.origin.parent / selected.data["workspace"]["root"]
        if before_root != after_root:
            raise ConfigError("workspace_changed", "workspace.root")
    else:
        raise ConfigError("unsupported_reader_use_recovery_reference", "rollback")
    if not rollback and (required not in record.candidate_reader_versions or 2 not in record.candidate_reader_versions):
        raise ConfigError("unsupported_reader_use_recovery_reference", "candidate")


def prepare_activation(*, binding_path: Path, candidate_reference: Path, rollback_reference: Path,
                       state_reference: Path, workspace_id: str, engine_version: str, engine_source_digest: str,
                       idle_reference: str, approval_reference: str, recovery_reference: str,
                       reader_versions=(2,), candidate_reader_versions=(2,)) -> ActivationProposal:
    """Capture reviewed inputs, existing exact-byte recovery copy and path identities."""
    live, live_id = transaction.read(binding_path)
    backup, old, original, candidate_digest, selected, state, identities = _inputs(
        binding_path, rollback_reference, candidate_reference, state_reference)
    if live != backup:
        raise ConfigError("backup_mismatch", "rollback")
    record = ActivationProposal(
        expected_binding_digest=transaction.digest(live), expected_generation=old.generation,
        candidate_reference=candidate_reference, rollback_reference=rollback_reference, binding_path=binding_path,
        before_config_digest=transaction.digest(original), after_config_digest=candidate_digest,
        engine_version=engine_version, engine_source_digest=engine_source_digest, workspace_id=workspace_id,
        idle_reference=idle_reference, approval_reference=approval_reference, recovery_reference=recovery_reference,
        reader_versions=tuple(reader_versions), candidate_reader_versions=tuple(candidate_reader_versions),
        identities=(live_id, identities), state_reference=state_reference,
    )
    _metadata(record)
    _check_workspace(record, old, original, selected, state, rollback=False)
    return record


def _encoding(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()


_PATH_FIELDS = ("binding_path", "candidate_reference", "rollback_reference", "state_reference")


def encode_activation_record(proposal: ActivationProposal) -> bytes:
    """Produce versioned private JSON for the operator's independent recovery copy."""
    _metadata(proposal)
    values = asdict(proposal)
    for key in _PATH_FIELDS:
        values[key] = str(values[key])
    return _encoding({"record_version": 1, "proposal": values})


def decode_activation_record(raw: bytes) -> ActivationProposal:
    """Read trusted offline metadata. The caller supplies its trusted provenance."""
    envelope = decode_json(raw, field="activation_record")
    if (not isinstance(envelope, dict) or set(envelope) != {"record_version", "proposal"}
            or type(envelope["record_version"]) is not int or envelope["record_version"] != 1):
        raise ConfigError("unsupported_version", "activation_record")
    values = envelope["proposal"]
    if not isinstance(values, dict) or set(values) != {item.name for item in fields(ActivationProposal)}:
        raise ConfigError("invalid_fields", "activation_record")
    for key in _PATH_FIELDS:
        if not isinstance(values[key], str) or not Path(values[key]).is_absolute():
            raise ConfigError("unsafe_path", "activation_record")
        values[key] = Path(values[key])
    if not all(isinstance(values[key], list) for key in ("reader_versions", "candidate_reader_versions", "identities")):
        raise ConfigError("invalid_fields", "activation_record")
    proposal = ActivationProposal(**values)
    _metadata(proposal)
    return proposal


def _apply(record, expected_generation, *, rollback):
    _metadata(record)
    if type(expected_generation) is not int or expected_generation != record.expected_generation + int(rollback):
        raise ConfigError("stale_generation", "binding")

    def validated_payload():
        live, live_id = transaction.read(record.binding_path)
        backup, old, original, candidate_digest, selected, state, identities = _inputs(
            record.binding_path, record.rollback_reference, record.candidate_reference, record.state_reference)
        if ((transaction.digest(backup), transaction.digest(original), candidate_digest)
                != (record.expected_binding_digest, record.before_config_digest, record.after_config_digest)
                or identities != record.identities[1] or old.generation != record.expected_generation):
            raise ConfigError("inputs_changed", "activation")
        _check_workspace(record, old, original, selected, state, rollback=rollback)
        activation_id = transaction.digest(encode_activation_record(record))
        active = _encoding(dict(version=1, generation=old.generation + 1, config_path=str(record.candidate_reference),
                                engine_digest=record.engine_source_digest, activation_id=activation_id,
                                legacy_adapter=old.legacy_adapter))
        if rollback:
            prior_id = record.identities[0]
            if live_id[0][:-1] != prior_id[0][:-1] or live_id[1] != prior_id[1]:
                raise ConfigError("path_changed", "binding")
            if live != active:
                raise ConfigError("binding_changed", "binding")
            restored = decode_json(backup, field="rollback")
            restored["generation"] = old.generation + 2
            return _encoding(restored)
        if live != backup or live_id != record.identities[0]:
            raise ConfigError("binding_changed", "binding")
        return active

    payload = validated_payload()
    transaction.install(record.binding_path, payload, validated_payload, replace=True, boundary=_boundary)


def activate_binding(proposal: ActivationProposal, *, expected_generation: int) -> None:
    _apply(proposal, expected_generation, rollback=False)


def rollback_binding(proposal: ActivationProposal, *, expected_generation: int) -> None:
    _apply(proposal, expected_generation, rollback=True)
