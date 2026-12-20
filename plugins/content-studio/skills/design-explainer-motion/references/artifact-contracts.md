# Motion design artifact contracts

## motion-brief.yaml

- `beat_id`
- `script_ref`
- `viewer_takeaway`
- `visual_invariant`
- `changing_variable`
- `causal_transformation`
- `result`
- `evidence_classification`
- `emotional_job`
- `format_targets`

## concept-board.md

For each of three routes:

- concept name
- dominant metaphor
- invariant
- visual transformation
- opening, reveal, peak, and landing frames
- memorable event
- evidence treatment
- renderer hypothesis
- risks
- links to rough visual frames

Text without rough visual frames is incomplete.

## styleframe-manifest.yaml

- `scene_id`
- `concept_id`
- `frame_role`
- `asset_ids`
- `evidence_labels`
- `text_budget`
- `brand_kernel_version`
- `review_state`

## timeline-manifest.yaml

- `scene_id`
- `audio_ref`
- `duration`
- `beats`
- `hold_points`
- `transition_in`
- `transition_out`
- `reduced_motion_behavior`

## motion-scene.json

Must validate against `tools/motion/explainer/assets/motion-scene.schema.json` and include:

- scene, template, and component-family identity;
- pinned design-system profile, release, source, and SHA-256;
- exact script source range and selected-text SHA-256;
- invariant, changing variable, causal transformation, and result;
- renderer duration, stage, aspects, and reduced-motion requirement;
- exact typed scene inputs;
- named motion-primitive events with target and narrative job;
- stable landing frame;
- evidence classification and disclosures;
- landscape and portrait strategies plus type-size floors.

`proof-unbound` is permitted only for concept exploration. Production rendering requires a complete script binding and `approved-for-render` or `locked` status.

## reusable-package-receipt.json

- renderer source and commit or package version;
- design profile source, release, and SHA-256;
- normal-motion proof paths and checksums for every required aspect;
- reduced-motion proof paths and checksums whenever the scene requires them;
- three topic-swap proof paths, including one maximum-copy stress case;
- font, texture, and reusable-ingredient provenance receipt;
- deterministic checkpoint command and matching hashes;
- template-validator receipt;
- Gate 3 reviewer dispositions and unresolved tickets.

A reusable package cannot pass Gate 3 from a successful hero render alone. Missing reduced-motion media, topic swaps, provenance, or deterministic checks make the package `unverified`.

## qa-report.md

- gate
- reviewer role
- artifact reviewed
- dimension scores
- vetoes
- revision tickets
- disposition: `failed`, `unverified`, `approved-for-next-gate`, or `production-ready`
