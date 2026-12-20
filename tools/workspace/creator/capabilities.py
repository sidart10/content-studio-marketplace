"""Report effective availability for host fixtures and scoped child processes."""
from tools.analytics.creator_routes import fixture_metrics_binding
from tools.posting.shared.creator_routes import fixture_publish_binding
from tools.shared.creator_context import CapabilityResult, ConfigError, CreatorContext
from tools.workspace.creator.brand import writing_inputs
from tools.workspace.creator.execution import capability_env


def check_capability(ctx: CreatorContext, capability: str) -> CapabilityResult:
    try:
        if capability == "writing":
            writing_inputs(ctx)
            return CapabilityResult("configured", ("host_drafting_inputs",))
        if capability == "publish-fixture":
            fixture_publish_binding(ctx)
            return CapabilityResult("configured", ("fixture_only",))
        if capability == "metrics-fixture":
            fixture_metrics_binding(ctx)
            return CapabilityResult("configured", ("fixture_only",))
        capability_env(ctx, capability)
    except ConfigError as error:
        return CapabilityResult("unavailable", (error.code,))
    return CapabilityResult("available")
