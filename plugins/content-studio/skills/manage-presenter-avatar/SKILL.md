---
name: manage-presenter-avatar
description: Govern, voice, render, and review a synthetic presenter plate for YouTube using the creator's ElevenLabs professional voice clone and HeyGen digital twin (via `HEYGEN_API_KEY` REST or local `heygen` CLI). Use when asked to add, retire or change an avatar look, voice or delivery preset, record or check consent, update presenter-profile.yaml tiers and IDs, run the HeyGen preflight, check credits or billing route, or maintain the reusable presenter identity. Paid renders need disclosed credit cost and approval; a synthetic voiceover in a published video is a per-video call. Do not use for rendering avatar videos or voiced lines from approved copy (make-avatar-video), ordinary A-roll, full branded scenes, intros, diagrams, script writing, photo avatars, or autonomous paid generation.
---

# Manage Presenter Avatar

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Create a reusable presenter ingredient without letting the provider become the channel's design system.

This skill owns the registry (`presenter-profile.yaml`), consent, voice presets and provider preflight. Rendering approved lines into avatar clips belongs to `make-avatar-video`, which reuses the tools in `tools/presenter/`; the pipeline below is the reference it builds on.

## Authority and required reading

Read, in order:

1. the presenter profile (`presenter-profile.yaml`), `voice-presets.yaml` and `voice-clone-runbook.md` in `<banks>/presenter/`, and the channel asset registry (`brand-asset-registry.yaml`);
2. the episode manifest, locked `script.md`, approved visual plan, and target scene record;
3. `references/presenter-avatar-contract.md`;
4. `heygen <command> --help` and `--request-schema` for any CLI call whose fields you have not used before.

The presenter profile owns identity decisions and creator verdicts; this skill does not change them. The CLI's own help and request schema are the provider authority. If they conflict with this procedure, stop and report the drift.

## Working pipeline

| Stage | Tool | Default |
|---|---|---|
| Voice | `tools/presenter/voice/presenter_voice.py`: renders on the active professional voice clone configured in `<banks>/presenter/voice-presets.yaml` (`ELEVENLABS_API_KEY` via `cs keys` / configured secret backend) | PVC ID and default preset from `presenter-profile.yaml` / `voice-presets.yaml` |
| Upload | `heygen asset create --file <line>.mp3` (or `HEYGEN_API_KEY` REST API) | returns `asset_id` |
| Lip-sync render | `heygen video create -d '<json>' --wait` (or REST `/videos`) | primary look and engine from `presenter-profile.yaml`, 1080p |
| Download | `heygen video download <video-id> --output-path <file>` | episode's gitignored presenter folder |
| Assembly | FFmpeg | one render per line, hard cuts |

**Script read-along (free, scratch only):** `python3 -m tools.presenter.voice.read_along <project>/script.md` reads a script aloud using the creator's configured local voice clone (on-device, no credits) into `<project>/scratch/read-along/` so the creator can listen while reading a draft. The profile, seed and effect live in `presenter-profile.yaml` `local_fallback.read_along`. It is never narration: audio in a cut or post comes only from the professional clone via `tools/presenter/voice/presenter_voice.py`.

**Training a professional voice:** `python3 -m tools.presenter.voice.voice_training_set audit <files> [--transcribe --terms <banks>/presenter/voice-training-terms.yaml]` measures every file against provider limits, echo, and hiss, and lists covered names and brands; `build … --out <dir>` writes the silence-trimmed upload set. New training audio is recorded in `python3 -m tools.presenter.voice.voice_recorder serve` (local loopback URL in Chrome): recording script on screen, raw 48 kHz 24-bit capture from the creator's configured microphone with browser voice processing off, each take saved into `<banks>/presenter/voice-training-audio/` and measured immediately; earlier takes are kept as `.takeN.wav`. Buying a voice slot and running training require explicit creator approval.

Billing routes: `heygen` (OAuth CLI) bills the creator's configured HeyGen subscription plan; `HEYGEN_API_KEY` REST / `heygen-api` bills the prepaid API wallet. Default to the route configured in `presenter-profile.yaml`.

## Workflow

1. Decide whether the scene actually needs a synthetic presenter. Prefer authentic A-roll when the creator can record it and use an avatar only for an approved narrative or production reason.
2. Run `tools/presenter/avatar/preflight_heygen.py`. It confirms the CLI/API route, voice script, and presets exist without reading a secret or calling the network. Add `--probe` for one read-only account call when verifying login.
3. Reconcile the twin look, voice, and preset from the presenter profile and `voice-presets.yaml`. Never infer consent from a file's existence; check the profile's consent fields and the episode manifest.
4. Resolve the look immediately before use with the `heygen avatar` list or get commands. Treat look IDs as ephemeral. Require completed training, a preview, non-zero dimensions, intended orientation, and support for the requested engine.
5. Copy only the target scene's exact approved words from `script.md`. Split them into lines of about 10 s or less at natural sentence breaks. Do not use `heygen video-agent`, because it may rewrite the script.
6. Voice the lines: `python3 -m tools.presenter.voice.presenter_voice --preset calm-steady --text-file lines.txt --out-dir <dir> --check`. `--check` transcribes each output and diffs it against the input; regenerate any line that reports `DIFF`. Use another preset only when the scene calls for it (`--list` shows them). `performance-sts` takes a rough recording of the creator with `--audio` instead of text.
7. Build a preflight card naming scene and asset IDs, look, engine, voice preset, billing route, data leaving the machine (script text to ElevenLabs, audio to HeyGen), number of line renders, total seconds, expected credits or dollars, maximum attempts, output format, and fallback. Ask for explicit approval of the disclosed budget before rendering. A single-line test may proceed under a budget the creator already approved in this session; anything larger needs a new disclosure.
8. For each line, upload the audio with `heygen asset create`, then render with `heygen video create --wait` using `type: avatar`, `avatar_id`, `audio_asset_id`, `engine: {"type": "avatar_iii"}`, `resolution: 1080p`, and a `title` naming the episode, scene, and line. Request `output_format: webm` with `remove_background` only when the resolved look supports matting. Avatar III replays the twin's training footage from its start, so long renders drift into stretches where the creator looks down; keep each render short. Use Avatar V only when the creator asks, and pin his eyes on the lens in `motion_prompt`, because Avatar V drifts his gaze. Do not use photo avatars; the creator rejected them.
9. Download each render, transcribe it, and diff it against its script line. Join passing lines with hard cuts in FFmpeg. Review exact speech, identity, voice, lip sync, gaze, body motion, crop, alpha edges, and unwanted provider graphics. Reject weak output; do not hide defects beneath the edit.
10. Register the provider, look, engine, voice ID and preset, billing route, scene, consent evidence, credits or cost spent, video IDs, output, provenance, and review status in the canonical episode manifest. Append channel-level tests and the creator's verdicts to the presenter profile as new entries only; the profile stores reusable identity, the manifest stores episode use.
11. Hand an approved presenter plate to `produce-video-assets` for branded HyperFrames composition and then to the normal cut review flow.

## Storage contract

- Channel-level reusable identity, verdicts, and candidates: presenter profile, `voice-presets.yaml`, and the channel asset registry.
- Episode selection and consent evidence: canonical `content-manifest.yaml` scene and asset records.
- Voiced lines and per-line renders: the episode's gitignored media tree, normally `assets/presenter/<scene-id>/`; the joined plate is `assets/presenter/<scene-id>.mp4` or `.webm`.
- Channel tests: `<banks>/presenter/presenter-footage/heygen-tests-*` (gitignored).
- Branded scene render: episode render tree, produced by HyperFrames.

Do not create HeyGen's suggested root-level `AVATAR-*.md` files. They would become a second identity and approval system.

## Non-negotiable boundaries

- No render without disclosed credit or dollar cost and the creator's approval of that budget.
- No likeness or cloned-voice use without explicit consent; a synthetic voiceover in a published video is the creator's per-video decision.
- No script rewriting, implied endorsement, deceptive reenactment, or undisclosed impersonation.
- Never read, print, log, or store API keys or OAuth tokens. Keys come from the creator's configured secret backend (`cs keys set <provider>`, git-ignored `.env`, or OS keychain).
- No new avatars, looks, or voice clones unless the creator asks and separately approves the provider's consent capture.
- No publish, upload, scheduling, or posting.
- HeyGen produces a presenter plate; HyperFrames produces the channel scene.
