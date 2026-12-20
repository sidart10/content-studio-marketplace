# Creator research routine contract

The routine separates expiring platform observations from durable editorial judgment.

## Operating loop

1. **Collect:** run `python3 -m tools.research.creators.collect_youtube_metadata --provider auto` for the rolling 30-day YouTube window of approved handles. Use the Data API when keyed and the free `yt-dlp` fallback otherwise.
2. **Normalize:** map provider output to `record-schema.md`; retain raw counts, timestamps, source, run ID, and explicit missing states.
3. **Ingest:** call `python3 -m tools.research.creators.manage_creator_ledger ingest`. Stable run IDs make retries safe. The command reports new, changed, unchanged, and failed records.
4. **Enrich:** select 5-10 weekly YouTube videos based on relevance, novelty, substance, and evidence value. Run `tools.research.creators.collect_youtube_transcripts`; it uses public captions and costs $0. Then sync available transcripts into the retained registry with `python3 -m tools.research.creators.manage_editorial_system sync-transcripts`. Never download the videos or enrich everything automatically.
5. **Scout:** run the configured `last30days` topic plan across X, TikTok, Instagram, LinkedIn, Threads, Reddit, Hacker News, GitHub, and YouTube. Import the raw brief with `tools.research.ideas.import_last30days_markdown`. Discovery voices remain observed-only until identity verification.
6. **Score:** run `tools.research.creators.build_creator_intelligence` to calculate clearly labeled YouTube velocity, format baselines, outlier, engagement, and opportunity scores and to merge cross-platform discovery rows.
7. **Review:** turn selected transcripts into evidence cards, then derive abstract hook patterns. Record claims that still need independent verification.
8. **Compile:** run `python3 -m tools.research.creators.manage_editorial_system compile` to validate transcript, insight, hook, and idea cross-references. Ideas without reviewed evidence cannot be `make_now`.
9. **Compare:** use ledger events to identify what changed since the previous successful run. Do not present a full 30-day reread as new insight.
10. **Decide:** update one canonical pulse with `make_now`, `watch`, and `avoid` recommendations. Each recommendation links to exact insight and hook IDs and says how the creator's proof or mechanism would differ.
11. **Sync:** replace the configured Sheet review ranges with the complete successful export, including `Transcript Insights` and `Hook Bank`, extend each native table to the final used rectangle, and append the run. Never leave the Sheet claiming freshness after a partial write.
12. **Approve:** after the creator selects an evidence-ready idea, create the deterministic handoff with `python3 -m tools.research.creators.manage_editorial_system approve-idea`. The handoff becomes the input to `new-video-project`.
13. **Measure:** after publishing the creator's own video, collect read-only YouTube Analytics at 24 hours, 7 days, and 28 days. Normalize each checkpoint with `tools.research.collect_owned_youtube_analytics`, then validate and store it with `python3 -m tools.research.creators.manage_editorial_system record-performance`. The record must cite the exact project, locked-script hash, hook, category, provider, and retention curve.
14. **Learn:** record the creator feedback, table reads, script locks, and final-spoken comparisons with `record-script-decision`. Convert performance or repeated feedback into a `record-learning` proposal. Only `approve-learning --approved-by the creator` may approve it; never auto-edit a skill from analytics.
15. **Verify:** after rebuilding the complete creator-intelligence export and updating the Sheet, save a Sheet receipt with the same export time, tab row counts, and SHA-256 digests. Run `tools.research.creators.verify_content_system`; failed freshness, receipt, schedule, or required-connection checks block a claim that the system is current.
16. **Prune:** run the ledger prune command after ingestion. Raw records, run events, provider snapshots, and raw transcript text expire after the configured retention period; durable insight, script-decision, performance, and editorial-learning records remain.

Before every paid Actor call, sum the current calendar month's recorded cost, calculate the remaining approved budget, and set the Actor charge limit to the smaller of the remaining budget and the configured per-run cap. Do not launch when the remainder is zero or when the provider cannot verify the cap. After the call, ingest the provider-reported cost with both `--cap-usd` and `--monthly-budget-usd`; the ledger rejects uncapped or over-budget paid observations.

## State files

The local state directory contains:

- `current.json`: latest normalized record for each platform content ID inside the active window.
- `events.jsonl`: new and changed content observations inside the retention window.
- `runs.jsonl`: coverage, provider, item counts, failures, and cost for each idempotent run.
- `transcripts/`: one retained raw-caption record per available video plus a metadata-only durable index.
- `transcript-insights.json`: reviewed and pending evidence cards.
- `hook-bank.json`: reusable hook patterns with exact evidence references.
- `ideas.json`: organized recommendations and approval state.
- `handoffs/`: approved idea packets consumed by video projects.
- `script-decisions.json`: accepted, rejected, and observed the creator script feedback tied to the exact script hash.
- `channel-performance.json`: owned-channel 24-hour, 7-day, 28-day, and manual analytics checkpoints.
- `editorial-learnings.json`: proposed and explicitly approved evidence-linked improvements.
- `connection-readiness.json`: evidence-backed required and optional connection states.
- `sheet-sync-receipt.json`: exact export time, row counts, and digests written to the review Sheet.

No credentials, cookies, downloaded media, or full competitor video files belong in state.

## Canonical weekly pulse

Update the configured date-prefixed creator-content pulse in place. Include:

1. freshness and coverage;
2. new content since the previous successful run;
3. significant topic, mechanism, hook, and format changes;
4. selected transcript evidence;
5. three `make-now` recommendations;
6. `watch` and `avoid` lists;
7. unresolved data gaps;
8. provider calls, actual cost, and remaining monthly budget.

## Scheduled-agent prompts

The ideas run (Monday and Thursday at 07:30) is active as the scheduled task `ideas-run`; its full prompt is `ideas-run.md`. The prompts below remain ready but are not scheduled.

Use these prompts with the workspace's supported recurring-agent scheduler. The default path is free and does not require Apify. The current configuration has `paid_enrichment.enabled: false`; paid fallback requires a separate explicit budget decision.

Metadata refresh, Monday and Thursday at 07:00:

> Use `$research-creator-content` in `incremental` mode. Read the installed watchlist and routine configuration. Run the rolling 30-day YouTube collector in `auto` provider mode, ingest with one stable run ID, prune expired observations, rebuild the intelligence export, and sync the configured Google Sheet only after the run succeeds. Do not run paid enrichment. Report creators resolved, records received/new/changed/unchanged, failures, table row counts, and cost.

Cross-platform discovery, Monday at 07:15:

> Use `$last30days` plus `$research-creator-content` in `last30days-scout` mode for Claude Code, AI agents, AI automation, and creator workflows. Use the verified discovery targets in the watchlist, search X, YouTube, TikTok, Instagram, LinkedIn, Threads, Reddit, Hacker News, and GitHub, save the raw artifact, import unique findings as observed-only discovery rows, rebuild the intelligence export, and sync the Content tab. Never promote a discovered voice into the verified creator roster without exact identity resolution. Do not use paid providers.

Strategy pulse, Monday at 08:00:

> Use `$research-creator-content` in `weekly-pulse` mode. Read the latest successful metadata and cross-platform runs. Select 5-10 substantial, relevant YouTube videos and fetch free public captions with `yt-dlp`; do not download full videos. Sync the retained transcript registry, review evidence cards, derive non-copying hook patterns, compile cross-referenced ideas, and rebuild the complete intelligence export. Update Transcript Queue, Transcript Insights, Hook Bank, Ideas, and the configured canonical pulse with three evidence-ready recommendations plus watch and avoid decisions. Explain how the creator's mechanism or proof will differ. Report actual cost and do not approve an idea, create a project, publish, or send anything.

Watchlist audit, first Monday monthly at 09:00:

> Use `$research-creator-content` in `watchlist-audit` mode. Verify every active YouTube handle against its channel ID, review tier and audience fit, inspect missing X/Instagram/TikTok/LinkedIn/Threads identities, and resolve a platform identity only from an exact profile or authored-source match. Update the creator roster and Creators tab, list unresolved gaps, and make no paid calls.

Create the recurring tasks through the workspace scheduler, not `crontab`, plugin heartbeat files, or a long-running daemon. If the scheduler is unavailable in the current environment, leave the routine statuses as `ready_for_scheduler` and report that activation is pending; do not simulate activation.

Owned-channel analytics checkpoints are event-relative, but there are no per-post scheduler tasks (the creator, 2026-10-18: "Why are we setting up a check for individual posts? That's not healthy."). The daily post check runs `python3 -m tools.analytics.checkpoints.checkpoints_due --run`, which records every 24h, 7d and 28d window that is due. Each recorded checkpoint collects read-only analytics, records the checkpoint, recompiles the export, syncs the performance and learning review tabs, and verifies the Sheet receipt. It must never request the monetary analytics scope or modify a published video.

## Failure policy

- Metadata failure: keep the previous current state, record the failed run, and do not claim freshness.
- Partial creator failure: preserve successful creators and list missing handles in coverage.
- Free-caption failure: keep the explicit caption status, finish metadata-only, and continue the run.
- Apify auth or cap failure: finish with free providers and skip paid fallback.
- Google Sheet sync failure: keep the local ledger/export as canonical, mark the review surface stale, and report the exact failed range.
- Empty delta: say that no meaningful change was observed; do not manufacture ideas merely to fill the report.
- Schema drift: retain the raw provider error, stop that provider arm, and do not coerce unknown fields silently.
