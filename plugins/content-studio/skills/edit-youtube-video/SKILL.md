---
name: edit-youtube-video
description: Analyze editing references, ingest and synchronize recordings, transcribe, tighten speech, clean or tune dialogue, assemble professional B-roll and face or screen layouts, preserve picture-locked audio revisions, and verify a governed YouTube video inside an existing VID project. Use when the creator supplies reference edits, camera footage, screen recordings, microphone audio, a transcript edit, or approved visual assets and asks to edit, assemble, cut, synchronize, reduce pauses, improve production audio, make speech feel faster, fix muffled voice, add B-roll, retain his face over screen capture, add overlays, create a rough cut, or continue post-production. Get missing graphics from make-motion-graphics, design-explainer-motion (explainer pages) or produce-video-assets; do not copy reference assets, replace real footage, invent motion, approve the rough cut, publish, delete source media, or call a paid transcription API without approval. Footage-led vlogs go to edit-vlog.
---

# Edit YouTube Video

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Own the edit between approved asset production and independent rough-cut review. Keep reusable logic in this skill and episode media in the active `VID-` project.

## Load

Read the project `AGENTS.md`, `content-manifest.yaml`, locked `script.md`, approved `visual-plan.md`, and the Content Creation Area rules. Then read:

- `references/raw-to-final-runbook.md` first: the stages, gates and tools from raw footage to the master.
- The creator's edit profile `<brand>/edit-profile.md` (what he likes and rejects; `edit-profile.json` holds the defaults).
- `references/project-storage-contract.md` before ingest.
- `references/transcription-contract.md` before any transcription.
- `references/reference-editing-contract.md` before analyzing a reference or selecting an edit grammar.
- `references/editing-layout-grammar.md` before face, screen, evidence, or B-roll assembly.
- `references/edit-plan-schema.md` before writing an edit plan.
- `references/audio-revision-protocol.md` before pause tightening, denoise, dialogue tuning, or an audio-only revision.
- `references/verification-protocol.md` before rendering or approving a review artifact.
- `references/resolve-build-contract.md` before scripting a Resolve timeline or render.
- `references/finishing-contract.md` once the cut is approved: ending, on-screen facts, captions, chapters, master and final QA.
- `references/grading-guide.md` before any colour grade: the agreed method (stills board, the creator's pick, Resolve build, measured checks, 60 s sample) and the Resolve gotchas.

Stop if the script is unlocked, visual direction is unapproved, sources are ambiguous, or paid transcription has not been approved.

## Workflow

### 1. Distill references into an edit grammar

For each approved reference, work from a local, lawfully obtained viewing copy or a human observation log. Run `tools/editing/longform/profile_reference.py` on local media to measure duration, frame rate, resolution, and candidate cut cadence. Complete the qualitative fields in `edit/reference-profile.json` using `assets/reference-profile.json.template`.

Record pacing ranges, coverage patterns, punch-in rules, screen and face layouts, text density, transition restraint, sound-design cues, and explicit do-not-copy notes. Run `tools/editing/longform/validate_reference_profile.py`; after the creator approves the profile, rerun it with `--require-approved`. Treat the reference as analysis-only. Never lift its footage, music, graphics, typography, or distinctive sequence.

### 2. Inventory without touching sources

Run `tools/editing/longform/inventory_media.py` against the `VID-` project. Record content hashes, media metadata, relative paths, stream presence, and warnings in `edit/source-inventory.json`. Never rename, move, overwrite, normalize, or delete source media during ingest.

Require explicit role assignment for ambiguous files. Camera, screen, microphone, B-roll, and rendered graphics remain distinct assets.

Then run `tools/editing/longform/check_recording.py` on the shoot, the same day if possible, so problems are fixed by re-recording rather than in post: `.venv/bin/python -m tools.editing.longform.check_recording CAMERA... --mic MIC --out a-roll/recording-check`. It flags room-noise steps (fan or AC switching; on the memory video a 4 dB rise at 6:30 of the full read became the hiss jump at cuts), clipping, low or hot speech, hum, dropouts, a dark or blown-out face or background, framing drift, soft focus, white-balance drift and 30 vs 29.97 fps, and measures each camera's offset against the mic (it found the memory video's 4.34 s Sony offset). Show the creator the block flags and the contact sheets before editing starts.

### 3. Synchronize recording groups

Group camera, screen, and microphone sources by recording session. Prefer an explicit clap or shared waveform. Record offsets and the primary audio owner in `edit/sync-map.json`. Render a short synchronized proxy and inspect lip sync, cursor/action alignment, and drift before transcript editing.

Run `tools/editing/longform/validate_sync_map.py` against the inventory. Do not silently guess an offset when confidence is low, and do not mark synchronization approved without an existing proof render.

### 4. Plan transcription calls

Run `tools/editing/longform/plan_transcriptions.py`. Cache by source SHA-256, not filename. Transcribe the selected primary audio once for each unchanged source, using word timestamps and speaker metadata.

Use an existing local transcript when its recorded source hash matches. For ElevenLabs or another billed provider, show the number and duration of missing calls and obtain explicit approval before execution. Append every attempt to `edit/transcripts/transcription-ledger.jsonl`.

For speech-polish work, do not assume one long-form transcript found every filler or timed every short word correctly. Run `tools/editing/longform/audit_source_fillers.py` over the approved source ranges when `um`, `uh`, false starts, or repeated phrases are part of the brief. Listen to each short-window candidate in the original source, then add only confirmed removals to the cut spec with source-verified evidence. The speech-plan builder rejects unverified filler and repeat deletions and never auto-deletes transcript fillers. Never treat `like` as a filler without context review.

After approval, run `python3 -m tools.editing.longform.transcribe_media --approve-paid-api` with the approved provider and model. Never add the approval flag merely to bypass the gate.

### 5. Create the transcript edit

Build `edit/transcript-edit.md` from the source transcript. Preserve stable word IDs and source timecodes. Mark keeps, removals, retakes, pauses, screen-demo ranges, and proposed B-roll or motion slots without changing the locked claim. To choose between retakes, read `tools/editing/longform/pack_takes.py edit/transcripts/source/ -o edit/takes-packed.md` (one timed line per stretch of speech per take; pass `--media-root` when the takes live on the archive drive), then confirm the pick by ear.

Ask the creator to approve the transcript edit before constructing the first cut. Treat revisions to `transcript-edit.md` as edit instructions; never rewrite source transcripts.

### 6. Resolve visual slots

For every non-camera layer, require an existing `asset_id` and registered source. Read `../produce-video-assets/references/media-library-contract.md`; when `asset_origin` is `shared-library`, require an approved immutable library asset ID/version and an episode-specific reuse reason. For camera layers, require an episode-local capture plan resolving AV-001 plus the approved test-clip and grade state; do not infer a camera transform from the skill:

- Authentic product behavior: screen recording.
- Explanatory pages, diagrams, exact text, citations and UI framing: approved HyperFrames render (the main motion renderer) through `design-explainer-motion` then `produce-video-assets`.
- The channel opener: the library master `ytlib-motion-channel-opener` v1 (4K, 29.97 fps, 7 s with its own music), placed once right after the cold-open promise on an existing cut or breath (`edit-profile.md`, Opener). Reuse the master; never re-render or re-time it per episode.
- Other channel kit pieces (chapter cards, lower thirds, end screens): HyperFrames renders through `make-motion-graphics` and `produce-video-assets`.
- Cinematic transformation, depth, parallax, or transition: approved HyperFrames render through `design-explainer-motion` then `produce-video-assets`.
- Practical or sourced B-roll: registered episode asset. For the creator's own footage (studio shoots, trips, B-roll), if the optional Wave 2 `search-footage` skill is installed, search the footage bank before asking for new footage, then register the chosen file; outside footage is `gather-broll`.

If an explanatory visual is missing or creatively unresolved, route the beat to `design-explainer-motion`; do not create a weak text board inside the edit. Mirror the resulting asset and working status into the Sheet Asset Register. Keep manifest approval state authoritative.

For every B-roll or evidence layer, record its narrative role, script beat, source in and out, fit/crop treatment, speed, audio policy, rights status, provenance, asset origin, and library version/reuse reason when shared. For screen-plus-face layouts, use a registered screen layer and a synchronized `camera` layer with the approved layout preset. Do not use generic decorative coverage where proof, mechanism, or authentic product behavior is required.

### 7. Build and validate the edit plan

Write `edit/edit-plan.json` using `assets/edit-plan.json.template`. Reference inventory `source_id` values and registered manifest `asset_id` values. Specify base cuts, synchronized audio, overlays, captions, output dimensions, frame rate, and expected duration.

Run the media-library editing-gate audit, then `tools/editing/longform/validate_edit_plan.py`. Do not render when either reports an error. Cuts and layer source ranges must stay inside source bounds; segment and layer IDs must be unique; overlay times must stay inside the assembled timeline; required assets must exist; B-roll must carry purpose, provenance, rights, and valid shared-library identity when applicable; unintended looping, unapproved exact clip reuse, and clipped word endings at joins must fail validation.

Before rendering, also run `python3 -m tools.pipeline.validate_episode <VID-project> --stage edit --deep`. This composes the episode lifecycle checks with the dedicated edit-plan validator and must exit successfully.

### 8. Render the smallest review cut

Run `tools/editing/longform/preflight_environment.py` and then `tools/editing/longform/render_cut.py` only after transcript-edit approval and plan validation. Require the subtitle filter only when burned captions are explicitly planned. Render segment proxies first, then concatenate, composite registered overlays by absolute timeline time, and normalize delivery settings without modifying sources.

The renderer consumes already-produced HyperFrames and media files. It does not design motion graphics itself.

For a one-source, cuts-only speech edit, build the plan with `tools/editing/longform/build_speech_tightened_edit_plan.mjs` and render with `tools/editing/longform/render_single_source_cut.py`. The builder uses generic project output paths, tightens only measured silence automatically, and requires source evidence for spoken deletions. Then run `python3 -m tools.editing.longform.refine_speech_boundaries <plan> <new-plan> edit/verification/speech/word-end-repair-<version>.json` to move every cut off word endings: broadband silence detection misses "s", "sh" and "ch" endings whose energy sits above 2.5 kHz. The refiner writes a new plan version and never overwrites. Review each `manual_review` item by listening to the short source window. Fix a mid-word join by hand, add `boundary_lock` where an extension lets in an unsaid word, or mark a deliberate retake join with `retake_join.note`. Then rerun the refiner on the corrected plan. `tools/editing/longform/validate_edit_plan.py` fails any join with more than +20 dB of high-band energy in the last 40 ms before the cut unless it is a noted retake join. The renderer trims every governed range from the immutable original inside one FFmpeg filter graph, applies 5 ms audio fades at joins, concatenates once, and performs one final video/audio encode. Do not encode every fragment separately and concat-copy the AAC fragments: encoder padding and frame rounding can accumulate into audible gaps and caption drift.

For an audio-only revision of an already-approved picture, keep the current review as the picture lock, run a level-matched short A/B, and preserve every prior review. Use `tools/editing/longform/render_audio_revision.py` for the chosen lossless treatment. It refuses overwrites, performs two-pass loudness normalization without shell interpolation, requires exact lossless sample-count preservation, copies the video stream without `-shortest`, and fails when the elementary video-stream hash or frame count changes. If denoise improves the room sound but makes speech muffled, use one mild presence-recovery pass instead of increasing the denoiser.

### 9. Verify mechanically and semantically

Run `tools/editing/longform/verify_render.py` against the expected output contract. Check duration tolerance, dimensions, frame rate, audio presence, stream readability, and requested layers.

Transcribe the rendered segments and final master, then run `tools/editing/longform/compare_transcripts.py` against the approved expected transcript. Rerender only failed segments. Detect clipped joins, repetitions, omissions, unexpected speech, and suspicious gaps.

For polished speech, run `tools/editing/longform/verify_speech_edit.py` with the speech-plan report and expected and rendered transcripts. It must fail the handoff for excessive signal-level gaps, loudness or true-peak misses, unverified spoken deletions, mechanical render errors, or transcript drift. A recommended long-form training target is: detect from `-35 dB` and `0.5 s`, tighten pauses at or above `0.85 s` to roughly `0.36 s`, preserve natural shorter pauses, target `-14 LUFS` within `2 LU`, and keep true peak at or below `-1 dBFS`. If selectable captions are derived from exact source durations but the container accumulated deterministic frame rounding, use `tools/editing/longform/retime_srt.py` to sync cue times to the verified render duration before muxing; copy the finished video and audio streams rather than re-encoding them, then re-run the consolidated verifier.

For a picture-locked audio revision, run `tools/editing/longform/verify_audio_revision.py` against the prior review, lossless baseline audio, lossless revised master, and before/after transcripts. Require exact picture-stream and frame equality, exact sample-rate and sample-count equality, full decode, delivery loudness and true peak, pause-policy compliance, and transcript continuity. Treat `mechanically_verified` as ready for the creator to listen, not review-ready; `review_ready` additionally requires `human_listening_review: approved`.

Write evidence under `edit/verification/`. Never mark a cut review-ready from visual impression alone.

### 10. Register and hand off

Update the manifest with source inventory, sync map, transcription runs, edit-plan path, every retained review version, audio-treatment and exact-picture receipts when applicable, and verification report. Mirror segment ownership, asset IDs, and working review state into the per-video Sheet. Route the verified review cut to `review-video-cut`.

Leave `approvals.rough_cut` pending until the creator approves. Leave audio naturalness pending until the creator listens; “better” does not authorize promotion when he also requests tuning. Never publish, clean source media, overwrite earlier reviews, or delete intermediates from this skill.

## Episode build pipeline

Build each edit version from one config with `tools/editing/longform/episode_pipeline.py` (`references/episode-build-config.md`; Resolve rules in `references/resolve-build-contract.md`; ending, facts, captions, chapters, master and final QA in `references/finishing-contract.md`): dialogue (the creator's voice chain on the continuous sources), graphics (pages re-synced to the words through source time, new pages anchored to a spoken moment), music and SFX (approved tracks only, peaks on the picture change; candidates come from the sound library, `<banks>/sound-bank/catalog.md` and `python3 -m tools.audio.catalog.sound_bank shortlist --rights cleared --files --style <style>`, with BPM and beat grids for cutting on the beat; the creator's verdicts on beds stay in `media-library/audio-verdicts.json`), the Resolve timeline, captions, chapters, master and cut QA. A new version is a new config, never a copied script. Prove a new config with `--out-root` before building over real files.

## Session helpers (Resolve builds and cut checks)

Small tools restored from the memory-video edit, in `tools/editing/longform/`:
- `tools.editing.longform.resolve_session`: `from tools.editing.longform.resolve_session import *` gives `resolve`, `pm`, `project`, `mp` and `walk()` for timeline build scripts.
- `python3 -m tools.editing.longform.slice_transcribe FILE START DUR [--words]` and `python3 -m tools.editing.longform.audio_envelope FILE START DUR [--bars]`: confirm every cut point by transcribing the short slice that ends at it and reading the 20 ms envelope. Long-window transcripts hide repeated words and fragments and merge soft words into their neighbours.
- `python3 -m tools.editing.longform.contact_sheet VIDEO OUT.png T1 T2 ...`: frame sheets of joins and page starts and ends.
- `python3 -m tools.editing.longform.cut_view RENDER T_CUT [--words W.json] [--left-id X --right-id Y] -o OUT.png`: one picture of a join, +-1.5 s: the frames either side of the cut, waveform with timed silences, whisper words and the marked cut line. `tools.editing.longform.cut_qa` draws one for every flagged join (`sheets/join-<t>.png`, linked in its report). `tools.editing.longform.pack_takes`: each take's transcript as timed phrase lines, for retake choices.
- `tools.editing.longform.sfx_peaks`: place each sound effect by its envelope peak, not its file start.
- `tools.editing.longform.page_lead`: blank lead-in of a page render. `tools.editing.longform.hidden_code_check`: code hidden after `//` in motion pages.
- `tools.editing.longform.cut_qa`: the automated cut QA (see `references/verification-protocol.md`). Run it before every review copy; resolve every block flag, note or fix every review flag, and hear the listen reel.
- `python3 -m tools.editing.longform.qa_gate PROJECT vNN`: says whether version vNN may be rendered for review. The master step of `tools.editing.longform.episode_pipeline` and the Claude Code hook `tools/workspace/hooks/edit_guard.py` both enforce it: no `edit-vNN...` file goes into `exports/review/` until `edit/verification/cut-qa-vNN/flags.json` exists with every block flag fixed or waived with a written reason in `waivers.json`.
- `tools.editing.longform.check_recording`: the shoot check (workflow step 2).
- `tools.editing.longform.notes_ledger`: the creator's notes and watches. `add` each note with his words and timestamp, `verify vNN` maps every note to the new version and re-checks it, `watch --kind plain|final` records his two watches. qa_gate.py reads it.
- `tools.editing.longform.cut_qa_checks` (used by cut_qa.py): clipped s/sh endings, music not ducked on first words, dialogue sync against the raw recording (`--sources`), missing close, pages before their anchor word (`edit/page-anchors.json`), regressions at joins new since `--prev-plan`.
- `python3 -m tools.editing.longform.grade_check --render R --source CAMERA`: skin warmth, saturation and brightness on the render against the camera.
- `tools.editing.longform.grade_looks` (balance, looks, skin protection, LUT writer, shadow lift) and `python3 -m tools.editing.longform.check_grade GRADED UNGRADED PLAN OUT`: build and measure a grade per `references/grading-guide.md`.
- Independent cut reviewer: the `cut-reviewer` subagent (`studio-plugin/agents/cut-reviewer.md`, linked in `.claude/agents/`). Run it on every review render after cut_qa; it writes `edit/verification/cut-review-vNN.md`.
- `tools.editing.longform.cut_qa` and `tools.editing.longform.slice_transcribe` use the whisper.cpp model in `$WHISPER_MODEL`, default `~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin`.

## Personal vlog / family edit

Footage-led vlogs now go to `edit-vlog` (Resolve timelines built by script, prints and triptychs for phone verticals,
the vlog graphics kit, picture QA). Older FFmpeg-assembled vlog prototypes are retired; keep any historical project builders in place for audit only.

## Footage analysis for unscripted shoots

When the optional Wave 2 footage bank (`index-footage`, `search-footage`, `recognize-people`, `analyze-footage-speech`) is installed, search shoots by pictures, speech, sound, and keywords. Speaker labels are hints; the creator's labels decide.

## Utilities

Older or one-off helpers, kept (none are wired into the current pipeline). The `.mjs` builders and `tools.editing.longform.finalize_caption_track` came over in the workspace's initial commit (0c2d259, 2026-10-02) from the Claude 101 public-safe edit:
- `python3 -m tools.editing.longform.finalize_caption_track INPUT --json --srt --vtt --report`: finalize a timed caption JSON into JSON, SRT, VTT and a QA report.
- `tools/editing/longform/normalize_whisper_cpp_json.mjs WHISPER.json OUT.json`: whisper.cpp full JSON to the word-level transcript format.
- `tools/editing/longform/build_direct_source_edit_plan.mjs CUT-SPEC EDIT-PLAN REPORT`: edit plan cut straight from one source using a silence log.
- `tools/editing/longform/build_transcript_from_edit_plan.mjs PLAN SOURCE-TRANSCRIPT INTERMEDIATES|- OUT.json OUT.srt`: re-time a source transcript to an edit plan.
- `tools/editing/longform/build_public_safe_segments.mjs SEGMENT-BUILD.json`: render a segment build (source windows, cards, pickups) per a public-safe video policy.
- `tools/editing/longform/build_public_safe_captions.mjs PROJECT OUT.srt`: captions for that segment build (hard-coded to the Claude 101 workshop files).
- `python3 -m tools.editing.longform.analyze_reference_gemini --out DIR VIDEO...`: shot-by-shot Gemini analysis of reference videos (billed; run through your workspace secret wrapper (or `cs keys`)).

## Required gates

1. Source inventory accepted.
2. Synchronization proof accepted when multiple tracks exist.
3. Paid transcription explicitly approved when applicable.
4. Transcript edit approved.
5. Reference profile approved when references govern the cut.
6. Edit plan validates.
7. Mechanical render verification passes; `tools.editing.longform.cut_qa` shows no unresolved block flags (a waiver needs a written reason); the cut reviewer's report exists; every earlier note of the creator's is verified in the notes ledger; the creator's plain-cut watch is recorded before graphics and his final watch before the master. Enforced by `tools.editing.longform.qa_gate`, the `tools.workspace.hooks.edit_guard` hook, episode_pipeline.py and validate_episode.py.
8. Post-edit transcript comparison passes.
9. Audio-only revisions preserve exact picture and lossless sample counts.
10. The creator approves dialogue naturalness after listening when audio was changed.
11. Independent rough-cut review completes.

## Boundaries

- Keep all reusable scripts, templates, schemas, and eval fixtures inside `youtube-content-studio`.
- Keep episode footage, transcripts, edit plans, proxies, review renders, and masters inside the `VID-` project according to the storage contract.
- Never reuse a transcript when its source hash differs.
- Never fabricate screen behavior, citations, UI, or spoken wording.
- Never rebuild or replace an approved picture when the requested change is audio-only.
- Never call a paid API, publish, upload, or destructively clean files without explicit approval.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `editing` when the edit starts: `python3 -m tools.pipeline.phase advance <VID-project> --to editing --by edit-youtube-video`
- `rough_cut_review` when a gated review copy goes to the creator: `python3 -m tools.pipeline.phase advance <VID-project> --to rough_cut_review --by edit-youtube-video`
