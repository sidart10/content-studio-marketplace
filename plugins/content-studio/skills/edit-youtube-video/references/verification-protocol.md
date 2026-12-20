# Verification protocol

Verification is evidence, not a score.

## Environment preflight

- `ffmpeg` and `ffprobe` are executable.
- Required codecs are available.
- Subtitle filters are available before requesting burned captions.
- Every planned source and overlay resolves.

## Mechanical checks

- Output opens successfully in `ffprobe`.
- Width and height match exactly.
- Frame rate matches within `0.01` fps.
- Duration matches expected assembly within the declared tolerance.
- An audio stream exists when required.
- No source hash changed between inventory and delivery.
- Every requested overlay file was consumed by the render command.
- For audio-only revisions, the prior and revised elementary video-stream SHA-256 and frame count match exactly.
- For audio-only revisions, the lossless baseline and revised master have identical sample rate and sample count.

For a cuts-only speech edit, run `tools/editing/longform/verify_speech_edit.py` after `tools.editing.longform.verify_render`. It must consolidate the mechanical report, speech-plan removal evidence, signal-level silence analysis, loudness and true-peak analysis, and the post-edit transcript comparison.

## Editorial checks

- Opening promise remains intact.
- Kept transcript wording is present in order.
- No removed retake or duplicate phrase remains.
- No clipped word occurs at a cut.
- Pauses serve comprehension rather than accidental dead air.
- Authentic screen evidence remains legible at normal phone size.
- Text overlays do not duplicate narration without a deliberate reason.
- Motion graphics preserve the approved visual invariant and causal transformation.

## Automated cut QA (before every review copy the creator sees)

Run `tools/editing/longform/cut_qa.py` with the workspace Python on the assembled dialogue, edit plan, graphics plan, audio cues and the review render (see its docstring for arguments; pass `--script` so repeats the script says on purpose are ignored, `--verdicts <banks>/media-library/creator-audio-verdicts.json`, and `--prev-plan` for the timestamp map). It writes `edit/verification/cut-qa-<version>/report.md`, `flags.json`, contact sheets and `listen-reel.wav`.
- **block** (precise; fix before review): words said twice around a cut, near-silent clips kept as segments, sound-effect peaks off their picture change, music the creator rejected, A-roll flashes under 12 frames, pops over pages, overlapping pages, on-screen facts without a source.
- **review** (look or listen, then fix or note why it is fine): a word heard at a cut that vanishes in context (fragment, clipped or swallowed word), long silence at a cut (take start or end), head turn, gaze, face movement or hand motion at an A-roll clip edge, room-hiss steps, pages static for more than 2.5 s while the creator talks.
- **listen**: the largest mid-sentence pauses and fragments, ranked (a pause after "the", "to", "your", "more", or at a cut, ranks highest). Hear `listen-reel.wav` (about two minutes) before the creator's watch. Pause and fragment sizes alone do not separate natural from odd pauses: on the memory video they measured the same on the approved cut as on the flawed one, so they are never automatic blockers.
- Read the join transcript sheet in the report once: missing or swallowed words show up there ("when the context gets?").
- Added 2026-10-13 (`tools.editing.longform.cut_qa_checks`), each backtested on the memory video: clipped s/sh endings at cuts (review; block when more than 8: A-roll v2 gave 16, the fixed v3 1); music not yet ducked on the first word after cuts (block: v19 mean +1.0 dB, v20 +0.1); dialogue against the raw recording with `--sources` (v18's afftdn delay measured +22 ms); a missing close; pages landing before their anchor word in `edit/page-anchors.json` (V39 in v19: 0.45 s early, v20 clean); and with `--prev-plan`, a pause of 0.4 s or more at or just after a join that is new since the previous version, where the phrase before it is unfinished, is a block (v19 "harness | just [0.56 s] is"). On the final v21 the only block is the waived "works" false flag.
- Cuts that end inside a word (`--sources`): the source transcribed to the out point vs 0.5 s past it ("old history" vs "old histories" at 8:57 of the published memory video, missed by every other check and by both watches; on v21 it is the only flag, on A-roll v2 it caught "messages" and "times"). Block.
- Skin colour on the render: `python3 -m tools.editing.longform.grade_check --render R --source CAMERA` (v15c "bright and yellow" blocked, v15d and v21 pass).
- Then the independent `cut-reviewer` subagent writes `edit/verification/cut-review-vNN.md`; the creator's earlier notes must verify in `edit/notes-ledger.json` (`tools.editing.longform.notes_ledger`).
- The gate: `tools/editing/longform/qa_gate.py` refuses a review copy or master of vNN while any block flag is open, the cut review is missing, or one of the creator's notes is unverified; masters also need his final watch, and graphics his plain-cut watch. A false flag is waived in `edit/verification/cut-qa-vNN/waivers.json` as `{"check@at": "why it is fine"}` (the report's `check` and `at` columns); never delete flags or edit `flags.json`.
Backtest (memory video, EDIT v17b, before the creator's notes): block and review caught 10 of the 15 problems he later reported, plus the late sound effects and the sad music; the listen reel's top 20 held 2 more; the final EDIT v21 produced 1 false block. "And" before "it is a limit" was a taste cut no check can make.

## Polished-speech checks

- Prefer the single-source filtergraph renderer; do not concatenate separately encoded AAC fragments.
- Detect silence from `-35 dB` with a `0.5` second analysis floor unless the project documents a different noise floor.
- For long-form training or podcast speech, fail any remaining silence at or above the policy maximum, normally `0.85` seconds. Preserve shorter natural pauses.
- Target `-14 LUFS` within `2 LU` and true peak at or below `-1 dBFS` unless the delivery contract says otherwise.
- Require source-verified evidence for every filler, false-start, or repeat deletion.
- Require expected-versus-rendered transcript comparison for review readiness. `--allow-pending-transcript` is only for an intermediate engineering render and may not be handed off as review-ready.
- If caption time accumulates deterministic frame rounding, run `tools/editing/longform/retime_srt.py`, remux by copying finished video and audio streams, and re-run verification.

## Picture-locked audio revisions

- Read `audio-revision-protocol.md` before choosing treatment.
- Compare a level-matched representative A/B before processing the full track.
- Preserve the currently approved review and render to a new path.
- Prefer local enhancement when it satisfies the gate; record version, model variant, license, dependency audit, and whether mastering was bypassed.
- Use `tools/editing/longform/render_audio_revision.py` for deterministic two-pass loudness normalization and video-stream copying.
- Do not use `-shortest`; a shorter processed audio stream must not trim picture frames.
- Run `tools/editing/longform/verify_audio_revision.py` on the finished AAC review and the lossless before/after audio.
- Measure the finished delivery encode. Do not report the first loudness pass as the final result.
- Record newly detectable silence after denoise as a noise-floor change when sample count and transcript timing are unchanged.
- Require before/after transcript continuity. Recognizer substitutions may be documented, but missing or reordered speech fails.
- Keep `human_listening_review` pending until the creator approves clarity, naturalness, and fatigue. Mechanical success alone is not review readiness.

## Correction loop

Record one failure hypothesis per iteration. Rerender and retranscribe only affected segments. Stop after two failed cycles in the same dimension and return to the edit plan, synchronization, or motion concept instead of adding polish.

## Review-ready rule

A render is review-ready only when the validator exits successfully, `tools.editing.longform.cut_qa` has no unresolved block flags (each review flag fixed or noted), the consolidated speech verifier and mechanical report have zero errors, the rendered transcript comparison passes, required visual assets have approved provenance, and any changed dialogue treatment has the creator's listening approval. Rough-cut approval remains human.
