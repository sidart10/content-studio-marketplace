"""Offline posting route. The only supported transport records fixture calls in memory."""
from collections.abc import Mapping
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from tools.shared.creator_context import ConfigError, CreatorContext
from tools.workspace.creator.approvals import require_approval
from tools.workspace.creator.connections import binding_scope, check_evidence, resolve_connection
from tools.workspace.creator.state import validate_write_target


class FixtureYouTubeTransport:
    """Simulate a selected connection reporting a stable identity, then accepting bytes."""

    def __init__(self, subject_type: str, subject_id: str):
        self.observed_identity = subject_type, subject_id
        self.calls = []

    def identity(self, route):
        self.calls.append(("identity", route))
        return self.observed_identity

    def upload(self, route, content):
        self.calls.append(("upload", route))
        return "fixture-" + sha256(content).hexdigest()


def fixture_publish_binding(ctx):
    """Resolve the supported host route without reading media, credentials or evidence."""
    binding = resolve_connection(ctx, "publish")
    if ("publish" not in ctx.config.data["capabilities"]
            or (binding.platform, binding.subject_type, binding.provider) != ("youtube", "channel", "youtube")
            or binding.credential_ref["backend"] != "fixture"):
        raise ConfigError("route_unavailable", "publish")
    if not binding.subject_id or not binding.subject_id.strip():
        raise ConfigError("unknown_subject", "publish")
    return binding


def _prepare(ctx, release):
    binding = fixture_publish_binding(ctx)
    if not isinstance(release, Mapping) or set(release) - {"media", "approval", "evidence", "cost_digest"}:
        raise ConfigError("invalid_release", "release")
    evidence = check_evidence(binding, release.get("evidence"), datetime.now(timezone.utc))
    if evidence.status != "operation-verified":
        raise ConfigError("operation_unverified", "publish")
    if not isinstance(release.get("media"), (str, Path)):
        raise ConfigError("master_required", "release.media")
    media = Path(release["media"])
    if (not media.is_relative_to(ctx.workspace_root) or media.parent.parts[-2:] != ("exports", "master")
            or "--publish-master--" not in media.name or media.suffix != ".mp4"):
        raise ConfigError("master_required", "release.media")
    try:
        verify = json.loads(validate_write_target(ctx, media.with_suffix(".verify.json")).read_text("utf-8"))
        content = validate_write_target(ctx, media).read_bytes()
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise ConfigError("master_unavailable", "release.media") from None
    digest = sha256(content).hexdigest()
    if not isinstance(verify, dict) or verify.get("file") != media.name or verify.get("sha256") != digest:
        raise ConfigError("master_mismatch", "release.media")
    require_approval(ctx, binding, digest, "publish", release.get("cost_digest"), release.get("approval"))
    receipt = binding_scope(binding) | dict(status="fixture-tested", route=binding.route, artifact_digest=digest)
    return receipt, content


def prepare_post(ctx: CreatorContext, release: Mapping) -> dict:
    """Check one synthetic master and normalized offline records; perform no upload."""
    return _prepare(ctx, release)[0]


def send_fixture_youtube(ctx, release, transport):
    if type(transport) is not FixtureYouTubeTransport:
        raise ConfigError("transport_unavailable", "publish")
    receipt, content = _prepare(ctx, release)
    route = receipt["route"]
    if transport.identity(route) != (receipt["subject_type"], receipt["subject_id"]):
        raise ConfigError("identity_mismatch", "publish")
    return receipt | {"fixture_id": transport.upload(route, content)}
