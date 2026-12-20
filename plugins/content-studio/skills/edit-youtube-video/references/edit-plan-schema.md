# Edit plan schema

Use JSON so validation and rendering share one deterministic contract.

## Root

- `schema_version`: integer `2`.
- `project`: matching `VID-` project slug.
- `inventory_path`: project-relative inventory path.
- `reference_profile_path`: optional approved project-relative reference profile.
- `output`: width, height, fps, audio requirement, duration tolerance, review path.
- `segments`: ordered base cuts.
- `layers`: absolute-timeline camera, screen, B-roll, graphic, HyperFrames, and Hyperframes renders.
- `captions`: optional registered caption file and treatment.
- `speech_tightening`: optional governed speech-cleanup policy emitted by `build_speech_tightened_edit_plan.mjs`.
- `boundary_refinement`: optional word-end refinement method and policy emitted by `tools.editing.longform.refine_speech_boundaries`.

## Segment

Each segment requires a unique `segment_id`, inventory `source_id`, and bounded `source_in_s` and `source_out_s`. Optional synchronized audio uses `audio_source_id` and `audio_source_in_s` derived from the approved sync map. The assembled start is derived from prior segment durations. Optional `retake_join` (`{"note": "..."}`) marks the cut at this segment's out-point as a deliberate retake join that was checked by listening; it is the only way a join may keep high-band speech before the cut, and the refiner leaves that out-point alone. Optional `boundary_lock` (`["in"]`, `["out"]` or both) stops the refiner moving that boundary, for example when an extension would let in the start of an unsaid word. Version 2 supports only `cut` between base segments; planned transitions belong in registered layers until a future renderer contract implements base-track transitions safely.

## Layer

Each layer requires:

- unique `layer_id`, registered `asset_id`, project-relative `path`, and type: `camera`, `screen`, `hyperframes`, `hyperframes`, `broll`, or `graphic`;
- `timeline_start_s` and `timeline_end_s` inside assembled duration;
- `source_in_s` and `source_out_s` inside the layer source; images may omit the source range;
- `x`, `y`, `width`, `height`, and `z_index`;
- `fit`: `contain`, `cover`, or `stretch`;
- `crop_anchor`: `center`, `top`, `bottom`, `left`, `right`, or corner combination;
- `speed` from `0.25` to `4.0`;
- `opacity` from `0.0` to `1.0`;
- `loop_policy`: `forbid` or `allow`; default and production preference is `forbid`;
- `audio_policy`: `mute` or `mix`, with optional `audio_gain_db`;
- `transition_in` and `transition_out`: `cut` or a fade object with `duration_s`;
- `layout_preset`: optional approved preset from the editing layout grammar;
- `narrative_role`: `proof`, `mechanism`, `evidence`, `example`, `texture`, `reset`, `transition`, `context`, or `speaker`;
- `script_beat`: the spoken beat the layer serves;
- `provenance`: source URL or local source pointer plus creator/owner;
- `rights`: status `owned`, `licensed`, `permission`, `fair-use-review`, or `generated`, plus a note.
- `asset_origin`: `episode` or `shared-library`;
- when `asset_origin` is `shared-library`, `library_asset_id`, positive integer `library_version`, and non-empty `reuse_reason` are required and must match the episode manifest.

`reuse_approved: true` is required when the same exact source range is deliberately reused. B-roll and screen evidence may not rely on implicit loops.

## Duration behavior

The visible source duration equals `(source_out_s - source_in_s) / speed`. If this is shorter than the timeline slot, validation fails unless `loop_policy` is explicitly `allow`. Current looping requires the complete source range so FFmpeg cannot accidentally include frames outside a selected partial range. The renderer never loops a layer merely because a slot is longer.

## Speech-tightening behavior

Use a cut spec with `ranges`, optional `speech_policy`, optional `speech_removals`, and optional `output` overrides. Default policy tightens measured silence of at least `0.85` seconds to roughly `0.36` seconds, uses a `0.005` second join fade, and disables transcript-only filler deletion and automatic exact-repeat deletion.

Broadband silence detection ends cuts inside soft fricatives ("messages", "harnesses"), whose energy sits above 2.5 kHz. Run `tools.editing.longform.refine_speech_boundaries` on every tightened plan. In 10 ms frames, relative to each band's 10th-percentile floor, it moves each out-point later (cap `0.35` s) and each in-point earlier (cap `0.30` s) to the first `60` ms run with broadband below `+9` dB and the 4th-order 2.5 kHz high-pass band below `+20` dB. It pads `60` ms (out) or `50` ms (in) only when a point moved, skips joins between contiguous ranges, and never reaches into another kept range from the same audio source. Boundaries with no quiet run inside the cap, boundaries clamped by a neighbour, and joins still hot after refinement go to `manual_review` in the report; these are usually retake joins.

Every spoken removal labeled `filler`, `false_start`, `immediate_repeat`, or `repeated_phrase` must carry source-verified evidence. The builder rejects an unverified item. Keep output paths generic through `output.review_path`; never hardcode an episode slug in reusable tooling.

## Required validation

- All IDs are unique and all files exist.
- Source cuts and layer ranges remain within inventoried media bounds.
- Output dimensions and fps are positive.
- No join has more than `+20` dB of >2.5 kHz energy over the source floor in the last `40` ms before the cut, unless the outgoing segment carries a noted `retake_join`. Plans with `speech_tightening` or `boundary_refinement` fail when this cannot be measured; other plans record a warning.
- Layer times and rectangles remain inside the assembled output.
- `fit`, anchor, speed, opacity, audio, loop, and transition values are supported.
- B-roll and evidence layers have a purpose, script beat, provenance, and rights record.
- Every layer declares its asset origin; shared-library layers carry an immutable library ID/version and episode-specific reuse reason.
- Exact clip reuse is rejected unless explicitly approved.
- A supplied reference profile exists and is marked approved.
- Hyperframes and HyperFrames files are rendered inputs, never runtime source migrations.
