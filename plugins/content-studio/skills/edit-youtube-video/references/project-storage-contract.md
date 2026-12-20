# Project storage contract

The skill owns reusable editing behavior. The active `VID-` project owns episode inputs and outputs.

## Canonical paths

Create a path only when the first real artifact exists.

| Path | Owner | Git behavior | Purpose |
|---|---|---|---|
| `a-roll/` | The creator or capture operator | ignored | Camera originals |
| `screen/` | The creator or capture operator | ignored | Authentic screen recordings |
| `audio/raw/` | The creator or capture operator | ignored | External microphone originals |
| `b-roll/` | episode production | ignored | Practical, sourced, and rendered B-roll |
| `edit/source-inventory.json` | edit skill | tracked | Immutable-source hashes and metadata |
| `edit/reference-profile.json` | The creator plus edit skill | tracked | Approved reference-derived pacing, coverage, and layout grammar |
| `edit/sync-map.json` | edit skill | tracked | Session groupings, offsets, drift, primary audio |
| `edit/transcripts/source/` | transcription stage | tracked unless sensitive | Word-timestamp source transcripts |
| `edit/transcripts/rendered/` | verification stage | tracked unless sensitive | Post-edit and master transcripts |
| `edit/transcripts/transcription-ledger.jsonl` | transcription stage | tracked | One append-only record per requested call |
| `edit/transcript-edit.md` | The creator plus edit skill | tracked | Human editing interface |
| `edit/edit-plan.json` | edit skill | tracked | Machine-readable assembly plan |
| `edit/proxies/` | edit skill | ignored | Low-resolution synchronization and edit proxies |
| `edit/segments/` | edit skill | ignored | Rendered intermediate segments |
| `edit/verification/` | verification stage | tracked except large media | Reports, contact sheets, transcript comparisons |
| `exports/review/` | edit skill | ignored | Review cuts |
| `exports/master/` | finalization stage | ignored | Approved delivery masters |

## Source immutability

Hash every source before work. Never modify a source file in place. Derived files must use a different path. Re-inventory before final delivery and fail if a source hash changed unexpectedly.

## State ownership

- `script.md` owns spoken wording.
- `content-manifest.yaml` owns approvals, lifecycle state, and canonical artifact pointers.
- `edit/edit-plan.json` owns mechanical assembly.
- `edit/transcript-edit.md` owns human transcript-edit decisions.

The Sheet may mirror state but may not silently approve or replace a canonical file.
