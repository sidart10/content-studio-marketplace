---
name: make-avatar-video
description: Render the creator's synthetic presenter speaking exact approved lines — his ElevenLabs professional voice clone (a named delivery preset; never the HeyGen PVC voice, rejected 2026-11-17) lip-synced onto his HeyGen digital twin, one short clip per line joined with hard cuts, every word checked — or lip-sync the twin to the creator's own recorded narration. Use when the creator asks for an avatar video, a talking-twin clip, an AI-voice read in his voice, a pickup line he didn't record, a presenter insert for an episode, or to try a different voice preset, look or engine. Do not use for creating or retiring avatars, looks, voices or presets, recording consent, or changing presenter-profile.yaml (manage-presenter-avatar). Do not write or change script wording, composite the plate into branded scenes (produce-video-assets), cut the long-form edit (edit-youtube-video), use HeyGen photo avatars, or publish anything.
---

# Make Avatar Video

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Turn approved lines into a presenter clip of the creator that he can drop into an edit. The registry decides who and how; this skill only renders, checks and registers.

## Read first

1. `<banks>/presenter/presenter-profile.yaml`: the `primary` voice, avatar and recipe; `secondary` and `local_fallback` options; the `rejected` list (never reuse those).
2. `.../voice-presets.yaml`: the delivery presets (skip any marked `status: retired`) and `default_for_avatar`.
3. `references/avatar-video-options.md`: which preset, look and engine fits which situation, and known engine behaviour.
4. For an episode: its `content-manifest.yaml` and locked `script.md`.

## Workflow

1. **Lines.** Copy the exact words from the locked `script.md`, or use text the creator approved in chat. One spoken line per row in a text file; keep each line to about 10 s (roughly 150 characters) and split at sentence breaks. Never paraphrase.
2. **Choose.** Default to the registry recipe in `presenter-profile.yaml` and `voice-presets.yaml`: default preset (for example `calm-steady`), primary landscape look, configured engine (for example `avatar_iii`). Pick differently only for a reason in `references/avatar-video-options.md` or because the creator asked. Shorts use the primary landscape look cropped to 9:16. Every line in the creator's voice uses the active Professional Voice Clone configured in `voice-presets.yaml` through `tools/presenter/voice/presenter_voice.py`, never a quick or instant clone, stock voice, or retired preset. Say in every report which clone voiced the lines. The script refuses retired presets and rejected or unchosen looks unless `--force-look` is passed.
3. **Estimate and ask.** Run `python3 -m tools.presenter.avatar.render_avatar_lines --lines <file> --out-dir <dir> --dry-run` and tell the creator the clip count, ElevenLabs characters and estimated HeyGen credits. Render only after his go-ahead for that batch.
4. **Render.** `python3 -m tools.presenter.avatar.render_avatar_lines --lines <file> --out-dir <episode>/assets/presenter/<scene-id>` (add `--preset`, `--look`, `--engine`, `--wallet` as chosen). For the creator's own recordings use `--audio-dir` instead of `--lines`; for `performance-sts`, first convert his rough read with `python3 -m tools.presenter.voice.presenter_voice --preset performance-sts`.
5. **Check.** Read `receipt.json`. Every clip must be `completed` with `speech_check` and `video_check` = `exact`. Re-render a failed or mismatched line once; if it fails again, report it rather than hiding it. **One-line voice fix:** when one line's voice drifts, re-voice that line only, with its neighbours' text as context, and keep every other line; never re-voice the whole video to cure one line (claude-edits v3, 2026-10-19: the one-request re-voice ran slower and flatter, and the creator said "what you did before was better"). Look at frames for gaze drifting down, odd mouth shapes or warped hands.
6. **Show the creator** the joined clip (and single lines if he asks). His verdict decides; record it.
7. **Register** in the episode's `content-manifest.yaml`: scene, lines, preset, look, engine, video IDs, credits used, receipt path, the creator's verdict, and whether he approved synthetic voice or avatar for the published cut.
8. **Hand off** the plate to `produce-video-assets` for branded composition or to `edit-youtube-video` for the cut.

## Twin lines cut from a narration master (fully automated videos)

- **Slicing.** Slice each line's audio from the master at real waveform pauses: start in the silence before the first word, end after the last word's tail. Never slice from whisper or ElevenLabs word times. The OpenAI–HF joke clip was sliced 0.25 s late and started mid-word. The creator saw "the first word of that transition" on a frozen face and heard the joke "twice". The re-render cost 1 credit.
- **New take, new sync.** When the narration take under a twin line changes, re-slice the new master and re-render the twin (about 1 credit a clip); never time-warp the old clip onto the new take: the word-warped Part 2 twin ran up to 3x slow and the creator asked "why is it so slow" (2026-11-28).
- **Twin audio.** Drop the twin's own audio. Place the clip by cross-correlating its audio against the master, which gives frame-exact lip sync.
- **Lip sync.** HeyGen sometimes opens the mouth about 0.25 s before a word that follows a short pause. That's in the render, not the placement, and a re-render may not change it.
- **Cost.** Each clip bills at least 1 credit, so batch short lines only when it saves credits.

## Options when the default doesn't fit

- **Real narration** (most authentic): the creator records the lines; `--audio-dir` lip-syncs the twin to them.
- **performance-sts**: the creator reads roughly (phone mic is fine); speech-to-speech gives it his trained voice with his own timing.
- **Avatar V**: livelier generated motion; always pass a `--motion-prompt` that keeps his eyes on the lens.
- **Free drafts only**: VoiceStudio (OmniVoice or CosyVoice 3) via its local API; these don't sound like the creator, so never use them for anything he'll publish.

## Storage contract

- Renders: the episode's gitignored `assets/presenter/<scene-id>/` (per-line `lineNNN.*`, `<scene-id>--joined.mp4`, `receipt.json`). Tests outside an episode: `4-Resources/presenter/presenter-footage/`.
- Identity, tiers and IDs: `presenter-profile.yaml` only (changes go through `manage-presenter-avatar`).
- Episode use, cost and verdicts: that episode's `content-manifest.yaml`.

## Boundaries

- Keys come from the creator's configured secret backend (`cs keys` / git-ignored `.env` / OS keychain); never print, paste or store them.
- No render without the creator's go-ahead on the disclosed cost. Plain `heygen` bills the Creator subscription; `--wallet` bills the API wallet.
- A synthetic voice or avatar in a published video is the creator's decision per video. Never publish, upload or schedule.
- Never use anything in the registry's `rejected` tier (photo avatars, the zero-shot clones, the old ElevenLabs voices).
