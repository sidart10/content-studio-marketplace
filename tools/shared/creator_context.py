"""Immutable data contracts for creator-mode tools."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import MappingProxyType


class ConfigError(ValueError):
    """Report a stable code and a safe field name."""

    def __init__(self, code: str, field: str):
        super().__init__(f"{code}:{field}")
        self.code = code
        self.field = field


def freeze(value):
    """Copy JSON-style collections into recursively immutable equivalents."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class CreatorConfig:
    data: Mapping = field(repr=False)
    origin: Path = field(repr=False)
    digest: str

    def __post_init__(self):
        object.__setattr__(self, "data", freeze(self.data))


@dataclass(frozen=True)
class CreatorContext:
    config: CreatorConfig
    creator_id: str
    workspace_id: str
    brand_id: str
    channel_id: str | None
    engine_root: Path
    workspace_root: Path
    state_root: Path
    archive_root: Path | None
    brand: Mapping = field(repr=False)
    channel: Mapping | None = field(repr=False)
    taste: Mapping[str, Path] = field(repr=False)
    targets: Path = field(repr=False)
    connection_digests: Mapping[str, str]
    _legacy_embedded: bool = field(default=False, repr=False)

    def __post_init__(self):
        for name in ("brand", "channel", "taste", "connection_digests"):
            object.__setattr__(self, name, freeze(getattr(self, name)))

    @property
    def config_digest(self) -> str:
        return self.config.digest


@dataclass(frozen=True)
class ConnectionBinding:
    creator_id: str
    workspace_id: str
    brand_id: str
    channel_id: str
    platform: str
    subject_type: str
    subject_id: str | None
    operation: str
    connection_id: str
    credential_revision: int
    provider: str
    route: str
    config_digest: str
    connection_digest: str
    credential_ref: Mapping[str, str] = field(repr=False)

    def __post_init__(self):
        object.__setattr__(self, "credential_ref", freeze(self.credential_ref))


@dataclass(frozen=True)
class CapabilityResult:
    status: str
    reason_codes: tuple[str, ...] = ()
    evidence_timestamp: datetime | None = None

    def __post_init__(self):
        object.__setattr__(self, "reason_codes", tuple(self.reason_codes))


@dataclass(frozen=True)
class MigrationProposal:
    source_digest: str
    proposed_bytes: bytes = field(repr=False)
    unresolved_fields: tuple[str, ...]
    source_path: Path | None = None
    source_identity: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, "source_identity", freeze(self.source_identity))
        object.__setattr__(self, "proposed_bytes", bytes(self.proposed_bytes))
        object.__setattr__(self, "unresolved_fields", tuple(self.unresolved_fields))


@dataclass(frozen=True)
class ActivationProposal:
    expected_binding_digest: str | None
    expected_generation: int
    candidate_reference: Path
    rollback_reference: Path | None
    binding_path: Path | None = None
    before_config_digest: str = ""
    after_config_digest: str = ""
    engine_version: str = ""
    engine_source_digest: str = ""
    workspace_id: str = ""
    idle_reference: str = ""
    approval_reference: str = ""
    recovery_reference: str = ""
    reader_versions: tuple[int, ...] = (2,)
    identities: tuple = ()
    state_reference: Path | None = None
    candidate_reader_versions: tuple[int, ...] = (2,)

    def __post_init__(self):
        object.__setattr__(self, "candidate_reader_versions", tuple(self.candidate_reader_versions))
        object.__setattr__(self, "reader_versions", tuple(self.reader_versions))
        object.__setattr__(self, "identities", freeze(self.identities))
