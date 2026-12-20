"""Redacted offline inspection of one explicit selection."""
from tools.shared.creator_context import CreatorContext
from tools.workspace.creator.capabilities import check_capability
from tools.workspace.creator.legacy import SOURCES, resolved_fields


def inspect_context(ctx: CreatorContext) -> dict:
    fields = {}
    for key, value in resolved_fields(ctx).items():
        fields[key] = {"source": SOURCES[key], "configured": value is not None,
                       "value": value if key in {"timezone", "channel_platform", "subject_type"} else None}
        if key in {"taste", "media_roots", "model_roots", "review_destinations"}:
            fields[key].update(count=len(value), configured=bool(value))
    capabilities = {}
    for capability in sorted({"writing", "context-probe", "publish-fixture", "metrics-fixture", *ctx.config.data["capabilities"]}):
        result = check_capability(ctx, capability)
        capabilities[capability] = {"status": result.status, "reason_codes": list(result.reason_codes)}
    return {"fields": fields, "capabilities": capabilities}
