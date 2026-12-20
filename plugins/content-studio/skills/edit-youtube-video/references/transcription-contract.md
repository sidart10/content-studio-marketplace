# Transcription contract

## Required behavior

1. Identify the primary audio source for each synchronized recording group.
2. Compute and persist the source SHA-256 before transcription.
3. Reuse a transcript only when `source_sha256` matches exactly.
4. Require word start and end timestamps. Preserve speaker and audio-event metadata when available.
5. Store the untouched provider response or a lossless normalized equivalent.
6. Append one ledger row for every planned, started, completed, failed, reused, or superseded attempt.
7. Never overwrite the original source transcript during transcript editing.

## Call policy

For `S` changed source files, `E` first-pass edited segments, `R` corrective rerenders, and one final master, the maximum planned calls are:

`S + E + R + 1`

Skip unchanged hashes. Retranscribe only changed rendered segments. Always transcribe the assembled master once before rough-cut review.

## Paid-provider gate

Before using a billed provider, report:

- provider and model;
- number of uncached calls;
- total media duration;
- what drives cost;
- output paths and retention;
- whether a local transcript can satisfy the same gate.

Proceed only after explicit approval. Do not interpret earlier approval for image or video generation as transcription approval.

## Normalized transcript shape

```json
{
  "schema_version": 1,
  "source_id": "microphone-session-01-a1b2c3d4",
  "source_sha256": "...",
  "provider": "elevenlabs",
  "model": "scribe_v2",
  "language": "en",
  "words": [
    {
      "id": "w000001",
      "text": "Hello",
      "start_s": 1.24,
      "end_s": 1.62,
      "speaker": "S0",
      "confidence": 0.98
    }
  ]
}
```

## Transcript edit

Use stable word IDs and source timecodes. Mark decisions without rewriting provider data:

- `KEEP`
- `REMOVE`
- `RETAKE`
- `PAUSE`
- `SCREEN`
- `BROLL`
- `MOTION`

The rendered transcript comparison must report missing kept words, unexpected words, duplicate spans, and suspicious gaps.

## Speech-cleanup evidence

A long-form transcript is the wording baseline, not authoritative evidence for every short filler, false start, or breath. For speech cleanup:

1. Run `tools/editing/longform/audit_source_fillers.py` over only the approved source ranges.
2. Listen to each returned short-window candidate in the original source.
3. Keep the audit report unchanged; record each accepted deletion in the cut spec as a `speech_removals` item.
4. For `filler`, `false_start`, `immediate_repeat`, or `repeated_phrase`, require:
   - exact source `start_s` and `end_s`;
   - a stable removal ID and note;
   - `evidence.status` of `source_verified` or `approved`;
   - a non-empty `evidence.method`, such as `short_source_window_listen`;
   - the audit candidate ID or reviewed source range when available.
5. Never auto-delete `um` or `uh` from a long-form transcript alone. Never treat the word `like` as a filler without source-context review.

Silence tightening may be automatic because the cut stays inside a measured silent interval. Spoken-word deletion remains evidence-gated.
