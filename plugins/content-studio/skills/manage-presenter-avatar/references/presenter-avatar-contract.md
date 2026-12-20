# Presenter avatar contract

## Renderer ownership

HeyGen may produce only the likeness-and-voice presenter plate. HyperFrames owns exact typography, diagrams, citations, reusable channel components, and captions. HyperFrames owns approved cinematic camera and spatial treatments. FFmpeg owns mechanical assembly and verification.

The generated plate is an ingredient, not a finished channel-branded scene. The episode's pinned design profile owns the final styling.

## Stable and ephemeral identity

Store the approved private avatar `group_id` as the stable provider reference. Resolve and preview a current look immediately before generation. Store the resolved look ID only with its episode asset record because looks can change or disappear.

A selectable look must have:

- completed training status;
- a non-empty preview URL;
- non-zero width and height;
- compatible orientation and crop;
- support for the requested engine (default `avatar_iii`);
- matting support when transparent WebM is required.

## Line-per-render rule

Avatar III replays the twin's training footage from its start, so renders longer than about 10 s reach stretches where the creator looks down. Render one line per call, keep each at about 10 s or less, and join lines with hard cuts. Transcribe every rendered line and diff it against its script line before assembly.

## Manifest record

Each presenter insert records:

- `scene_id` and `asset_id`;
- exact `script_source_range` and script hash;
- narrative reason for synthetic presenter use;
- stable avatar group and resolved look;
- voice ID, delivery preset from `voice-presets.yaml`, and the `--check` result for each line;
- likeness and voice consent status plus reviewer;
- provider, CLI version, billing route (`heygen` Creator plan or `heygen-api` wallet), v3 `/videos` route, engine, orientation, resolution, and format;
- HeyGen asset IDs and video IDs for every line;
- data destinations (script text to ElevenLabs, audio to HeyGen) and approved attempt budget;
- credits or dollars actually spent, output path, and provenance;
- identity, speech, lip-sync, gaze, motion, crop, alpha-edge, brand, and disclosure review status;
- The creator's per-video decision on whether a synthetic voiceover may appear in the published video.

Never store credential values. Keys live in the macOS Keychain (`elevenlabs-api-key`, `heygen-api-key`); the CLI's OAuth login lives in its own config.

## Review criteria

Pass only when all are true:

- spoken copy matches the approved script exactly, confirmed by transcription of the voiced line and the rendered line;
- The creator's face and voice remain recognizable and natural;
- mouth motion and body motion do not distract from meaning, and the creator's eyes stay on the lens;
- framing works in the assigned composition safe zone;
- alpha edges hold against the pinned profile's `surface_primary`, `surface_raised`, `text_primary`, and `surface_dark` proof backgrounds;
- the provider added no captions, logos, generic gradients, or visual branding;
- the final composite, not merely the plate, passes the channel brand QA.

## Cost boundary

Preflight, discovery, previews, and `heygen user me get` are read-only. Voicing uses the creator's ElevenLabs plan quota. Each HeyGen render is billed: Avatar III lines on the Creator plan cost about 1 credit per line of 10 s or less (observed 2026-10-11/12), Avatar V and Avatar IV cost more, and the `heygen-api` route draws dollars from the API wallet. Before rendering, disclose the route, engine, line count, total seconds, expected credits or dollars, and attempt ceiling, and get the creator's approval. Approval applies only to the disclosed route, engine, duration, format, and attempt ceiling; recheck the plan and balance before larger renders because observed prices can change.
