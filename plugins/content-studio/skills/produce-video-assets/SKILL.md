---
name: produce-video-assets
description: Produce, render, validate, register, search, and promote governed YouTube media assets using the channel's reusable brand components and shared library. Use after visual-direction approval for A-roll, screen recordings, practical B-roll, generated media, captions, audio, or registering and promoting approved HyperFrames renders and B-roll. New motion graphics (animated text cards, titles, maps, numbers, charts, callouts, post cards, transitions) are made by make-motion-graphics, and explainer pages and diagrams by design-explainer-motion; this skill produces ingredients and registers or promotes finished media. Do not assemble the timeline, invent channel-wide branding, design or build a new motion graphic, bypass asset approval, package, or publish.
---

# Produce Video Assets

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Turn an approved visual plan into traceable media without changing the channel identity locally.

## Preconditions

Read the video project rules, manifest, locked script, approved visual plan, Content Creation Area pointer, active brand source, channel asset registry, `plan-video-visuals/references/visual-production-contract.md`, `references/episode-asset-ontology.md`, `references/media-library-contract.md`, and—when producing music or sound effects—`references/audio-production-contract.md`. For camera footage, resolve AV-001 from the registry, load its external `capture-preset.json`, and create an episode-local capture plan from `assets/a-roll-capture-plan.json.template`; never substitute prose defaults from this skill for the active preset. Require the manifest's script and visual-direction approvals plus a completed media-library search before full production. For an explanatory motion scene, also require an approved `design-explainer-motion` concept, motion proof, and validated motion-scene file. Run `python3 -m tools.motion.explainer.validate_motion_scene --production`; route unbound scripts, stale profiles, invalid timelines, and unresolved creative design back instead of rendering them literally.

## Workflow

1. Reconcile the visual plan and sheet with manifest scenes. Run `python3 -m tools.pipeline.validate_episode <VID-project> --stage visuals` before rendering. Run the media-library production-gate audit; surface missing search receipts, unresolved library versions, missing sources, duplicate asset IDs, unclear ownership, or conflicting status before rendering.
2. For each scene, confirm the viewer question, evidence, primary visual owner, required inputs, aspect ratios, and acceptance check.
3. Reuse the approved channel component when one exists. If a reusable component is missing, route that gap to `build-channel-brand`; do not invent a video-local substitute.
4. Produce with the assigned owner:
   - New motion graphics (titles, text cards, maps, numbers, charts, callouts, post cards, UI framing, transitions) are made by `../make-motion-graphics`, and explanatory pages, diagrams and mechanism sequences by `../design-explainer-motion`; both build and render in HyperFrames (the main motion renderer) with their own styleframe gate, checks and graphics bank entry. This skill does not design or build them: it produces ingredients and registers or promotes finished media (step 11). A missing graphic goes back to `make-motion-graphics` with the creator's words, the beat, placement, aspect and cue.
   - Reusable channel identity overlays (title cards, lower thirds, chapter breaks, end screens): render via HyperFrames (`make-motion-graphics` or `tools/assets/brand/editorial_titles.py`) using the episode's pinned design profile.
   - 9:16 sketchnote pages and top panels for Shorts: the approved sketchnote-9x16-v1 kit in `tools/motion/explainer/assets/sketchnote-9x16-kit/`. Create each page with `python3 -m tools.motion.explainer.new_short_page <VID>/assets/motion/<id> --kind full|top-panel` (it copies the kit so approved pages never change), render and mix with `tools.motion.explainer.build_short_page`, and pass `tools.motion.explainer.check_short_page` (frame 0 full, labels at least 64 px, SFX logged, caption band and panel zones clear) before review. The styleframe gate in `design-explainer-motion` comes first; never render a page straight from a one-line idea.
   - Editorial-style Short scenes are built inside `compose-editorial-short`; produce only their ingredients here (captures, stills, generated mood shots within the plan's approved `generation_budget`, never as evidence).
   - Image generation for text-free ingredients using supplied references.
   - Screen recording for authentic product behavior.
   - Camera and audio capture for A-roll and practical footage.
   - `make-avatar-video` for presenter plates (the creator's twin lip-synced to his trained voice or his own recording); this skill composites the approved plate but does not choose the identity, voice, consent, or provider budget (`manage-presenter-avatar` owns those).
   - Provider adapters for character animation, localization, enhancement, or specialist media generation stay behind the unified provider layer (`tools.generation.generate`); never route episode production into a second competing system.
   - For channel-branded episodes, emit versioned outputs under `b-roll/channel-kit/rNNN/` and never overwrite existing outputs. Reconcile the selected versioned receipt into the episode manifest after review.
5. Keep reusable editing, HyperFrames, rendering, and validation logic in the owning families under `tools/`. Keep episode-specific source ingredients, generated renders, large media, and exports in the video project's gitignored media locations. Name and register every new or materially revised episode file using `episode-asset-v1`; do not use `final`, `new`, `latest`, approval language, or dates as revision substitutes. Use the configured coding root only if a renderer becomes an independently deployed product or repository. Record pointers in the manifest. Generation route: images and video go through the one provider layer, `python3 -m tools.generation.generate` (`menu` shows what is usable and what it costs, `quote` prices one call, `run` makes it, `compare` makes the same prompt on several models for the creator to pick). The model comes from the config's default for the video type, then the visual plan's `generation_budget` item, then the model the creator names; never pick one by name from a skill page. A picture that shows the presenter goes through the thumbnail likeness pipeline instead. The media MCP's `image_generate` and `video_generate` are retired (a hook denies them); its audio tools still stage output in the gitignored `<inbox>/generated-media/`, which is never the asset's home. Copy each kept file into the project, log it with its `source_copy` path in the folder's `generation-log.json`, and follow the staging folder's README.
6. Add exact text, logos, filenames, product UI, and evidence deterministically after generation.
   - A-roll is not production-ready merely because the preset exists. Require the exact camera, lens, picture profile, microphone, room notes, one ungraded test clip, and the creator's visual approval before locking a camera transform or grade.
7. Validate resolution, aspect ratio, safe zones, font loading, contrast, motion holds, audio, source fidelity, and small-screen legibility. Check 9:16 behavior when a vertical derivative is planned.
   - SFX on motion pages: no sound on handwriting or pen strokes; soft hits only where something lands, each mixed 9 to 14 dB under the beat's narration peak and logged per event (file, time, level, reason, measured bus peak) in the page's `renders/mix-report.json`. Render the SFX bus separately from the picture; narration is added at assembly. Use the kit's credited SFX set; a new sound needs its source and licence in the kit's `sfx/CREDITS.md`.
   - For audio, preserve stems, exact cue timing, source or provider provenance, rights, 48 kHz/24-bit masters, checksums, and measured true peak. Use `tools/assets/audio/audio_asset_pipeline.py`; a collection-level credit without per-file provenance blocks donor-library copying.
8. Classify every real asset as `episode-only`, `library-candidate`, or `shared-library`. A shared asset must resolve to an approved immutable library ID/version and record an episode-specific reuse reason. Do not promote implicitly.
9. Update the manifest's canonical scene, asset, and render-output records,  New records require `naming_contract`, `lifecycle_status`, revision or take, role, aspect ratio, and primary selection. Do not let the sheet independently approve work.
   - Resolve and checksum `design_system.source`, compile its disposable runtime projection, and record the exact profile, release, and SHA-256 in the receipt. Never pull design values from skill prose.
   - Reconcile `brand_runtime.status`, `brand_runtime.verified_script_sha256`, the receipt path, and all rendered component asset IDs. A brand receipt is invalid after the locked script hash or selected design-system hash changes.
   - Run `python3 -m tools.pipeline.validate_episode <VID-project> --stage production` after the brand receipt and asset batch are reconciled. Do not hand off to editing until it exits successfully. Its timing, integration-pass, and dependency requirements are owned by `narrate-and-integrate`: route there after the first assets exist and before scaling the remaining batch.
10. Render the smallest useful review sequence first. Full-resolution or separately billed generation requires the normal cost and approval gates.
11. When the creator approves a candidate for channel reuse, copy—not move—the master using `python3 -m tools.assets.manage_media_library register`, verify its checksum and record, rebuild generated catalog/usage views, and update the manifest promotion review. Never overwrite a registered version. Log the promotion in the graphics bank with `python3 -m tools.motion.explainer.graphics_bank promote <VID> <item> --library-id <id> --sid-said "<his exact words>"`.
12. Reconcile the active surface before stopping: select one current primary per scene/role/aspect, move superseded, rejected, and historical-only artifacts under `_archive/`, preserve receipt-bound paths with explicit aliases rather than duplicate binaries, and write a checksum-bearing cleanup manifest. Run the production validator after cleanup. Route episode assembly to `edit-youtube-video`; do not create or approve the rough cut yourself.

## Boundaries

- Do not change a locked script or visual direction to make production easier.
- Do not fabricate product behavior, personal experience, sources, quotations, or metrics.
- Do not spend paid generation credits without explicit cost approval.
- Do not publish, upload, schedule, post, or send.
- Do not store credentials, private provider payloads, or unapproved likeness references in prompts or library records.

## Resources

- `references/media-library-contract.md`: canonical search, record, version, promotion, usage, and gate contract.
- `references/episode-asset-ontology.md`: episode-local naming, lifecycle, primary-selection, alias, archive, and cleanup contract.
- `assets/media-library-record.json.template`: approved reusable visual-asset record template.
- `assets/audio-library-record.json.template`: approved reusable audio/SFX record template.
- `assets/a-roll-capture-plan.json.template`: episode-local plan that resolves the active external AV-001 capture preset without baking camera or brand values into the skill.
- `tools/assets/audio/audio_asset_pipeline.py`: deterministic sonic-identity synthesis, soothing paper-settle refinement, technical validation, and donor-library audit.
- `tools/assets/audio/index_audio_folder.py`: index of the creator's own music and SFX folders (loudness, SFX onset/peak/end, his verdicts, a rights note per file) at `<banks>/media-library/ssd-audio-index.md`. An index, not approved library assets.
- `<banks>/media-library/audio-verdicts.json`: the creator's music, SFX and voice verdicts in his words; the SFX kit in use.
- `tools/assets/manage_media_library.py`: deterministic search, non-overwriting registration, manifest audit, and generated catalog/usage rebuild.
- `python3 -m tools.assets.brand.editorial_titles SPEC WORKDIR`: "Editorial serif" title overlays (day, name, open, end) as transparent ProRes 4444 via HyperFrames; made for the family vlog (see edit-youtube-video, "Personal vlog / family edit").
- `python3 -m tools.assets.make_cutout IN OUT [--stroke] [--shadow]`: local Apple Vision subject cut-out of a photo or generated image (used for meta-muse objects).
- `tools/assets/brand/render_editorial_cards.mjs SPEC OUTDIR [--png]`: editorial cards from the active design system; an older utility, not wired into the current workflow.
