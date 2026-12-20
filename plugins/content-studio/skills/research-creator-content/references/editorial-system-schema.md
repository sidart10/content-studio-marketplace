# Editorial intelligence system schema

The local ledger is canonical. The Google Sheet is a synchronized review projection.

## Raw transcript registry

`transcripts/<platform>__<content-id>.json` stores available public caption text, provenance, retrieval time, and a raw-text expiry. `transcripts/index.json` keeps durable source metadata and marks the raw file `available` or `expired`; it never embeds the full text.

## Transcript insight

Every insight must identify:

- `insight_id`, `content_key`, `analysis_status`, and `video_category`;
- audience problem, thesis, hook summary, promise, mechanism, and proof style;
- structure, examples, claims to verify, retention devices, adaptation notes, and copy risk;
- source URL and review timestamp.

Only `analysis_status: reviewed` can make an idea evidence-ready.

## Hook bank

A hook is a reusable pattern, never copied wording. It stores an archetype, abstract pattern, why it works, suitable categories, tone, source insight IDs, source content keys, copy risk, and status. Source keys must exactly match the referenced insights.

## Idea ledger

An idea records audience tension, proposed original angle, the creator's distinct mechanism or proof, why now, category, linked transcript insights, linked hook patterns, source keys and URLs, copy risk, disposition, status, and target project. The compiler derives `evidence_ready`; users do not set it manually.

Only an evidence-ready idea can be approved. Approval creates one immutable handoff packet for `new-video-project`; the handoff travels with the video project through angle research and script writing.

## Script packet

`script-packet.json` links the approved idea and reviewed insights to a category, `sid-core` voice, accepted voice-evidence decisions, an original selected hook, three approved preview variants, category proof obligations, a claim ledger, promise contract, beat map, table-read record, examples, and ending. A verified claim without a primary source URL blocks the script. Approval-stage validation requires a completed table-read.

## Script decision ledger

`script-decisions.json` stores durable creator feedback and exact script identity. Every row has a stable decision ID, `VID-` project, script SHA-256, category, decision type, source, status, evidence pointer, reason, timestamp, and an explicit `voice_signal` flag. Accepted approved-script, creator-feedback, table-read, and final-spoken-transcript records may become voice evidence; generic model preference may not.

## Owned-channel performance

`channel-performance.json` stores one record per YouTube video checkpoint (`24h`, `7d`, `28d`, or manual). Each record links the video ID to the exact project, script hash, idea, hook, category, summary metrics, retention curve, provider, retrieval window, and retrieval time. OAuth tokens and raw credentials never enter the record.

## Editorial learning ledger

`editorial-learnings.json` stores evidence-linked hypotheses about hooks, voice, categories, rubrics, or pipeline behavior. A new learning must start `proposed` and cite existing performance or script-decision IDs. Only an explicit `approve-learning --approved-by the creator` transition may mark it approved; approval still does not edit the target skill automatically.

## Projection and freshness receipt

The creator-intelligence export contains all review datasets plus a `projection_manifest` with exact row counts and SHA-256 digests. A Google Sheet sync is verified only when its receipt names the same export time and matching tab counts and digests. The readiness verifier also checks export age, dashboard counts, schedule activation, and required connection status.
