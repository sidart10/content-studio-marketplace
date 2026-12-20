# Audio production contract

Use this contract for generated, recorded, retrieved, or imported music and sound effects.

## Ownership

- `build-channel-brand` defines the reusable sonic identity and approval state.
- `produce-video-assets` creates or imports audio, captures provenance, and validates masters.
- `edit-youtube-video` places cues and mixes dialogue, music, ambience, and SFX.
- `review-video-cut` judges intelligibility, timing, repetition, and delivery quality.

## Required record

Every audio asset or cue must record:

- stable asset and cue IDs;
- scene and script beat;
- role: `music`, `sfx`, `ambience`, or `room-tone`;
- exact timeline start, source range, gain, and fades;
- sync target and whether timing follows an onset or an energy peak;
- owner or creator, source, source URL when external, rights status, license, and attribution;
- provider/model/seed/prompt and disclosed cost when generated;
- immutable SHA-256 and measured technical metadata.

Use `assets/audio-cue-sheet.json.template` for episode planning. Never write a cue simply because a
transition exists; every cue must serve the script beat and visual event.

## SFX library intake

An external pack is not reusable merely because a repository calls it free. Before copying any
binary, require a per-file source URL or durable source identifier, creator when supplied by the
source, license name and URL, permitted channel/commercial use, redistribution consequence, and
checksum. A collection-level credit without per-file provenance fails intake.

Keep unapproved candidates in the source project. Promote only creator-approved masters through the
shared media-library contract. Do not copy a donor repository's code, prompts, or distinctive
taxonomy when functional requirements can be implemented natively.

## Placement and mix rules

- Dialogue is the primary program layer.
- Music and sustained ambience duck under dialogue; effects use explicit conservative gain.
- Hits and clicks align their onset to the visual event. Risers and swells align their peak.
- Preserve natural decay unless the script requires an intentional hard interruption.
- Use silence during dense explanation. One cue per beat is the normal ceiling.
- Test phone, laptop, headphones, and mono; repeat identity cues ten times.
- Place soft transition sounds (wooshes, paper, slides) so their **envelope peak** lands on the frame where the picture changes: cue start = event frame - peak seconds x fps. Placing by file start made the memory video's page sounds land 8 frames late. Peaks for the creator's folder are in `<banks>/media-library/ssd-audio-index.md`; `tools/editing/longform/sfx_peaks.py` measures any other file.
- No sound when a page returns to A-roll; rotate a few soft wooshes for page-ins; one slide sound mid-dissolve for page-to-page (the creator's verdicts, `creator-audio-verdicts.json`).
- Music: only tracks the creator marked approved in `creator-audio-verdicts.json` go on a build (`tools.editing.longform.episode_pipeline` stops otherwise). The duck looks ahead 0.2 s and holds through pauses under 0.8 s, so the bed is already down when the first word after a cut lands.
- Dialogue processing runs on the continuous source recording before cutting (the first words after a cut otherwise sound different), and afftdn's 1200-sample delay is removed so lip sync holds.

## Deterministic commands

Create original local AV-002 auditions without a provider call:

```bash
python3 -m tools.assets.audio.audio_asset_pipeline synthesize-sonic-logo \
  --output-dir <channel-project>/assets/audio/sonic-identity-v0.2
```

When the creator selects the paper-settle direction but requests a softer revision, create a controlled refinement family rather than restarting the concept search:

```bash
python3 -m tools.assets.audio.audio_asset_pipeline synthesize-soothing-paper \
  --output-dir <channel-project>/assets/audio/sonic-identity-v0.3-soothing-paper
```

This family must use muted material contact, no notification-like tick, no pitched resolve, and no late tail bump. Keep each refinement in proofing until it passes listening and repetition review.

Verify the generated or imported manifest:

```bash
python3 -m tools.assets.audio.audio_asset_pipeline verify \
  --manifest <audio-dir>/sonic-identity-manifest.json \
  --report <audio-dir>/audio-validation.json
```

Audit a donor SFX directory before copying it:

```bash
python3 -m tools.assets.audio.audio_asset_pipeline audit-library \
  --library-dir <candidate-sfx-dir> --report <project>/audio-donor-audit.json
```
