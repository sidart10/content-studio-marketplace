"""Bind a selected operation to its account and compare offline evidence."""
from collections.abc import Mapping
from datetime import datetime
import re

from tools.shared.creator_context import CapabilityResult, ConfigError, ConnectionBinding, CreatorContext
from tools.workspace.creator.credentials import credential_reference


def resolve_connection(ctx: CreatorContext, operation: str) -> ConnectionBinding:
    channel = ctx.channel
    if channel is None or ctx.channel_id is None:
        raise ConfigError("channel_required", "channel_id")
    if not isinstance(operation, str) or operation not in channel["operations"]:
        raise ConfigError("operation_unconfigured", "channels.operations")
    connection_id = channel["operations"][operation]
    conn = ctx.config.data["connections"][connection_id]
    return ConnectionBinding(
        creator_id=ctx.creator_id, workspace_id=ctx.workspace_id, brand_id=ctx.brand_id,
        channel_id=ctx.channel_id, platform=channel["platform"], subject_type=channel["subject_type"],
        subject_id=channel["subject_id"], operation=operation, connection_id=connection_id,
        credential_revision=conn["credential_revision"], provider=conn["provider"], route=conn["route"],
        config_digest=ctx.config_digest, connection_digest=ctx.connection_digests[connection_id],
        credential_ref=conn["credential_ref"],
    )


def binding_scope(binding: ConnectionBinding) -> dict:
    """Public metadata required verbatim in evidence and approval records."""
    return {field: getattr(binding, field) for field in (
        "creator_id", "workspace_id", "brand_id", "channel_id", "platform", "subject_type",
        "subject_id", "operation", "connection_id", "credential_revision", "config_digest",
        "connection_digest")}


def matches_scope(binding: ConnectionBinding, record: Mapping) -> bool:
    return all(key in record and type(record[key]) is type(value) and record[key] == value
               for key, value in binding_scope(binding).items())


def _timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-5][0-9])", value):
        raise ValueError
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError
    return parsed


def check_evidence(binding: ConnectionBinding, evidence: Mapping, now: datetime) -> CapabilityResult:
    try:
        credential_reference(binding)
    except ConfigError as error:
        return CapabilityResult("unavailable", (error.code,))
    if not isinstance(now, datetime) or now.utcoffset() is None or not isinstance(evidence, Mapping):
        return CapabilityResult("unavailable", ("invalid_evidence",))
    if not evidence:
        return CapabilityResult("configured")
    if not matches_scope(binding, evidence):
        return CapabilityResult("unavailable", ("evidence_scope_mismatch",))
    if set(evidence) - (binding_scope(binding).keys() | {
            "status", "observed_at", "expires_at", "credential_expires_at"}):
        return CapabilityResult("unavailable", ("invalid_evidence",))
    status = evidence.get("status")
    if status not in ("configured", "fixture-tested", "identity-verified", "operation-verified",
                      "expired", "revoked", "unavailable"):
        return CapabilityResult("unavailable", ("invalid_evidence",))
    try:
        observed = _timestamp(evidence.get("observed_at"))
        expiries = [_timestamp(evidence[k]) for k in ("expires_at", "credential_expires_at")
                    if k in evidence]
    except (ValueError, OverflowError):
        return CapabilityResult("unavailable", ("invalid_timestamp",))
    if observed > now:
        return CapabilityResult("unavailable", ("future_evidence",))
    if status == "revoked":
        return CapabilityResult(status, ("credential_revoked",), observed)
    if any(expiry <= now for expiry in expiries):
        return CapabilityResult("expired", ("expiry_reached",), observed)
    if status in ("identity-verified", "operation-verified") and not (
            binding.subject_id and binding.subject_id.strip()):
        return CapabilityResult("unavailable", ("unknown_subject",), observed)
    return CapabilityResult(status, evidence_timestamp=observed)
