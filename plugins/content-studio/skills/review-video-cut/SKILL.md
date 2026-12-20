---
name: review-video-cut
description: Review a YouTube rough cut, long-form or vlog (edit-vlog), for story, pacing, factual integrity, brand consistency, audio, captions, accessibility, visual quality, and platform-safe framing. Use when a rough cut or render exists, when the creator asks for edit notes or quality assurance, when he wants to watch a cut and leave timed notes on it (the local cut player), or when captions and final-cut readiness need verification before packaging approval. Do not use for the editor's own mechanical checks or the independent long-form cut review (cut_qa.py and the cut-reviewer agent belong to edit-youtube-video, must already have run, and this skill reads their reports). Do not use for Short cut QA (edit-vertical-short). Putting an editorial Short into Video Editor, the creator's claude.ai editing page, is video-editor. Do not silently edit, replace, upload, or approve the cut.
---

# Review Video Cut

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Review against the locked script, approved visual plan, manifest, and active brand.

## Workflow

Read `DIRECTOR.md` at the repo root first: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

1. Confirm the rough-cut path, duration, aspect ratio, intended review stage, edit plan, and passing mechanical verification report from `edit-youtube-video`.
   If the optional Wave 2 `edit-vlog` skill is installed, vlogs and travel recaps get the same review using its picture QA, cut QA bridge, and cut-reviewer report alongside the vlog style's `DESIGN.md` and `edit-profile.md`.
   For long-form edits, also require: the `tools.editing.longform.cut_qa` report for that version with no open blocks, the independent cut reviewer's report (`edit/verification/cut-review-vNN.md`, written by the `cut-reviewer` subagent in a fresh context, never by the editor), and the notes ledger showing every earlier note of the creator's verified (`python3 -m tools.editing.longform.notes_ledger PROJECT status vNN`). `python3 -m tools.editing.longform.qa_gate PROJECT vNN` checks all three. Judge creator-facing taste against `<brand>/edit-profile.md`.
2. Compare spoken content with the locked script. Flag materially changed claims, missing context, and unsourced additions.
3. Inspect the opening, beat transitions, dead air, redundant explanation, visual holds, and ending resolution.
4. Check every screen recording and UI claim for authenticity and legibility.
5. Check audio consistency, intelligibility, clipping, music balance, abrupt room-tone changes, muffling, metallic denoise artifacts, harsh presence, and listening fatigue. When dialogue was revised, require the exact picture-stream, frame-count, sample-count, loudness, silence, and transcript-continuity receipt plus the creator's explicit listening decision.
6. Generate or inspect captions with `edit-youtube-video`'s caption scripts and local transcription (whisper.cpp). Verify names, filenames, technical terms, timing, line length, and safe placement.
7. Review at normal playback, muted playback, and representative small-screen size.
8. Confirm the post-edit transcript comparison exists. For changed dialogue, also confirm `human_listening_review: approved`; “mechanically verified” or “better but needs tuning” is not final approval. Treat missing verification as blocking rather than re-performing the editor's self-check.
9. Write `rough-cut-review.md` from `assets/rough-cut-review.md` and prioritize blocking, important, and polish notes.
10. Prepare a `rough-cut` receipt using every current criterion in `evals/human-rubrics.json`, the exact review-render SHA-256, and concrete timecoded evidence. The creator must explicitly accept the decision; do not label a model review as human approval.
11. Validate the receipt with `python3 -m tools.pipeline.validate_human_review`. Leave `approvals.rough_cut` pending unless it exits `0`, then append the receipt reference to the manifest. Do not apply edits unless asked.

Read `references/qa-checklist.md` for the complete quality gate.

## The creator's watch: the cut-player artifact (primary)
In a session with the `Artifact` tool:
1. Run `.venv/bin/python -m tools.review.cuts.cut_player artifact <project> vNN --out .state/review-pages/<project>-cut-vNN.html`.
   The page holds the timeline (clips, words, graphics, earlier notes) but no video: artifacts cap at 16 MiB and can't
   read the Mac. It is on the review page kit (`studio-plugin/references/review-pages/`); `artifact` and `serve` inline
   `kit.css`.
2. Publish that built file with the Artifact tool, titled `Cut · <project> vNN`, private to the creator. To republish the same
   version, read the existing artifact and publish with its `url`, so the link stays the same.
3. The creator taps **Choose the cut** and picks the review file on his device. It plays locally and is never uploaded.
   - He presses M, or drags across the timeline, to add notes.
   - Then he either taps **Copy open notes for Claude** and pastes, or comments on the page and taps Send to Claude.
4. Record each note with `python3 -m tools.editing.longform.notes_ledger add vNN --at ... [--to ...] --said "<his words>" --kind ...`, then work it as
   usual.
   - Republish after fixes, so the notes lane shows their status.
   - Not yet proven: that a picked video plays inside the artifact viewer. If it doesn't, use the local player below.

## Editorial Shorts: video editor
An editorial Short (`visual_style: editorial`, built by `compose-editorial-short`) is reviewed beat by beat in the
**Video Editor** artifact on claude.ai (<video-editor-url>; the creator asked for a Claude page,
not localhost, 2026-11-11). Add a cut, refresh a round and collect his notes with `references/beat-review-artifact.md`.
The same page runs on the Mac as a fallback: `python3 -m tools.review.cuts.beat_review
serve <project> vNN`, then `<local-server-url>:8768/` in the in-app browser. It shows the review render beside its beats (time, spoken words,
"changed last round"), with tabs for Notes, Checks (the cut's `verify.json`), Rounds and Sound (each cue with its
level and reason, and other library sounds of its kind to hear). The creator notes a beat or a sound cue; the note goes into
the same notes ledger with the beat's scene id; B flips to the same beat in the round before. The fix loop and the
one-beat re-render are in `compose-editorial-short/SKILL.md`, "Review rounds". Other Short styles and long-form use
the cut player.

## Fallback: the local cut player
When the creator watches a version and wants to leave notes on it, open the local player instead of collecting notes in chat:
1. Start the player in the background:
   `.venv/bin/python -m tools.review.cuts.cut_player serve <project> vNN`.
   Open `<local-server-url>:8767/` in the in-app browser.
   - It binds local loopback only and serves the project's own review render, so footage never leaves the machine.
   - When vNN isn't registered in the notes ledger yet, it registers it from `edit/full/qa-plan-vNN.json` and
     `qa-vNN-mix.wav`.
2. The creator plays the cut over lanes for clips, words, graphics/captions and earlier notes. He presses M, or drags across a
   stretch, and types a note.
   - Each note lands in `edit/notes-ledger.json` through `notes_ledger.add_note`, as a range note when he dragged.
   - Every existing gate (`python3 -m tools.editing.longform.notes_ledger verify`, `tools.editing.longform.qa_gate`, the cut reviewer) sees these notes exactly like notes
     given in chat.
   - Record his watch itself with `python3 -m tools.editing.longform.notes_ledger watch` as before.
3. Mirror the notes into a Claude Doc so they are visible in Claude:
   - Run `python3 -m tools.review.cuts.cut_player doc-md <project> vNN`. Create or refresh the doc `Cut notes · <project>` (Docs `batch`; load
     the Docs guide first).
   - Record it with `python3 -m tools.review.scripts.script_doc link <project> --surface cut --doc-id ID --url URL`.
   - Refresh the table after each `fixed`, `verify` or `accept`.
   - A comment the creator leaves on a row is recorded as a new note (`python3 -m tools.editing.longform.notes_ledger add`) and answered in its thread.
   - The ledger stays the record; `tools.editing.longform.qa_gate` never reads the doc.

Notes and anchors follow `../../references/review-note-contract.md`. Stop the server when the watch is done.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `rough_cut_approved` when the creator approves the cut (`--sid-said` with his words): `python3 -m tools.pipeline.phase advance <VID-project> --to rough_cut_approved --by review-video-cut`
