# Provider routing

Use the cheapest authoritative surface for each job and enrich only the records that matter.

| Need | Preferred route | Guardrail |
|---|---|---|
| Current cross-web topic discovery | `last30days` | Manual scouting only; do not treat coverage as exhaustive |
| YouTube channel resolution | `python3 -m tools.research.creators.collect_youtube_metadata --provider auto` | Use Data API `forHandle` when keyed; otherwise require an exact case-insensitive `yt-dlp` handle resolution |
| YouTube uploads and public metadata | Data API uploads playlist, with `yt-dlp` as the free fallback | Preserve the complete window, raw metrics, provider, and retrieval time |
| Existing competitive scan | `yt-competitive-analysis` | Use raw records; label its 2x multiplier as internal derived analysis or omit it |
| Selected YouTube transcripts | `tools.research.creators.collect_youtube_transcripts` via public `yt-dlp` captions | At most 10; default five; caption files are temporary; never download full video |
| Cross-platform topic and creator discovery | `last30days`, then `tools.research.ideas.import_last30days_markdown` | Keep observed voices separate from verified identities; preserve source URLs and retrieval run |
| Optional paid transcript fallback | Apify `apihq/youtube-transcript-scraper` | Disabled by default; at most 10 items and $1 total charge per run; no audio fallback |
| Optional paid Instagram tracking | Apify `apify/instagram-post-scraper` | Disabled by default; verified handles, date window, no media download, $1 cap |
| Cross-platform identities (Instagram, TikTok, X, LinkedIn, Threads) | `tools.research.creators.resolve_creator_handles` (configured transport, the channel's own links list) | Only links the creator lists on their verified YouTube channel; ambiguous or conflicting links stay unresolved for the creator; about $0.001 per creator |
| Recent Instagram reels, TikToks, X posts, LinkedIn posts | Configured cross-platform collector (optional adapter) | Verified identities only; replies and reposts dropped; no media or comment authors stored; capped by the workspace monthly budget config |
| Incremental state, deduplication, and retention | `tools.research.creators.manage_creator_ledger` | Local-only; no provider calls or credentials |
| Review and editorial decisions | Native Google Sheet named in `assets/creator-routine.json` | Sheet mirrors the export; local ledger remains canonical |

## Failure behavior

- If `yt-dlp` captions are unavailable, record the exact missing state and continue metadata-only.
- If Apify is unauthenticated, return the free metadata/caption result and name the skipped paid fallback.
- If `maxTotalChargeUsd` or `maxItems` cannot be set, do not call the Actor.
- If a transcript is unavailable, record `unavailable`, `disabled`, `not_found`, or `provider_error`; never fabricate or silently substitute a summary.
- If a creator identity is ambiguous across platforms, leave that platform unresolved.
- If a platform blocks access or changes its output schema, stop that arm and preserve partial results from other providers.
- If recurring paid enrichment is disabled in `assets/creator-routine.json`, skip Apify even when it is authenticated.

## Cost accounting

Metered API calls go through the configured transport client, which refuses a call that would pass the monthly cap and logs every call to `.state/research/spend.jsonl`. Routed calls exclude the creator's own ScrapeCreators and Apify keys so they never spend those credits. Pass the collector's `cost_usd` to the ledger ingest as `--cost-usd` with `--monthly-budget-usd <cap>` (from the workspace monthly budget config). Check spend with the configured budget/cost report (`tools.analytics.video_costs`).


Report the configured cap, number of Actor calls, selected item count, and actual charge when the provider returns it. A $1 ceiling is a safety maximum, not a spending target.
