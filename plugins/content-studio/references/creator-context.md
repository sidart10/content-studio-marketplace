# Creator-mode process context

Select a validated configuration, brand and optional channel before preparing a process. Use the installed engine root. The only migrated child command is the offline context probe. The selected config must request the capability `context-probe`.

```python
from subprocess import run
from tools.workspace.creator.execution import prepare_child

argv, env = prepare_child(ctx, "context-probe", ("inspect",))
result = run(argv, env=env, cwd=ctx.engine_root, check=True, capture_output=True, text=True)
```

Pass the returned arguments and environment directly with shell execution disabled. The probe reopens the explicit configuration and verifies the binding before printing selected creator, workspace, brand and channel IDs. It accepts no additional arguments. Its fixed isolated Python invocation takes its module path from the installed engine.

`capabilities.check_capability(ctx, capability)` reports effective availability after checking the requested route, installed engine, config freshness, runtime directories, ownership and qualified filesystem. It returns a stable reason code on failure. Preparation repeats the same checks immediately before launch. `execution.build_child_env(ctx, base)` returns only HOME, TMPDIR, CREATOR_CONFIG, CREATOR_BRAND, CREATOR_CHANNEL and CREATOR_BINDING. Every value comes from the selected context. Supply existing owned directories `state_root/runtime/home` and `state_root/runtime/tmp` on a supported writer volume. Preparation does not provision either directory.

A future migrated service retains the string returned by `execution.bind_service(ctx)` when starting. For every request call `execution.verify_service(binding, caller_ctx)` before processing. A mismatch raises ConfigError. The binding covers origin, roots, creator, workspace, selected brand and channel, config digest and connection digests including credential revisions. This comparison identifies stale or mismatched selections. Caller authentication belongs to the service transport.

Hooks, shells, queues, legacy secrets launchers, embedded legacy bindings, MCP routes, provider operations and other tools are unavailable through this launcher. Existing legacy children continue to use their existing entry points and checkout_python_env(). Register each migrated command with an exact argument contract and enforcement in the child before enabling it.

## Private skill inputs

A private host that already has explicit selection inputs can construct the two skill inputs in process. Supply the user's brief and requested presenter capability separately. Call only the consumer needed for the request.

```python
from tools.shared.paths import engine_root
from tools.workspace.creator.schema import load_v2
from tools.workspace.creator.selection import load_binding, resolve_selection, select_context
from tools.workspace.creator.state import bind_launcher
from tools.workspace.creator.brand import writing_context
from tools.presenter.voice.configuration import presenter_settings

path = resolve_selection(config_path, binding_path)
ctx = select_context(load_v2(path), engine_root=engine_root(), brand_id=brand_id, channel_id=None)
if binding_path is not None:
    ctx = bind_launcher(ctx, load_binding(binding_path))

packet = writing_context(ctx, brief)  # private input to write-social-posts
settings = presenter_settings(ctx, capability)  # private input to manage-presenter-avatar
```

In creator mode, a failed selection or missing private reference ends that skill invocation. Return the safe diagnostic. Keep packets in the selected private conversation. They include private paths and editorial text. Use packet contents in drafting, retain source attribution privately and return the draft to the creator. A declared policy source is descriptive and grants no authorization. The host supplies these inputs directly. The scoped child launcher exposes no writing or presenter child command.

## Offline posting fixture

The host can call `tools.posting.shared.creator_routes.prepare_post(ctx, release)` in an engine-only checkout. Select a channel with platform and provider `youtube`, subject type `channel`, an expected stable subject ID, and an explicit `publish` operation mapped to a fixture-backend connection. Request `publish` in config capabilities. The route string identifies that fixture connection's route. The inspection inventory reports the host capability `publish-fixture` as `configured` with reason `fixture_only` for a supported selection. This declaration carries no evidence of a completed test. Live `publish` remains unavailable, and the child-process allowlist excludes both routes.

The release mapping accepts exactly these inputs.

- `media` is an absolute selected-workspace path to an MP4 directly in a project's `exports/master`, with `--publish-master--` in the name. Its adjacent `.verify.json` must identify the same filename and SHA-256. Run the existing promotion, editorial and prepublish gates upstream. Use synthetic media for this offline exercise.
- `approval` and `evidence` are normalized, trusted fixture records for the selected publish binding, using the [approval and evidence contracts](../../docs/creator-configuration.md#offline-connection-and-approval-contracts). Model operation verification and supply the current approval for the exact media digest. The host supplies the latest records at each invocation. `cost_digest` is optional and defaults to null.
- Packaging fields, covers, schedules and platform credentials have no input slot. The fixture simulates the selected account receiving media bytes only. No real publication is available.

Preparation returns the T6 binding scope plus `route`, `artifact_digest` and `status="fixture-tested"`. The personal YouTube module also supports `send_youtube(release, None, [], context=ctx, transport=fixture)` in the full checkout. Inject an exact `FixtureYouTubeTransport(observed_subject_type, observed_subject_id)` from the preparation module, initializing it with an independently supplied simulated observation. It records `("identity", route)` before `("upload", route)`. It accepts the same bytes that passed the digest check. Success adds `fixture_id` to the preparation fields, while mismatch raises `ConfigError` before upload. No return value is a live URL or release registry entry. Prepare afresh on every call. Metrics must select its own operation and cannot use this receipt as evidence.

### Offline metrics fixture

Use the v2-capable Python runtime to inspect a selection with `python -m tools.analytics.pull_post_metrics --creator-config PATH --brand BRAND --channel CHANNEL --inspect-config`. Inspection reads the config and bundled schema. It needs no registry, archive, authentication or owned state directory. A requested `metrics` capability with an explicit metrics connection, fixture credential backend, YouTube provider and platform, channel subject type and a stable subject ID exposes `metrics-fixture` as configured with reason `fixture_only`. Live metrics ingestion and the metrics child launcher remain unavailable.

A fixture host can call `prepare_metrics(ctx, release_row)`. Supply creator_id, workspace_id, brand_id, channel_id, platform, subject_type and subject_id for the release, its YouTube release_id, and normalized operation-verified metrics evidence in `evidence`. Compare every T6 binding-scope field. Posting evidence does not satisfy this check. For an observed count, construct `FixtureMetricsTransport(subject_type, subject_id, {release_id: views})`, then call `Puller(None, False, None, context=ctx, transport=transport).youtube(rows)`. Read the puller's results. Each receipt includes the scoped binding, route, release ID, fixture-tested status and synthetic views. The host supplies independently scoped observations. The standalone CLI cannot collect counts without an injected fixture.

To exercise registry ingestion, call `main(argv, transport=transport)` in that host. The private registry is `registry_path(ctx)`, derived as `2-Areas/content-creation/releases.yaml` under the selected workspace. The registry requires the workspace owner marker. Legacy rows without explicit ownership remain unresolved. The host returns scoped receipts on stdout. Optional `--out` accepts only `snapshot_path(ctx)` under the selected, owner-marked state root. The name is derived from the complete binding scope. The fixture host does not write registry rows, checkpoints, or history. Legacy scheduled workflows retain their existing launcher and defaults.
