---
name: narrate-and-integrate
description: Establish timing authority from the creator's scratch narration of the locked script, then prove the edit grammar with one representative integration-pass render, recording every dependency between script, narration, assets and render. Use after script lock when the video needs scratch narration, word-level timing, or a timing map; when asset production has started and the production gate reports scratch_narration_missing, integration_pass_missing, or dependency_graph_missing; or when the creator asks for an integration pass, a representative edit, a vertical slice, or dependency lineage. Do not write or change the script, design motion, produce assets, cut the full video, or approve on the creator's behalf.
---

# Narrate and Integrate

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Own the production gate's three timing-and-integration requirements: `timing_authority`, `integration_pass`, and `dependencies`. Every write goes through `tools/audio/narration/manage_timing_integration.py`, which hashes the exact files and replaces only the manifest blocks this skill owns.

Paths below are relative to this skill's folder. Plain `python3` works; the script re-runs itself under the workspace `.venv`.

## Part A: timing authority (after `script_locked`)

1. Confirm `script.locked: true`, `approvals.script` approved, and that `script.sha256` matches `script.md`. If the script is unlocked, stop and route to `write-video-script`.
2. Ask the creator to record a scratch read of the **entire** locked script into any microphone or phone, at his natural delivery pace. The read is for timing, not for broadcast. Save it inside the project as `assets/narration/scratch-narration--full-script--na--r001.wav` (any audio format ffmpeg reads; bump `r00N` for each new take, never overwrite a take).
   - Synthetic narration is opt-in only: the creator must ask for it. Use his ElevenLabs professional voice clone (never the HeyGen PVC: rejected 2026-11-17): `python3 -m tools.presenter.voice.presenter_voice --preset natural --text-file <paragraphs> --out-dir <dir> --check` (run via your workspace secret wrapper (or `cs keys`); presets in `voice-presets.yaml`), after telling him the character count. The free VoiceStudio clone in the profile's `local_fallback` tier is for throwaway drafts only; it doesn't sound like him. Either way, pass `--synthetic-voice` so the manifest records that the timing is not his pacing.
3. Run:
   ```bash
   python3 -m tools.audio.narration.manage_timing_integration timing <VID-project> \
     --narration <project>/assets/narration/scratch-narration--full-script--na--r001.wav \
     --model ~/.local/share/whisper-cpp/models/ggml-large-v3-turbo-q5_0.bin
   ```
   For footage-led scripts (vlogs) whose only narration is the quoted `**Creator VO:** "..."` lines, add `--narration-source vo-lines` and make the narration file those lines in script order. Spoken numbers and digits compare as equal ("twenty-nine" = "29").
   It transcribes locally (free), extracts the narration from `script.md` (prose under `##` sections; headings, `[bracketed notes]`, comments and `**Label:**` lines are excluded), and compares the two with `tools/editing/longform/compare_transcripts.py`. Word timestamps are `verified` only when missing and unexpected words each stay at or under 3% and no silence exceeds 4 seconds.
4. Exit `1` means the read does not match the locked wording. Show the creator the `operations` in `edit/timing/*.comparison.json`. Either he re-records the passages, or the script needs a change, which goes back through `write-video-script` and a new lock. Never loosen the thresholds to force a pass.
5. On exit `0`, report the duration and record `timing_ready` with `tools.pipeline.phase` (see "Record the phase" below). Never edit `phase` by hand.

## Part B: integration pass (during `asset_production`)

1. Confirm `timing_authority.status: verified` and that the first production assets exist. Confirm the production profile with the creator; the default is `standard`.

   | Profile | Representative window |
   |---|---|
   | `lean` | 45–90 s |
   | `standard` | 90–150 s |
   | `flagship` | 180–300 s |

2. Choose one contiguous window that is the hardest to edit, not the easiest. It must exercise every `integration-pass` rubric criterion: synchronized dialogue, legible evidence, motion that supports the spoken mechanism, captions, scene and layout transitions, a provisional sound mix, and the repeatable edit grammar. Use the verified word timestamps to cut the narration at exact word boundaries. Name the window by script span.
3. Assemble it as a normal edit plan and render it with `edit-youtube-video` (`tools/editing/longform/validate_edit_plan.py`, then `tools.editing.longform.render_cut`, then `tools.editing.longform.verify_render`). Do not build a separate renderer. Missing or failing assets route back to `produce-video-assets` or `design-explainer-motion`. Save the render as `edit/integration/integration-pass--<window-slug>--16x9--r001.mp4`.
4. Write the review form:
   ```bash
   python3 -m tools.audio.narration.manage_timing_integration review-form <VID-project> \
     --render <render> --artifact-id integration-pass-r001 \
     --output <project>/edit/verification/integration-pass-review--r001.json
   ```
   the creator watches the exact render. Fill each criterion's `verdict` and timecoded `evidence` from **his** observations, then `decision` and `reviewed_at`. A model review is never the receipt. Any failed criterion means `changes_requested`.
5. Record it, listing every asset used:
   ```bash
   python3 -m tools.audio.narration.manage_timing_integration integration <VID-project> \
     --render <render> --receipt <receipt> --window "<script span>" --profile standard \
     --asset <asset-id>=<path> [--asset ...]
   ```
   The script refuses invalid receipts, receipts for different render bytes, and windows outside the profile range. `changes_requested` is recorded as such; route the failed criteria to their owning skills, re-render as `r002`, and review again.
6. Only after the creator explicitly approves this exact render in conversation, re-run the same command with `--record-sid-approval`. That sets `approvals.integration_pass: approved`.
7. Run `python3 -m tools.pipeline.validate_episode <VID-project> --stage production`. It must pass before `produce-video-assets` scales production or `edit-youtube-video` starts the full edit.

## Synthetic narration master (fully automated videos)

The creator's rule (2026-10-13): a fully automated video never uses or asks for his real recordings. It uses one continuous cloned voice. Proven on the OpenAI–Hugging Face explainer:
1. **Read.** Generate one stitched read per script beat with `python3 -m tools.presenter.voice.presenter_voice --stitch` (fixed seed; previous and next text and request IDs). Per-line calls sounded like "two different audio types". **One-line voice fix:** once a master exists and one line drifts ("why does my voice change all of a sudden?"), re-voice that line only with `--stitch` and its neighbours as context, then splice it at waveform pauses; never re-voice the whole master for one line (claude-edits v3, 2026-10-19, came out slower and worse than v2). Keep the take, script length and timing the creator did not flag.
1b. **Gate: a read that fails `voice_qa.py` never goes into a cut.** The same PVC and preset give clean takes on some seeds and echoey or hissy ones on others; a failing take is what the creator hears as "not my professional voice" (Yogurt v1, 2026-11-23: "this is terrible how come sometimes the voice is good and sometimes its so bad?", tail 0.277; earlier the agents series v10 at 0.281). Render with `--best-of 2` or more, check every chunk (`python3 -m tools.presenter.voice.voice_qa <dir>`), and re-roll the failing chunks on new seeds (seed 4111 has passed before) until the whole read passes. Dereverb is not a fix for a failing take. A `level_drift` fail (over 8 dB from the first third of the read to the last) means the read fades: reroll the seed, never gain-fix it, and never clear it from a clip listen, which can't show a whole-read fade (How Anthropic began Part 8, #86). `--best-of` rejects a chunk that fades on its own, but a stitched read can fade a little per chunk, so only voice_qa on the whole folder catches it. Separate takes (a slower hook) must pass too and use the same model settings apart from speed and style. If no seed passes, stop and tell the creator before building on it. Re-roll a failing chunk with `--only N` into the read's own folder, never an empty one: the neighbours there are its context, and a chunk read without them came out "gibberish and staticky" at the start of Yogurt v4 (2026-11-24). `--best-of` keeps the lowest echo tail, and hiss between words lowers that number, so it can pick the hissiest take (creator note: check for static at the start of words). Before keeping a take, check its noise floor between words too and prefer the clean one that still passes. Fix a slow take by re-rolling for a faster one, never by time-stretching it: a 13% rubberband speed-up pushed the Yogurt v4 opening from tail 0.251 to 0.259 and the creator heard it at once ("the first hook sounds so much different in the quality, echoeyness"); a stretched take is re-checked with voice_qa like any other.
   **Echo is not the only test (the creator, 2026-12-14, three repo Shorts that passed `voice_qa`: "wrong voice", "no personality").** Before a read goes into a cut, also measure the hook's likeness to his real recordings (ECAPA, `<banks>/presenter/voice-training-audio/`) and its pitch range, and compare them with an episode he approved: Mika and Poki hooks score about 0.83 with 6 semitones; the rejected ones scored 0.72-0.78. The cleanest seed can be the least like him. Use presets from `voice-presets.yaml` only; `story-punchy` is a project-local test, not an approved preset.
2. **Master.** `python3 -m tools.audio.narration.build_narration_master --chunks <dir> --out-dir <assets/audio/master>` trims each chunk, level-matches it to -18 LUFS and joins with 0.55 s gaps.
3. **Dereverb: off by default (2026-11-29).** Mix the plain level-matched master with one peak limiter over the whole file. On the agents series the phrase-by-phrase dereverb was the "static" the creator kept hearing ("my voicr sounds statiky again", "are u using my prfessional voixe? why is therw a static in there?"): on every noted beat it made the voice about 7x more noise-like, took about 7 dB off the highs and chopped the pauses with level drops, while the raw takes were clean (Part 1 v05, Part 6 v04). Fix echo at the take (re-roll, step 1b), not here. Run dereverb only when the creator asks for it after hearing the plain master, and then mix exactly what he heard. If used: `python3 -m tools.audio.narration.dereverb_master <master.wav> <master.dry.wav>`. The PVC carries the room of its training recordings; the creator said it "sounds a bit echoey". The script:
   - runs Sidon phrase by phrase, each with 1.5 s of context;
   - undoes Sidon's 0.2055% speed error;
   - checks every phrase against the original, falling back to the original if a phrase fails;
   - gates the output to the original's silence;
   - caps it at the original's level +3 dB.

   Mix the dry file, but keep the original as the timing clock.
4. **Timing.** `python3 -m tools.audio.narration.align_master <master.wav> <lines.json> <timeline.json>` writes word times from whisper.cpp DTW tokens (`--dtw large.v3.turbo -nfa`), shifted 0.25 s earlier and snapped to voiced onsets (`VOICED_DB` 20). Use it for captions, pops, twin slices and cuts. It got every caption word within about 0.1 s of the voice. The older `-ml 1` times ran up to 1 s off at pauses, and the ElevenLabs alignment was 0.2–0.4 s off.

## Lineage

`python3 -m tools.audio.narration.manage_timing_integration lineage <VID-project>` is read-only. It lists every dependency edge and flags any whose source or target file changed since it was recorded. After any narration re-take, script re-lock, or asset revision, run it; a stale edge means the downstream step must be redone, not re-hashed.

## Boundaries

- Never record narration, choose a take, or approve a render for the creator.
- Never edit `script.md`, motion specs, or assets from here; route to the owner.
- Old takes, renders and receipts stay in place. A new attempt gets a new `rNNN`.
- Phase changes go through `tools.pipeline.phase` ("Record the phase" below); never hand edits.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `timing_ready` when Part A's timing authority verifies: `python3 -m tools.pipeline.phase advance <VID-project> --to timing_ready --by narrate-and-integrate`
- `integration_review` when the integration render goes to the creator: `python3 -m tools.pipeline.phase advance <VID-project> --to integration_review --by narrate-and-integrate`
- `integration_approved` on his approval: `python3 -m tools.pipeline.phase advance <VID-project> --to integration_approved --by narrate-and-integrate`
