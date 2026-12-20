# Normalized creator-content record

Keep provider output intact during collection, then map the fields needed for analysis into this schema.

```yaml
schema_version: 1
creator:
  creator_id: string | null
  display_name: string
  role: self | comparable_creator | reference_creator | discovered_voice
  relevance_tier: self | tier_1 | tier_2 | discovery
  platform: youtube | instagram | x | threads | linkedin | tiktok
  verified_handle: string
  platform_creator_id: string | null
content:
  platform_content_id: string
  canonical_url: string
  title: string | null
  caption_or_description: string | null
  published_at: ISO-8601 timestamp
  retrieved_at: ISO-8601 timestamp
  format: long_form | short | reel | post | unknown
  duration_seconds: number | null
  thumbnail_url: string | null
  tags: [string]
public_metrics:
  views: number | null
  likes: number | null
  comments: number | null
transcript:
  status: available | unavailable | disabled | not_found | not_requested | provider_error
  language: string | null
  text: string | null
  word_count: number | null
  retrieved_at: ISO-8601 timestamp | null
analysis:
  derived: true
  topics: [string]
  audience_problem: string | null
  promise: string | null
  mechanism: string | null
  hook: string | null
  proof_style: string | null
  views_per_day: number | null
  baseline_views_per_day: number | null
  outlier_multiplier: number | null
  engagement_rate: number | null
  opportunity_score: number | null
  disposition: make_now | watch | archive | discovery | null
  adaptation_notes: string | null
  notes: string | null
provenance:
  metadata_provider: string
  transcript_provider: string | null
  source_retrieved_at: ISO-8601 timestamp
  run_id: string
```

## Rules

- Preserve the canonical URL and platform ID so every observation can be inspected.
- Do not merge any two platform identities until both handles or profile URLs are independently verified.
- X, Threads, LinkedIn, TikTok, Instagram, and other discovery voices may appear in the review export before identity verification. Mark them `observed_in_source_only`; do not put them in the verified creator ledger until their profile is resolved.
- Store raw public counts, not unlabeled composites. Put velocity, outlier, theme, or opportunity calculations under `analysis` and identify them as derived.
- Keep transcript state separate from transcript text. `null` text does not mean a zero-length transcript.
- Avoid storing media files, cookies, tokens, emails, or other personal data.
- Use `platform + platform_content_id` as the stable content key. Retrieval timestamps create observations, not new content identities.
- Keep raw records and run events only for the configured retention window. Durable strategy notes must be derived summaries, not an indefinite platform-data archive.

## Google Sheet review schema

The configured Sheet is a denormalized review surface with these tabs:

- `Dashboard`: live formulas for creator, content, platform, transcript, and idea coverage plus the current editorial queue.
- `Creators`: verified identity roster, role, tier, audience, platform handles, and verification state.
- `Content`: one row per stable content key. Observed metrics, derived YouTube scores, `last30days` discovery scores, transcript state, and provenance remain separate columns.
- `Transcript Queue`: at most ten candidate videos, with priority, status, provider, word count, excerpt, and selection reason.
- `Transcript Insights`: one row per reviewed or pending analysis card, including content key, category, audience problem, thesis, promise, mechanism, proof style, adaptation notes, source URL, and review state.
- `Hook Bank`: abstract hook archetype and pattern, why it works, category fit, source insight IDs, source content keys, copy risk, and active state. Never store copied source wording as the reusable pattern.
- `Ideas`: audience tension, original angle, different mechanism or proof, why-now rationale, category, transcript insight IDs, hook IDs, evidence-ready state, copy risk, disposition, approval status, target project, and source links.
- `Script Decisions`: stable decision ID, project, exact script hash, idea, category, decision type, source, accepted/rejected/observed state, voice signal, evidence pointer, reason, and timestamp.
- `Channel Performance`: owned video, project, script hash, idea, hook, category, checkpoint, summary metrics, retention curve, source window, and retrieval provenance.
- `Editorial Learnings`: evidence-linked hypothesis, confidence, applicable categories, proposed target and change, approval state, and exact performance or script-decision IDs.
- `Runs`: idempotent run ID, provider, received/new/changed/unchanged/failure counts, and cost.
- `Config`: cadence, providers, limits, paid-enrichment switch, state directory, and Sheet ID.

Native table ranges must cover every populated row and column. Dropdown values are schema constraints, not decorative labels. A `sheet-sync-receipt.json` must match the export's projection manifest by generated time, tab row count, and SHA-256 digest before the Sheet is considered current.
