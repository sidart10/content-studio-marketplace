---
name: research-creator-content
description: Track recent public creator content across YouTube, X, Instagram, TikTok, LinkedIn, Threads, Reddit, Hacker News, and GitHub; maintain an incremental 30-day evidence ledger; enrich selected YouTube videos with free public captions; and produce recurring recommendations for what the creator should make next. Use when the creator asks what similar creators are posting, wants fresh video ideas before committing a project, requests competitor research, updates the creator watchlist, or runs a scheduled creator-content pulse. Also owns the idea bank (`tools.research.ideas.idea_bank`); use it when the creator shares a viewer comment or question worth a video, wants to save an idea, or asks what ideas are in the bank. Do not use for same-week Short topic cards (research-short-topics) or for researching the angle of a committed video (research-video-angle). Do not copy scripts, guess cross-platform identities, download competitor media, or enable recurring paid enrichment without explicit monthly cost consent.
---

# Research Creator Content

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Build an evidence trail from public creator activity, then turn it into differentiated opportunities for the creator's channel. This is an idea-discovery workflow, not a factual-source substitute or a copying engine.

## Defaults

- Use a rolling 30-day window unless the creator names another period.
- Start with `assets/creator-watchlist.json`. Resolve a different watchlist when the request names one.
- Read `assets/creator-routine.json` for cadence, retention, storage, and cost defaults.
- Track YouTube for every verified YouTube handle. Track another platform as a creator identity only when its profile URL or handle is verified; otherwise retain the item as `observed_in_source_only` discovery evidence and never merge it into the creator identity.
- Use the local rolling ledger as the machine source of truth and the configured Google Sheet as the human review surface. The Sheet is a synchronized view, not an independent competing database.
- In interactive mode, keep results in the conversation unless the creator explicitly asks to save them. In scheduled mode, update only the configured canonical pulse file and local rolling state. Never write into `<projects>/` without approval.
- Treat raw platform counts as observations and any outlier, velocity, theme, or opportunity score as derived analysis.
- **Ideas live in the idea bank** (`<banks>/idea-bank/`, written only by `tools.research.ideas.idea_bank`; contract in its README and `../../references/bank-contract.md`). The creator ledger holds creator evidence; every idea, from research, an audience comment, a launch or the creator, goes to the idea bank. Saving an idea there is not saving a project, so it is allowed in interactive mode. When the creator shares a viewer comment or question, log it with `add --source comment --words "<exact words>"` (or `ask <idea>` when an idea already covers it), and show him where it landed.

## Modes

| Mode | Purpose | Paid providers |
|---|---|---|
| `baseline` | Resolve the approved watchlist and build the first 30-day ledger | Off by default |
| `incremental` | Fetch only the current window, deduplicate records, and report new or changed content | Configured research transport within monthly cap; other paid providers off |
| `weekly-pulse` | Run incremental collection, enrich up to five selected videos with free captions, and update the decision surfaces | Paid fallback only when separately authorized |
| `watchlist-audit` | Verify handles, relevance, cadence, and missing Instagram, TikTok, X and LinkedIn identities | Configured channel-link lookups within monthly cap |

## Ideas run (Monday and Thursday)

The one scheduled research routine: `references/ideas-run.md` (scheduled task `ideas-run`). It applies the creator's picks from Studio's Ideas tab (<studio-url>), collects with `python3 -m tools.research.ideas.ideas_run collect`, scouts with `last30days` on free sources, writes 5 to 10 format-tagged ideas (`long-form`, `short`, `tutorial`, `x-post`, `linkedin-post`) into the idea bank, and refreshes the page. Interactive requests still follow the workflow below.

## Workflow

1. Read `references/provider-routing.md`, `references/record-schema.md`, `references/routine-contract.md`, the routine configuration, and the watchlist.
2. Select a mode. Confirm the requested period, platforms, creator set, output destination, and whether paid enrichment is enabled. Report unresolved handles as coverage gaps rather than guessing.
3. For broad current-topic discovery, compose `last30days` when available. Use it as a manual scout, not as the persistent tracking ledger.
4. Resolve YouTube channels exactly and gather the complete recent public upload window with `tools.research.creators.collect_youtube_metadata`. In `auto` mode it uses the YouTube Data API when `YOUTUBE_API_KEY` is present and the free public `yt-dlp` route otherwise. Preserve channel IDs, raw video IDs, URLs, publish times, titles, descriptions, durations, thumbnails, tags, and public counts. Use `yt-competitive-analysis` only as a derived outlier view, and do not call its custom multiplier a YouTube metric.
5. Collect the other platforms using the configured collection transport (direct/public feeds by default, or an optional transport adapter if configured within the workspace's monthly cap). In `watchlist-audit`, run `tools.research.creators.resolve_creator_handles`: it reads only the links a creator lists on their verified YouTube channel, reports first, and `--apply` writes `linked_from_youtube_channel` identities. Ambiguous or conflicting links stay unresolved until the creator picks. In `incremental` and `weekly-pulse`, run the configured collector (`--estimate` first shows calls and cost) for Instagram reels, TikToks, X posts and LinkedIn posts from verified identities, store raw 30-day platform data in git-ignored `.state/`, and respect the workspace monthly budget cap. A budget stop keeps the partial run and says so.
6. Rank candidates using age-normalized, clearly labeled derived analysis. Separate Shorts from long-form using current YouTube rules; do not assume every video over 60 seconds is long-form.
7. Select 5-10 informative videos for transcript enrichment in a normal weekly run, or up to 25 when the creator explicitly requests a deeper batch. Prefer long-form or otherwise substantial explanations, tier-one audience fit, repeated topics, recent outliers, and evidence value; do not select by raw view count alone. A 30-50 video metadata set does not imply 30-50 useful transcripts.
8. Run `tools.research.creators.collect_youtube_transcripts` first. It requests public creator-provided or automatic captions through `yt-dlp`, writes only temporary caption files, never downloads the full video, and records a zero-dollar provider cost. Keep unavailable captions explicit. Then run `python3 -m tools.research.creators.manage_editorial_system sync-transcripts` so every available transcript has its own retained source record and the durable index survives later refreshes.
9. Use a paid Apify YouTube transcript Actor only as an explicitly authorized fallback. It must expose both `maxTotalChargeUsd <= 1` and `maxItems <= 10`; otherwise stop. Do not use audio download or speech-to-text as a fallback.
10. Use `last30days` for the recurring cross-platform scout. Import its raw Markdown with `tools.research.ideas.import_last30days_markdown`, keep platform-native URLs and public observations, and label unverified voices as discovery identities. Paid platform-specific scrapers remain optional and off.
11. Normalize records using `references/record-schema.md`. Keep unavailable transcripts explicit rather than treating them as empty text.
12. Read `references/editorial-system-schema.md`. Review selected transcripts into structured insight cards; derive hook patterns at the archetype level; and connect every proposed idea to exact insight, hook, content-key, and source-URL references. Do not create a permanent raw-transcript archive or copy distinctive wording.
13. Compile the insight cards, hook bank, and idea ledger with `python3 -m tools.research.creators.manage_editorial_system compile`. Only reviewed evidence makes an idea evidence-ready; only an evidence-ready idea may become `make_now` or cross the project approval gate.
14. Score and export with `python3 -m tools.research.creators.build_creator_intelligence --editorial-system <compiled-export>`. Velocity, format baselines, outlier multipliers, engagement rates, and opportunity scores are derived analysis. Keep the observed source score from `last30days` separate from the YouTube opportunity score.
15. Ingest the collector output with `tools.research.creators.manage_creator_ledger`. Reuse the collector's stable run ID so retries are idempotent. Report new, changed, unchanged, failed, and pruned counts.
16. Synthesize repeated audience problems, promises, mechanisms, hook archetypes, formats, proof styles, topic clusters, and meaningful changes from the previous successful run. Distinguish observed evidence from inference.
17. Recommend 5-10 original opportunities. Check `python3 -m tools.research.ideas.idea_bank find "<the idea>" --semantic` first (`add` also lists the 3 closest ideas by meaning, about 15 s per call; when adding several in a row, run `find --semantic` once per idea first and pass `--no-similar` to each `add`): add evidence or an ask to an existing idea rather than a duplicate; log each new one with `python3 -m tools.research.ideas.idea_bank add --source research` and its sources with `evidence`, then `python3 -m tools.research.ideas.idea_bank catalog`. Each must state the audience tension, a different mechanism or proof from the source material, why now, category, supporting insights, copying risk, and `make-now / watch / avoid` disposition.
18. Refresh the configured Google Sheet tabs, including `Transcript Insights`, `Hook Bank` (outside creators' hooks for the Sheet; the live hook bank that writers read is `tools.writing.scripts.hook_bank`), and `Ideas`, from the complete export after successful collection and scoring. Update complete table ranges and the `Runs` record in one coherent sync; do not treat a partial sheet write as a successful run.
19. When the creator approves an idea, record it with `python3 -m tools.research.ideas.idea_bank decide <idea> --verdict make --sid-said "<his words>"`. If the research ledger is available, also run `python3 -m tools.research.creators.manage_editorial_system approve-idea`. Pass that handoff to `new-video-project`; do not retype or silently reinterpret the evidence.
20. Hand owned-channel post-publish analytics to `measure-video-performance`. This research skill may surface due checkpoints but does not create Performance Checkpoints or Editorial Learnings.
21. When the creator ledger is in use, record accepted script feedback, table reads, script locks, and final-spoken comparisons with `python3 -m tools.research.creators.manage_editorial_system record-script-decision`; otherwise they live in the script packet and the project's `memory.md` (`write-video-script`). Script feedback may support a proposed learning, but `measure-video-performance` owns performance-derived learning proposals and the creator owns every approval.
22. Generate `connection-readiness.json` with `tools.research.creators.check_connection_readiness`. After the complete Sheet write, save `sheet-sync-receipt.json` and run `tools.research.creators.verify_content_system`; stale exports, mismatched tab digests, inactive required schedules, or missing required connections block a success claim.
23. For a weekly pulse, update the single configured pulse file in place. Preserve long-term derived learnings, but remove or refresh expired raw platform snapshots according to the retention contract.

## Edit-style studies

For one reference video ("study this reel's editing"), use `study-reference-video` instead. When the creator asks how a creator edits (not what they talk about), run a creator study in `<banks>/research/creator-studies/<yyyy-mm>-<slug>/` (`raw/` git-ignored):
1. Find every channel, including Instagram (often the creator's home; YouTube may be a delayed or partial mirror). List all uploads.
2. Transcribe Shorts with `python3 -m tools.research.creators.collect_shorts_corpus --channel <slug>=<handle> --per 500 --sleep 2 --out-root <study>/raw` (local whisper; YouTube rate-limits caption pulls on big runs).
3. Download the videos and run `tools.research.references.edit_forensics` extract, embed (`--gemma` for shot keyframes), motion, ocr, cluster; name the clusters by eye from their contact sheets with `label`, then `report --meta <metadata jsonl>`.
4. Look at contact sheets yourself before trusting any number; label tool attributions as guesses unless the creator states them.

## Output Contract

Return:

1. Coverage: period, creators requested, handles verified, missing platforms, and sources used.
2. Recent activity: compact table with creator, platform, date, title or caption, format, URL, raw public metrics, and transcript status.
3. Patterns and outliers: observations first, derived interpretation second.
4. Transcript insights: reviewed insight cards only; include category, evidence state, and video URL.
5. Hook bank: reusable archetypes and patterns with source links and copying risk, never source wording.
6. White-space opportunities: 5-10 differentiated ideas with exact insight and hook references plus a clear `make_now / watch / avoid` recommendation.
7. Caveats: data gaps, unavailable captions, platform-policy limits, any unspent or incurred Apify cost, and the collection run cost against the workspace monthly cap.
8. Next decision: the three strongest evidence-ready ideas, what evidence would change the recommendation, and which idea should enter angle research.
9. Readiness: export age, Sheet receipt match, required connection states, active schedule states, and any owned-channel analytics checkpoints due.

## Boundaries

- Never copy a competitor's script, thumbnail, title, or distinctive creative treatment.
- Never download full competitor videos for idea research, bypass access controls, scrape private content, or collect personal contact data. Exception, the creator's call on 2026-10-18: when he asks how a creator edits, download their public videos and measure the edit frame by frame with `tools.research.references.edit_forensics` (local only: cuts, frames, CLIP and EmbeddingGemma vectors, camera moves, OCR text boxes, frame clusters). Keep the media git-ignored, out of the footage bank, and never use it as an asset.
- Competitor statements are not factual sources. Verify material claims independently before they enter a video angle or script.
- Refresh or delete stored YouTube API data within the applicable policy window; do not build a permanent shadow archive of raw platform data.
- Do not enable a recurring paid schedule without an approved monthly budget. The installed hard ceiling remains $1 per Actor run, but the routine's paid enrichment switch defaults to off.
- Do not create a scheduler inside the plugin. Use the workspace's supported recurring-agent primitive and the prompt in `references/routine-contract.md` after authentication and cost approval.
