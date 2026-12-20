# Motion brief format

> The consolidated craft canon now lives in `../../make-motion-graphics/references/craft-canon.md`, including this file's default camera language and banned list (sections 5 and 11 there). This brief format still applies as written; when the canon and this file differ on a craft rule, the canon is the current one, and a new craft rule goes into the canon.

Write this brief before any motion code, for a whole sequence (a Short, a long-form chapter, a launch sting). It is the prompt the building model works from. Distilled 2026-10-12 from the most polished entries in the Prompt Motion gallery (analysis: `<banks>/research/creator-studies/2026-10-promptmotion/analysis.md`) after the creator rejected blank-page cutaways as cheap.

It sits above the per-beat `assets/motion-brief.yaml` (each beat's takeaway, invariant and causal change): this brief owns the sequence's look, material, timing and build; the yaml still owns what each beat must explain.

**Principle:** constrain facts, assets, brand tokens and timing; do not constrain the motion vocabulary. The model's taste is the asset. Never hand it a kit of pre-made pop/slam verbs and a fixed layout to fill in. For a Short, the chosen style's grammar (sketchnote-9x16-v1 or editorial-9x16-v1) overrides this file's defaults and banned list where they differ.

## 1. Inputs

List what the sequence needs and where each comes from. Ask the creator only for what cannot be found or defaulted.

- Locked script lines and narration audio (the creator's recording or the PVC voice) with word times.
- Presenter footage: the creator on camera or the twin (`presenter-profile.yaml`).
- Real material: official logos (logo kit), the product's real site, docs and UI (capture with gather-broll), official launch footage, licensed stock clips.
- One licensed music track with a clear drop (record the licence), or "no music" stated deliberately.
- On-screen facts with their source (facts register).

Never substitute placeholder cards, generated UI or toy objects for real material that exists.

## 2. Direction

- One-line feel (e.g. "keynote-clean, light", "editorial print", "dark product film").
- Palette and type from the active brand profile, plus at most one accent. One type family.
- Camera language (default below) and any exception.
- Banned list (default below) plus episode-specific bans.

### Default camera language

- Every shot enters already moving (exponential ease-out) and leaves on an accelerating move, a whip or a blur ramp. No cut on a still frame unless the hold is the point.
- Motion blur follows speed and direction on every fast move.
- Prefer match cuts and object continuity across shots; measure positions at runtime to match.
- Overshoot only where a physical object would have it; never as the default ease.
- One idea per shot, generous negative space, numbers count up, type lands word by word or with masked reveals.

### Default banned list

Shockwave rings, particle bursts, RGB split, camera shake, lens flares, neon glows, grid floors and grid-paper backgrounds, flashing backgrounds, bouncy back/elastic easing as a default, crossfades, frozen frames, stock UI kits, placeholder cards, beige "artsy" texture, eyebrow labels, clip-art or toy 3D objects floating on empty backgrounds, Math.random.

## 3. Structure

- Story as numbered scenes, each with its script words, what is on screen (A-roll, footage, UI, type, graphic over footage) and its job (hook, proof, mechanism, turn, payoff).
- Timing on a grid: narration word times, and the music beat grid (BPM, downbeats, drop) when there is music. Cuts on downbeats or on stressed words; UI hits on beats.
- For Shorts: something changes at least every 2 s, presenter or footage under most graphics, payoff before 3.5 s.

## 4. Build

- Renderer: HyperFrames, the studio's main motion renderer; Three.js inside it for real 3D. (The best entries used HyperFrames or HyperFrames; here HyperFrames is limited to the July Core Video Kit components.)
- Deterministic: every frame is a pure function of time (no timers, CSS animations or randomness).
- Real video enters as decoded frames or framework-owned media, never screenshots of video.
- Rebuild UI as live components from the real product (copy, colours, logo traced to SVG) instead of pasting flat screenshots, so parts can animate.
- Sound: one quiet effect per appearing element, placed by its peak (`tools/editing/longform/sfx_peaks.py`), music ducked under narration, -14 LUFS.

## 5. Gotchas

Record traps as they are learned. Current list: opacity or filters on a preserve-3d element flatten it (fade a wrapper); text inside an element mid-scale fails contrast checks transiently (check at rest); captions need their own band clear of graphics; licensed audio only.

## 6. Start and finish

1. Gather inputs, then show the creator a timed storyboard (frames or a strip) before writing code.
2. Build at full effort; prefer one continuous sequence over isolated pages.
3. Before showing the creator: render, probe at least 20 frames plus every cut, and fix clutter, overlaps, unreadable text, dead frames and rushed holds. Compare side by side with the reference frames; if it would not sit next to them, it is not ready.
4. Label what you show plainly (proof, rough cut, final).
