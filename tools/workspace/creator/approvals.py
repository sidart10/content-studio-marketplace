"""Check normalized private policy decisions for one consequential request."""
from collections.abc import Mapping
import re

from tools.shared.creator_context import ConfigError, ConnectionBinding, CreatorContext
from tools.workspace.creator.connections import binding_scope, matches_scope, resolve_connection
from tools.workspace.creator.credentials import credential_reference

# Each entry declares mandatory additional grants. Any quoted cost also requires budget.
_REQUIREMENTS = {"publish": (), "generate-image": ("budget",), "generate-video": ("budget",),
                 "generate-music": ("budget",), "generate-voice": ("consent", "budget"),
                 "generate-avatar": ("consent", "budget")}


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def require_approval(ctx: CreatorContext, binding: ConnectionBinding, artifact_digest: str,
                     operation: str, cost_digest: str | None, approval: Mapping) -> None:
    if resolve_connection(ctx, operation) != binding or not (binding.subject_id and binding.subject_id.strip()):
        raise ConfigError("approval_target_mismatch", "binding")
    credential_reference(binding)
    if operation not in _REQUIREMENTS:
        raise ConfigError("unsupported_approval_operation", "operation")
    required = set(_REQUIREMENTS[operation])
    if cost_digest is not None:
        required.add("budget")
    if not _digest(artifact_digest) or ("budget" in required and not _digest(cost_digest)):
        raise ConfigError("invalid_approval_digest", "approval")
    policy = ctx.config.data["policy"]
    if not policy.get("approvals") or not isinstance(approval, Mapping):
        raise ConfigError("approval_required", "policy.approvals")
    fields = binding_scope(binding).keys() | {"artifact_digest", "cost_digest", "approved"} | required
    if (set(approval) != fields or not matches_scope(binding, approval) or approval["approved"] is not True
            or approval["artifact_digest"] != artifact_digest or approval["cost_digest"] != cost_digest):
        raise ConfigError("approval_mismatch", "approval")
    for kind in required:
        grant = approval[kind]
        if (not policy.get(kind) or not isinstance(grant, Mapping)
                or set(grant) != binding_scope(binding).keys() | {
                    "artifact_digest", "cost_digest", "kind", "record_ref", "granted"}
                or not matches_scope(binding, grant) or grant["artifact_digest"] != artifact_digest
                or grant["cost_digest"] != cost_digest or grant["kind"] != kind
                or grant["granted"] is not True or grant["record_ref"] != policy[kind]):
            raise ConfigError("grant_required", "policy." + kind)
