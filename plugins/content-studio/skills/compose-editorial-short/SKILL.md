---
name: compose-editorial-short
description: 'Build an editorial-style vertical Short (visual plan `visual_style: editorial`) as one HyperFrames composition where real material carries the picture (official launch footage, live-captured docs and posts, UI rebuilt from real pages, the creator''s twin or camera) and motion carries the story, then mix narration, music and peak-placed SFX and verify before the creator sees it. Use for editorial Shorts (launch, news, demo, comparison, industry take), talking-head Shorts (one take, the presenter reframed or cut out, one effect per line), or when the creator asks for a Short "like" a reference creator, a motion-led Short, or the Meta-style proof route. Starts from a locked script packet and an approved short visual plan. Do not use for sketchnote-style Shorts or ffmpeg beat assembly (edit-vertical-short), writing the script (write-short-script), planning layouts (plan-short-visuals), gathering footage (gather-broll), or rendering the avatar (make-avatar-video).'
---

# Compose Editorial Short

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

The whole Short is one HyperFrames composition timed to the narration's words, in the editorial 9:16 v1 look: real material is the picture; motion connects it. Built from the Meta Muse Wonder Short (2026-10-12/13), where the creator called blank-page object cutaways "the cheapest motion graphics I've ever seen" and the finished editorial cut "very good" ("no i love this video"). The content lives in a `scenes.json`; `tools/editing/editorial/build_composition.py` owns the look, so a new Short is mostly new facts, footage and cue times.

## Read first

1. The project's `AGENTS.md`, the locked `short-script.json`, the approved `short-visual-plan.json` and the facts sheet.
2. `../design-explainer-motion/references/editorial-9x16-v1.md`: when the style applies, the six scene jobs, the fixed grammar and the generation rule. Brand values: `<brand>/styles/editorial-v1-9x16/`.
3. `../design-explainer-motion/references/motion-brief-format.md`: the six-section brief, camera language and banned list.
4. `references/lessons.md`: what failed on the first Short and why. Every item cost a render.
5. The worked example, read last and only after the plan's fresh choices are written (`DIRECTOR.md` §5): `<projects>/VID-YYYY-MM-example/assets/motion/short/scenes.json` (v4, the published reference: every form in use, with its timing, mix config and master in the same project). Borrow its forms, timing and mix, not its shots or order.
6. `hyperframes-core` before writing composition HTML by hand (timing attributes, media rules, determinism).

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

## Gate

Stop unless the script packet is `locked`, the visual plan `approval.status` is `approved` and its `visual_style` is `editorial` (a sketchnote plan goes to `edit-vertical-short`). A story the creator has not approved is the most expensive thing to build (the Contributor-mode cut was rejected for its story, not its craft).

## Workflow

Read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, with his words as evidence, and a rule there wins over this skill's defaults.

1. **Brief.** Write `assets/motion/<short>/brief.md` from the format file, covering the whole Short, with a picture per beat from real material. Name the material for every beat, then gather what's missing through `gather-broll` (provenance and usage basis per item).
2. **Storyboard first.** One board per beat from the real ingredients with timing and camera notes drawn on (a PIL strip is fine). The editorial look itself is approved, so board only what is new: a form the builder lacks, a generated shot, or a story the creator has not seen laid out. Show him those before building.
3. **Narration and face.** Render lines with `make-avatar-video` / `manage-presenter-avatar` (his Professional Voice Clone on a multilingual_v2 preset, `natural-brisk` for pace; never the retired turbo `light-fast` or any quick clone, the creator 2026-11-11). Twin for 9:16 = the primary landscape look cropped (608x1080 full frame, 1215x1080 to 1080x960 for a split top), never the portrait look. Then `python3 -m tools.editing.editorial.narration_timing <narration dir> --out timing.json`: every cue and caption comes from these word times.
4. **Prepare media.** Crop and re-encode every video for the composition with dense keyframes (`-g 30 -keyint_min 30`, 30 fps, muted); sparse keyframes freeze frames. Pre-trim instead of seeking.
5. **Scenes.** Write `assets/motion/<short>/scenes.json`: one scene per plan beat, each a job in one form (`footage`, `headline`, `bars`, `rows`, `page-zoom`, `cards-split`, `presenter`; fields in the builder's docstring). Cue every entry, highlight, zoom and bar on its spoken word from `timing.json`; take captions from the locked script, phrase-timed, and set `"caption_words"` to the narration `timing.json` (relative to scenes.json): word-by-word captions are the default (creator 2026-10-15), each word lighting up in the accent on its spoken time. When the packet has a spoken ask (`cta.type` comment-question or follow), give the close scene a `cta` pill cued on the ask's first word; it replaces the caption for that line. Highlight rectangles come from `python3 -m tools.editing.editorial.find_text_boxes <capture> --phrase "..."`, never from estimates. The accent is the creator's brand blue `#5B8CFF` in every Short (`theme.accent`, the builder's default; shorts-profile "Colour", the creator 2026-10-20: the Claude orange was "very dull"). Company colours stay on their own logos, and each side of a comparison keeps its own brand colour.
6. **Build.** `tools/editing/editorial/build_composition.py scenes.json --out assets/motion/<short>/build --check`. Media paths are relative to the build folder; the builder copies GSAP and Inter from `tools/editing/editorial/assets/kit/`, refuses gaps between scenes, cues outside their scene, values past a chart's max, more than three rows or cards, a split or presenter video shorter than its scene, footage without a credit, numbers without a source and page zooms without their source, then runs `hyperframes check` and `tools/editing/editorial/check_layout.py`: Chrome seeks the built page every 0.2 s and fails on text blocks that overlap or sit under 24 px apart, and on chips, kickers or the cta covering a line of a page capture (lines from Vision OCR). Fix every error (a contrast flag mid-transition is fine; on a resting frame it is not). After any change to the builder, run `python3 -m tools.editing.editorial.build_composition --self-test`. A story that needs a form the builder lacks goes through `make-motion-graphics` (below), which builds it following the grammar (videos inside untimed wrappers with their own `data-start`, transform and opacity tweens only); add the form to the builder and the grammar's table once the creator likes it.
7. **Render** in the foreground: `python3 -m tools.editing.editorial.render_picture <build> --out <build>/renders/<short>-picture.mp4 [--scratch <scratch-dir>/<job>]` (the render lock and optional external scratch in one command; it runs `npx --yes hyperframes@0.8.124 render`). Never run it beside a music generation (both need the GPU) and never detached (it cancels when the parent session exits).
8. **Frame probe.** Contact sheet of every cut and every planned change (`tools/editing/longform/contact_sheet.py`). Fix before anyone sees it: content stuck in one half, text too small for a phone, captions over the key line, clipped numbers, dead holds over 3 s (collisions and covered page text are the layout check's job; still look). Re-probe only the changed shots.
9. **Music.** Pick from the sound library first: `python3 -m tools.audio.catalog.sound_bank shortlist --rights cleared --style <style> --files [--energy ...] [--bpm ...]` (styles, "Use it for" guidance, BPM and credit lines in `<banks>/sound-bank/catalog.md`; beat times from `tools/audio/catalog/beat_grid.py` for drop alignment; SFX in `sound-library/sfx/<kind>/`). Otherwise reuse a bed from the media library or an earlier Short, or a cloud generator with the creator's go on the cost. Copy credit lines (Incompetech, 魔王魂) into every description and log the pick with `python3 -m tools.audio.catalog.sound_bank use`. Never run ACE-Step or any other music model locally: it hung the creator's laptop (AGENTS.md rule 13). Generate beds in the cloud with `tools/audio/music/fal_music.py` (dry run first for the cost). Extend any bed with `tools/audio/music/extend_music_bed.py`, drop on the first real cut, and record the recipe JSON.
10. **Mix.** `python3 -m tools.editing.editorial.mix_composition --config mix.json` (narration from `timing.json`, music drop alignment, SFX by peak, ducking, -14 LUFS).
11. **Verify.** `python3 -m tools.editing.editorial.verify_short_render <cut> --packet short-script.json --probe <sheet.png>`; it must pass. Listen-check the lowest transcript scores: they are usually a mispronounced product name.
12. **Show the creator** the cut in Video Editor, every time (creator 2026-11-11: use it for every video from now on): record the
    round and put the cut on the artifact ("Review rounds" below, steps 1 and 2), then give him the link with what to
    look and listen for. Then register it in `content-manifest.yaml` (`review_render`), log `memory.md`, and log the Short in the graphics bank (`tools/motion/explainer/graphics_bank.py`). His verdict is his. After the second and later Shorts, note in `references/lessons.md` which forms were reused and which were new.

## Talking-head mode (approved 2026-10-21)

One continuous take (the creator's camera or the twin) with one effect per spoken line, learned from Justyn Berkovits' Claude-edited reels. Effect library, rules and status: `../make-motion-graphics/references/effects/README.md`. The effect code is `tools/editing/editorial/th_effects/` (one module per family of kinds: depth, walls, panels, motion, ui, text and more; real app skins in `tools.editing.editorial.th_effects._apps`); a new kind is a module there plus a spec page in the effects library, and it is done only when `python3 -m tools.editing.editorial.effects_eval --kinds <kind>` passes at both slices (normal headroom and a lean-in; the full run, `tools.editing.editorial.effects_eval` with no arguments, is the library's eval; report in `talking-head-test/effects-eval/`) and the creator has watched it at full speed. Every effect says what its line says; a note on an effect repairs it, never drops it. Approved: "Claude edits my videos" (twin take, rough v06, posted 2026-10-20) and the memory-video passage v14 (the creator's own footage, "Awesome, I like it", 2026-10-21) are its reference cuts. Defaults from the creator's notes: the take stays full frame (no shrink or blur unless an effect needs it: "blurring makes it worse"), the brand blue accent, the serif second voice, sound hits only on big moments (about one per 6 s, never one per card), and ways in and out that ease or dissolve, never snap ("very snappy... cut, cut, cut"). A posted video is never re-made to try a new style; a style the creator shows after posting is studied into the library for the next one.

1. **The take.** Crop to 9:16 (1080x1920, 30 fps, `-g 30 -keyint_min 30`, muted) and keep its audio as a wav. Place the crop from `python3 -m tools.editing.shared.reframe track <source> --start <a> --end <b>` (`crop_expr` gives the ffmpeg crop), which positions it per shot and eases moves inside the take, rather than one whole-clip median that hides a lean-in.
2. **Cut-out.** `npx --yes hyperframes@0.8.124 remove-background take.mp4 -o take-cutout.webm --quality best` (local CoreML, about 6 min for 28 s). Make it from this exact take file: a cut-out made from another version of the take runs out of sync.
3. **Check the take.** `tools/editing/editorial/check_take.py take.mp4 --cutout take-cutout.webm` before anything else; `--fix` writes `.clean` copies. It catches frames of another shot at either end (the v8 test take had a sketchnote page at both ends, and the creator saw them), empty cut-out frames, a frame-count mismatch and a cut-out running early or late (the v8 one ran a frame late, so its hair edge trailed his head). The builder's `--check` runs it too and refuses an unclean take.
4. **Head track.** `tools/editing/editorial/head_track.py take.mp4 --out head.json`; put the summary in the scene's `head` and the file in `head_track`. The builder reads the head top per line (10th percentile of that line's frames): a big word goes behind the head when there is room, and into a paper slab in front, over the hair, when the head fills the top (a lean-in close has no headroom).
   If the optional Wave 2 `make-reactive-effects` skill is installed for hand-reactive effects, run its hand-tracking script and set the scene's `hand_track`.
5. **Clean the cut-out.** `tools/editing/editorial/clean_matte.py take-cutout.webm --out take-cutout-solid.webm --head head.json --take take.mp4` drops specks of the old room, fills enclosed holes, and makes each frame's head oval solid with the take's own colour. remove-background drops window-lit skin: on the v8 take a median 10% of the face (up to 22%) was see-through in 222 of 230 samples, so every fill behind the creator showed through his cheek. Measure before and after with `check_take.py ... --head head.json` (the `holes` block); build only on a cut-out with no face holes.
6. **Word times.** whisper-cli word timestamps on the take's wav, written as `timing.json` (`lines[].words[] {w, t_s}`), set as `caption_words`; captions use the locked script's wording.
7. **Scenes.** One `talking-head` scene: `video`, `cutout`, `head`, `head_track`, optional `punches`, and `effects` cued on spoken words (fields in the builder's docstring). One effect at a time; the lint refuses overlaps, unbuilt kinds, behind effects without a cut-out and words too long for one line.
8. **Storyboard, then build, check and render.**
   - Run `tools/editing/editorial/storyboard.py scenes.json --build build --page` first: one true still per effect at rest in about 20 s. Publish the page for the creator's notes when the story is new.
   - Render only when `--check` passed (check its exit code, not a grep), inside `tools/motion/render_lock.py`'s `render_lock()`. `--check` runs, in order: the take check, `hyperframes check`, the layout check (`tools.editing.editorial.check_layout`, every 0.2 s) and the motion check (`tools.editing.editorial.check_motion`, every frame: jolts, where something at rest moves over 20 px in its first frame and that frame is its fastest, and a take that jumps under a graphic unless an opaque full-frame effect marked `data-covers-frame` hides it). Stills cannot show either; the creator saw both at full speed.
   - Watch the render at full speed before the creator does. Four stills per effect missed every glitch he found on the sampler.
   - Then probe every effect's entry, middle and exit.
   - Try a single effect first with `python3 -m tools.editing.editorial.effect_preview <kind>` (an 8 s slice of the test take, both headroom cases).
   - **A kind modelled on a reference creator's effect is not done until it matches his motion side by side.** Dense frames of his effect first (15 fps), then `tools/editing/editorial/effect_fidelity.py spec.json --out <dir> --page` (his window next to our preview at the same offsets after the cue, the gaps written per effect; the Justyn spec is `<banks>/research/creator-studies/2026-10-justyn-ai/fidelity/spec.json`). Match the three things the first library missed: size (a third to two thirds of the frame width), zone (app UI over the chest when there is room: `th_effects._head.chest_y`, captions step down for it) and travel (things move through space: fall in, rise, tumble, whip). The creator on the first library (2026-10-19): "you didn't end up learning them properly". Passing the checks is the floor, not the bar.
   - Two test beds for previews, in `<banks>/research/`: `talking-head-test/` (the memory-video passage, headroom-heavy) and `talking-head-test-twin/` (the twin take, room under the chin for chest UI): `python3 -m tools.editing.editorial.effect_preview <kind> --test <bed>`. `--voice2 serif --name <variant>` previews the serif second voice beside the default.
   - Scene options: `caption_style: "small"` (face-aware, under the chin), `auto_punch: true` (punches land only where no effect is on screen, 0.3 s clear either side: one under a word behind the head broke the cover). Landing hits go to `build/sfx-cues.json`; mix them with `tools.editing.editorial.mix_composition` (`"sfx_dir"`: the sound library's `sfx/`) before the music bed.
9. **Sound.** Mux the take's wav, then `tools/audio/music/add_music_bed.py ... --under 5 --duck 2` (run with the workspace `.venv` or the analysis venv for numpy).

Automated Shorts use the clone and twin only (shorts-profile.md); the twin path is proven on "Claude edits my videos". The creator's own recorded takes work the same way (the memory-video passage).

**Stage split (Kallaway's layout).** `stage-split` puts the creator in a wide card at the bottom with only his crown over its edge and a dark stage above for a stretch of 7 to 17 s (spec: `../make-motion-graphics/references/effects/stage-split.md`). Its card plays the landscape source the 9:16 take was cropped from (`wide: {src, x0, crop_scale, offset, cut}`; find x0 and the time offset by matching a frame, as for the twin, x 656 at scale 1.778), and its crown comes from a matte made on that landscape slice: remove-background, `tools.editing.editorial.clean_matte`, then `tools/editing/editorial/crown_matte.py` (drops the bright room the matte keeps beside dark hair; the creator saw "this white thing right next to my hair"). It dissolves in and out (`enter: "dissolve"`, the creator's pick 2026-10-21).

**Ending.** A talking-head scene takes the closing `cta` pill (`{text, at, kind: "follow"}`, 1.5 s or more before the end); the reference ending is the playing grid of the creator's Shorts with "Follow for more like this". End the build before any shot change in the take: a passage cut from a long video can run into the next shot, and the last frame is the phone's poster (the memory passage v13 ended on a neural-net drawing). `tools.editing.editorial.verify_short_render` fails `ends_on_another_shot`. **A loop Short** (`write-short-script` rule 39, the loop-shorts experiment): set top-level `"loop": {"final_line_at": s}` in scenes.json; the last scene matches the first (form, take scale), the `cta` pill leaves by the final line (`cta.until`), the mix holds the bed to the end (`tools.editing.editorial.mix_composition` `"loop": true`), and `python3 -m tools.editing.editorial.verify_short_render --loop` (on by default for a loop packet) fails `loop_seam` or `loop_audio`. `--check` also runs the seek-order determinism proof (`tools/motion/runtime/determinism.py`).

**Rendering when the disk is low.** A 50 s render writes about 7 GB of frames. Run it in the foreground (a detached render is cancelled when its parent exits), inside the render lock, and when the internal disk has under about 15 GB free put `TMPDIR`, `HYPERFRAMES_EXTRACT_CACHE_DIR` and `--frames-cache-dir` on an external scratch directory (`<scratch-dir>/<job>/`), render the picture there and copy it back.

## Graphics go through make-motion-graphics

The whole Short is still composed here. A graphic the builder has no form for (a post card, a count-up, a callout, a UI recreation, a chart beyond `bars` and `rows`) is made by `../make-motion-graphics` as a recipe, with its own styleframes for the creator's pick and its own checks. Pass the creator's words, the project, the placement, `9:16` with the panel size, the cue word from `timing.json` and the `editorial-v1-9x16` pack. Sub-composition placement is not wired yet: `tools/motion/runtime/project.py` has no `<template>` mode, so this composition cannot mount its `build/`. Until it can, ask for a `full-frame` card at the panel size rendered as an mp4, or an `overlay` rendered as an alpha webm, and place that render in its scene like any other video. The forms already in `tools.editing.editorial.build_composition` stay as they are.

**Open Source You Should Know (series `trending-repos`).** Its shared scenes (repo card, stars, terminal, the laptop-boundary flow, quote cards, the comment-DM-follow close) come from the series kit, filled from one episode JSON and cued on `timing.json` words: `python3 -m tools.editing.editorial.repo_kit build|check|stills|render|sheet|scenes <kit.episode.json>`. Doc and examples: `<brand>/styles/editorial-v1-9x16/kits/open-source-you-should-know/kit.md`. Only the hook and the episode's one or two mechanism graphics go through `make-motion-graphics`.

## Hook variants (hook tests)

Only when the locked packet has `variants.enabled: true` and `variants.approved: true` (on by default for series Shorts since 2026-11-17, opt-in for others since 2026-10-18). Render the approved master first, then one extra master per variant (`V1`-`V3`) by replacing only the hook beat B1: its narration, captions and the visual under it. Everything after B1 is identical, so keep the same timing from B2 on.
- Narration: render only B1's text per variant on the same voice settings as the master (a hook-only clip, gated by `voice_qa.py` like any take). It is a few seconds of credits per variant; outside a standing OK, the creator's yes on the extra narration comes with his variant approval.
- Name each master's scene-id `<scene>-hook-v1` to `-v3` so the posting guard knows it is a trial master. Each gets its own cut QA and goes through `publish-video` like any master.
Without the flag there is one master.

## Storage

- Composition: `<VID>/assets/motion/<short>/scenes.json` (tracked, the source) and `build/` (generated `index.html`, `assets/`, git-ignored `renders/`). Frames showing the creator's twin stay git-ignored.
- Narration, twin, music: `<VID>/assets/audio/...`, `<VID>/assets/presenter/...`.
- Review cuts: `<VID>/exports/review/<slug>--<short>-rough-vN.mp4` plus `.verify.json` (the Meta test cuts are named `-vN-test`).
- Retiming after one narration line is re-rendered: keep `timing.json` (regenerating it shifts every later line when the new take differs in length); re-render only that line, check it fits its old slot, and retime that scene's cues by hand from the new take's word times (see the Meta v2f entry in its memory.md).

## Review rounds (video editor)

After a rough cut exists, the creator reviews it beat by beat and only the beats he notes are re-rendered (2026-11-11, after
Chase AI's "Beat Review" reel; study in `4-Resources/research/creator-studies/2026-11-references/DfasuYrpeln/`).

1. Record the round when a version's review render is made and verified:
   `python3 -m tools.editing.editorial.beat_review_data snapshot <VID> vNN --how "<what this round did>"` (copies `scenes.json` and
   `mix-short.json` into `<VID>/edit/rounds/vNN/`; the page's "changed last round" is this snapshot against the last).
2. Put the cut on the Video Editor artifact (`../review-video-cut/references/beat-review-artifact.md`; the local
   fallback is `python3 -m tools.review.cuts.beat_review serve <VID> vNN`) and give the creator the link. A beat is one scene of `scenes.json` (b01… in order; the scene id is its stable name). The creator's notes land
   in `edit/notes-ledger.json` with the beat's scene id, and the cue for a sound note.
3. Work the open notes (`python3 -m tools.editing.longform.notes_ledger <VID> status`). He only writes the note (the page has no type menu): read
   it, decide whether it is picture, words, sound or timing, and tell the creator the fix you propose for each note before
   rendering, and change only those scenes or cues on his OK. Locked wording is not edited here: a note that needs
   different words goes to `write-short-script`.
4. Re-render only what changed, into a new picture file:
   `python3 -m tools.editing.editorial.splice_beat beat scenes.json --build <build> --old <old picture> --from <beat start> --to <beat end> --out <new picture>`.
   It widens the beat to the old picture's keyframes, builds `window.html` (`python3 -m tools.editing.editorial.build_composition --window`), renders
   just those seconds, stream-copies the rest and checks that nothing outside the window changed; it renders the whole
   picture itself when the splice does not fit. About 20 s for a 9 s window against several minutes for a full
   render. Beats that are apart take one call each, each from the last call's output. A change that moves a beat's
   length (new narration) shifts everything after it: render the whole picture.
5. Mix (`tools.editing.editorial.mix_composition`; a sound-only change needs only this), `tools.editing.editorial.verify_short_render`, the new `vNN` review
   cut, `python3 -m tools.editing.longform.notes_ledger <VID> fixed <id> --in vNN --how "…"`, then step 1 for the new round.

Sound cues carry a reason as a fourth value (`["ui-pop/…", 53.0, -14, "the cost number lands"]`); the builder writes
one for the cues it places, and you write one for any cue you add, so the Sound tab says why each is there.
The masters rule is unchanged: a spliced picture is a review picture; the master still goes through `tools.posting.promote_master`.

## Boundaries

- Paid steps (PVC characters, HeyGen credits, image and video generations) need the creator's go with the stated cost; generations go through the visual plan's `generation_budget`. Renders are free.
- Generated images and clips are for ideas and mood, never evidence: no generated product UI, headlines, people, logos or numbers; label them "AI-generated" when they could pass as real.
- Never fabricate product UI as evidence, never copy a reference creator's footage or sequences, never publish.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `editing` when the build starts: `python3 -m tools.pipeline.phase advance <VID-project> --to editing --by compose-editorial-short`
- `rough_cut_review` when the verified render goes to the creator: `python3 -m tools.pipeline.phase advance <VID-project> --to rough_cut_review --by compose-editorial-short`
