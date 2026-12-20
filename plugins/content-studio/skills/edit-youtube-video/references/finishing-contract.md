---
type: reference
description: How to finish a long-form edit for upload (ending and end screen, on-screen facts, captions, chapters, loudness, 4K master, phone copy, final QA), from the AI memory video. Read when an edit is approved and before the master is rendered.
---

# Finishing contract

Finishing starts after the creator approves the cut and graphics. `tools/editing/longform/episode_pipeline.py` does the steps marked (pipeline); the rest are checks. Nothing here uploads or publishes: that is `publish-video`, with the creator's explicit approval.

## 1. Ending
- Long-form default: **stay on his face** (EDIT v23/v23b, the one he chose): hold the A-roll after the last word, end before he blinks or looks away (he flagged 2 s too long), and place YouTube's end-screen elements over the A-roll in Studio. YouTube needs at least 5 s for end-screen elements.
- Do not build the drawn end page (EDIT v21, sketchnote-v0 `templates/end-screen`) for long-form: the creator dropped it on 2026-10-12 (`edit-profile.md`, "Ending"; `design-systems/<brand>/rejected.md`). Ask him only if he wants a different ending.
- Shorts cut down from the video still end on the 2.6 s sketch end card (`edit-vertical-short`, `social-derivatives`).
- Fade the music over the last 1-6 s, after the last word, never under it.

## 2. On-screen facts
- Every number, model name, product claim and URL drawn on a page goes in `<project>/facts.json` with source, `first_party` and the date checked. `tools.editing.longform.cut_qa` blocks a fact without source or date and asks for review when the source is secondary.
- Re-check the numbers on the day of upload: product facts change fast (the memory video's bottle went from 256K to 400K the day before upload). Record the evidence in the pre-publish checklist (`publish-video`).

## 3. Captions (pipeline)
- SRT from the cut's word timings, reconciled with the locked script so names are spelled right (ChatGPT, AGENTS.md, Claude, GrokBot, harness). Max two lines; no em dashes.
- Output `publish/captions/<slug>--en--vNN.srt`. Re-run on every final version: a changed ending changes the last cue.

## 4. Chapters (pipeline)
- From section anchor phrases in the cut's words. The first chapter must be 0:00 and every chapter at least 10 s (YouTube's rules). Output `publish/chapters--vNN.md`.

## 5. Master (pipeline)
- Render the approved timeline: H.265, 4K with Super Scale when the source is 1080p (`resolve-build-contract.md`).
- Two-pass loudnorm to -14 LUFS integrated, -1.5 dBTP, LRA 11, video stream copied. Output `exports/review/edit-vNN--final-4k--yt-level.mp4`.
- Phone copy at 540p for the creator's watch on his phone: `edit-vNN--phone-540p.mp4`.
- The master is refused until `cut_qa` for vNN has no open block flags (`tools.editing.longform.qa_gate`, enforced by the `tools.workspace.hooks.edit_guard` hook).

## 6. Final QA on the master
- `python3 -m tools.editing.longform.cut_qa --render <master>` with `--graphics` for the picture checks at clip edges.
- Loudness and true peak measured on the file, a flash and frozen-frame scan, and video length equal to audio length.
- The creator's full watch of the master (or the phone copy). His approval is the gate; record his words in the manifest.

## 7. Hand-off to publish
- Update `content-manifest.yaml`: the master path and sha256, captions, chapters and the open checks.
- `publish-video` takes over: the pre-publish checklist, music licence in YouTube Studio's Audio Library, Studio fields, and the creator's "send it".


## Dialogue cleanup (proven on VID-YYYY-MM-example-vlog, 2026-10-14)

Agree the strength with the creator from a listening test first: the noisiest dialogue clips (measured: speech-to-floor gap and
floor level per clip), each rendered by Resolve at Voice Isolation 0/40/70/100, level-matched to -20 LUFS and labelled.
Apply per clip with `TimelineItem.SetVoiceIsolationState({"isEnabled": True, "amount": N})`; J-cut lead-ins copy their clip's
setting; leave clean clips and clips without dialogue alone (some place sound keeps a vlog real). Isolation lowers the voice
as well as the noise: after rendering, compare each cleaned clip's speech level (80th percentile of 50 ms RMS over its
transcript segments) with the median of untouched clips and top it up to about 1 dB under (never more than +6 dB per pass).
A loudness comparison against the uncleaned version misleads, because the old level included the noise.
Clean per scene, never per clip (v21 review: per-clip amounts and top-ups made a boat's engine vanish and return at cuts
inside one ride, +21 dB): one amount for every clip of a continuous scene, one level boost for the scene but never past the target for clips already at it, and no amount above
~40 (70 dulled voices). Even then each clip keeps a different leftover floor, so lay a continuous background bed under a
scene with inner cuts: synthesised room tone with the scene's own noise spectrum (average spectrum of the quietest 15% of
frames across its clips, random-phase overlap-add, slow non-periodic drift). Not a looped recording: a 'talk-free' stretch
held a faint voice that then repeated every 2.5 s (v23), short loops tick, and whisper hallucinates words on pure noise so it
can't certify a stretch. Set it at the scene's loudest
leftover floor and at least 4 dB under the original. Check floor steps (25th percentile, 2 s either side) at every cut
into, inside and out of each scene against the uncleaned version.
