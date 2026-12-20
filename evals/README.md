# Content Studio Marketplace Evals

Portable, GNU AGPLv3 (`AGPL-3.0-only`) evaluation suites for verifying the flagship
`content-studio` plugin (52 skills, 7 specialist agents), its `cs` CLI wheel, canonical
Wave 1 production engines, both self-hostable Cloudflare companion repositories, and
optional read-only live provider checks.

Every default run is **100% offline, $0 spend, zero network posts, and zero
private data**. Live checks (`--live-readonly` and `--live-routing`) are
strictly opt-in and enforce explicit safety boundaries.

## Suite Overview

| Suite | Path | Runs Offline? | What It Verifies |
| --- | --- | --- | --- |
| **Structure & AST Closure** | `evals/structure/test_marketplace_structure.py` | Yes (stdlib only) | Single flagship `content-studio` plugin with 52 Wave 1 skills (49 canonical + 3 public onboarding) and 7 agents; all harness manifests, root adapters, and `.version-bump.json` stay in lockstep; pure-stdlib AST import-closure check against exported `tools/` and `pyproject.toml`; verbatim `AGPL-3.0-only` `LICENSE` / `LICENSE.md` + `THIRD_PARTY_NOTICES.md` + OpenMontage notice; zero vendored GSAP, Remotion, HeyGen/Pixabay MP3s, or retired board references; honest BYOK README and zero no-key claims; polyglot SessionStart hooks silent outside a workspace and active inside one; zero personal/credential/machine-path/private-slug literals; eval contract integrity. |
| **Routing** | `evals/routing/run_routing.py` + `cases.json` | Yes (offline validator) / Opt-in live (`--live-agent`) | Offline: 100% coverage of all 52 Wave 1 skills (`>= 2` cases per skill, `plugin: "content-studio"`), zero Wave 2 / private-only / retired skills, valid `must_not_route_to` negatives, privacy scan, and frontmatter signal quality. Live (`--live-agent`): blinded fresh-agent routing accuracy from skill names and descriptions alone, with dated JSON receipts. |
| **Contracts** | `evals/contracts/test_safety_and_review.py` | Yes | Safety gates (`cs publish` defaults to dry-run without `--confirm-publish`; paid AI commands default to dry-run without `--yes`; `cs gen` honors `require_live_test: false` in fresh workspaces and refuses unapproved spend with exit code `3` / `spend_gate_refused`; `.env` `0600` secret redaction across `doctor`, `keys list`, and `status`; `allow_abbrev=False` rejects `--c` / `--y` with exit code `2`; `cs publish check` fails when inputs are missing; idempotent release ledger) plus local Review Page, Crate, and live loopback HTTP tests for `script_review`, `cut_player`, and `beat_review` (`GET /`, `GET /data`, CSRF `403`/`415`, path containment, stale `409`, and `GET /video` `206` Range). |
| **Clean-Wheel E2E** | `evals/e2e/test_clean_wheel_pipeline.py` | Yes (uses local `uv`/Python, Node 22+ HyperFrames, FFmpeg, optional Chrome & `whisper-cli`) | Stranger test: builds a fresh wheel from `pyproject.toml`, installs it into an isolated temp venv (asserting the source checkout is never on `sys.path`), runs with `cwd` in an unrelated temp directory and `CONTENT_STUDIO_WORKSPACE` pointing at a fresh `creator.json` folder. Verifies `cs setup` / `cs init`, `cs doctor`, `cs project new`, `tools.pipeline.{phase,validate_episode}`, `tools.workspace.graph`, `tools.generation.generate` (`menu`, `quote`, `require_live_test: false`, spend-gate exit 3), `tools.writing.{scripts.validate_short_script,posts.validate_post,posts.render_explainer,posts.quadrant_build,posts.render_story,clean_text,check_text}`, `tools.motion.mmg` + runtime GSAP resolution + real `npx hyperframes` render, `tools.editing.{editorial,vertical}`, `tools.audio.catalog.sound_bank`, FFmpeg `-14 +/- 2.0 LUFS` + vertical `1080x1920` Short + PNG contact sheet + optional `whisper-cli`, `tools.thumbnails.checks.check_thumbnail` (native macOS Apple Vision + simulated non-macOS `skipped_platform_unsupported`), `tools.posting` dry-run + `check_same_video` + `releases.yaml`, `tools.planning.calendar.{content_calendar,month_plan}`, `tools.review` HTTP servers, and `tools.assets.crate.app`. |
| **Companions** | `evals/companions/test_companion_builds.py` | Local toolchain (`npm`, `node`, `wrangler`) | Builds and tests the two self-hostable Cloudflare companion repos only (`content-studio-cloudflare` — asserting `ENABLE_AGENTS_BOARD` is disabled in exported `wrangler.jsonc` and Vitest confirms the `Agents` tab stays hidden when unset, plus `typecheck`, `build`, `npm test`, and `wrangler deploy --dry-run`; `comment-to-dm-cloudflare` — `typecheck`, Vitest, and `wrangler deploy --dry-run`). |
| **Live Read-Only Smoke** | `evals/live/smoke_readonly.py` | **Opt-in only (`--live-readonly`)** | Strictly read-only, $0 spend, zero writes/posts check of configured credentials across Social, AI/Research, and Companions (`studio`, `comment-dm`). Unconfigured providers skip cleanly; all secret substrings are redacted from outputs and receipts. |

### Reference Contract Datasets

- `evals/contracts/workflow-cases.json` — 12 closed-evidence cross-stage editorial workflow exercises.
- `evals/contracts/error-taxonomy.json` — 28 observed failure modes (`F01`–`F28`) linked to their owning evaluators under `plugins/content-studio/`.
- `evals/contracts/human-rubrics.json` — Binary human-only review rubrics (`motion-proof`, `thumbnail`, `presenter-avatar`, `integration-pass`, `rough-cut`, `script`).

## Commands

Run from the root of an exported Content Studio marketplace repository:

### Unified Runner

```bash
# Quick CI gate (structure + AST closure + routing + safety/review contracts; skips wheel build)
python3 evals/run_all.py --fast

# Full local release gate (includes clean-wheel E2E)
python3 evals/run_all.py

# Save a dated JSON receipt
python3 evals/run_all.py --json --out eval-receipt.json

# Include real builds for both self-hostable Cloudflare companion repositories
python3 evals/run_all.py --with-companions \
  --studio-dir ../content-studio-cloudflare \
  --comment-dm-dir ../comment-to-dm-cloudflare

# Opt-in strictly read-only live credential check ($0 spend, zero posts)
python3 evals/run_all.py --fast --live-readonly --workspace /path/to/your-workspace

# Opt-in blinded fresh-agent routing evaluation (claude, agy, codex, or grok)
python3 evals/run_all.py --fast --live-routing claude --routing-sample 25
```

### Individual Suites

```bash
# 1. Marketplace structure, AST closure, manifests, hooks, honesty, and privacy checks
python3 -m unittest evals/structure/test_marketplace_structure.py -v

# 2. Offline routing dataset coverage and frontmatter sanity (all 52 Wave 1 skills)
python3 evals/routing/run_routing.py

# 2b. Opt-in blinded fresh-agent routing evaluation
python3 evals/routing/run_routing.py --live-agent claude --sample 25

# 3. Safety gates, secret redaction, Crate, and loopback review server HTTP contracts
python3 -m unittest evals/contracts/test_safety_and_review.py -v

# 4. Clean-wheel stranger E2E pipeline across Wave 1 canonical engines
python3 -m unittest evals/e2e/test_clean_wheel_pipeline.py -v

# 5. Companion repository builds (skips cleanly with hints if no dirs are supplied)
python3 evals/companions/test_companion_builds.py \
  --studio-dir ../content-studio-cloudflare \
  --comment-dm-dir ../comment-to-dm-cloudflare

# 6. Opt-in strictly read-only live provider smoke check
python3 evals/live/smoke_readonly.py --live-readonly --workspace /path/to/your-workspace
```

## Offline vs. Live Boundary

- **Offline suites (`structure`, `routing`, `contracts`, `e2e`)** never contact external social or AI APIs, never publish content, and never incur API charges.
- **Live read-only smoke (`smoke_readonly.py`)** refuses to run unless `--live-readonly` is passed explicitly. It only executes read-only identity, model-list, quota, or status endpoints (`$0.00` estimated spend), skips any unconfigured provider as `skipped_unconfigured`, and redacts all loaded credential values before emitting stdout or JSON receipts.
- **Live routing (`run_routing.py --live-agent`)** runs in an empty temporary working directory with zero repository context, providing only installed skill names and descriptions so routing scores stay blinded.
