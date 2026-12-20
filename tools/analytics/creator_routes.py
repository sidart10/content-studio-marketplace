"""Read-only metrics preparation and synthetic YouTube observations."""
from collections.abc import Mapping
from datetime import datetime, timezone
import re

from tools.shared.creator_context import ConfigError, CreatorContext
from tools.workspace.creator.connections import binding_scope, check_evidence, resolve_connection


def registry_path(ctx):
    return ctx.workspace_root / "2-Areas/content-creation/releases.yaml"


def fixture_metrics_binding(ctx):
    binding = resolve_connection(ctx, "metrics")
    if ("metrics" not in ctx.config.data["capabilities"]
            or (binding.platform, binding.provider, binding.subject_type) != ("youtube", "youtube", "channel")
            or binding.credential_ref["backend"] != "fixture"):
        raise ConfigError("route_unavailable", "metrics")
    if not binding.subject_id or not binding.subject_id.strip():
        raise ConfigError("unknown_subject", "metrics")
    return binding


def snapshot_path(ctx):
    """One replaceable offline report per metrics binding, including selected account."""
    from tools.workspace.creator.schema import canonical_digest
    scope = binding_scope(fixture_metrics_binding(ctx))
    return ctx.state_root / "metrics" / (canonical_digest(scope) + ".json")


def owned_row(binding, row):
    fields = ("creator_id", "workspace_id", "brand_id", "channel_id", "platform", "subject_type", "subject_id")
    return isinstance(row, Mapping) and all(row.get(key) == getattr(binding, key) for key in fields)


def prepare_metrics(ctx: CreatorContext, release_row: Mapping) -> dict:
    binding = fixture_metrics_binding(ctx)
    if not owned_row(binding, release_row):
        raise ConfigError("unresolved_owner", "release")
    rid = release_row.get("release_id")
    if not isinstance(rid, str) or not re.fullmatch(r"youtube-[A-Za-z0-9_-]{1,128}", rid):
        raise ConfigError("invalid_release", "release_id")
    evidence = check_evidence(binding, release_row.get("evidence"), datetime.now(timezone.utc))
    if evidence.status != "operation-verified":
        raise ConfigError("operation_unverified", "metrics")
    return binding_scope(binding) | dict(route=binding.route, release_id=rid, status="fixture-tested")


class FixtureMetricsTransport:
    """Simulate counts belonging to one independently declared channel."""
    def __init__(self, subject_type, subject_id, views_by_release):
        self.identity = subject_type, subject_id
        self.views = dict(views_by_release)
        self.calls = []

    def read(self, receipt):
        if self.identity != (receipt["subject_type"], receipt["subject_id"]):
            raise ConfigError("identity_mismatch", "metrics")
        rid = receipt["release_id"]
        views = self.views.get(rid)
        if type(views) is not int or views < 0:
            raise ConfigError("fixture_unavailable", "metrics")
        self.calls.append((receipt["route"], rid))
        return receipt | {"metrics": {"views": views}}
