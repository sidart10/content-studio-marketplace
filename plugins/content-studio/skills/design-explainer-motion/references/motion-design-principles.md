# Motion design principles

> The consolidated craft canon now lives in `../../make-motion-graphics/references/craft-canon.md`. It merges this file with the camera language and banned list from `motion-brief-format.md`, the style grammars, the lessons files and the 2026-10-18 research, each rule with its source. Read the canon first; this file is kept as written, and a new craft rule goes into the canon.

## Concept before composition

- Start with a causal story: constant → influence → transformation → response.
- Find the visual invariant first. Keep it spatially and materially stable so the audience can compare states.
- Change one meaningful variable at a time.
- Prefer forces, rooms, materials, mechanisms, and transformations over collections of labeled nouns.
- Use one dominant metaphor. Do not combine a bottle, tunnel, UI stack, and factory in one beat.

## Visual storytelling

- Stage the idea so silhouette, direction, scale, depth, and timing explain roles before text.
- Reveal the hidden system through its effect, then expose the cause.
- Show cause before conclusion.
- Build anticipation, action, reaction, and a stable hold.
- Give the scene one memorable visual event: puncture, saturation, compression, collision, branching, alignment, or environmental change.
- Use contrast: stillness versus motion, clean versus conditioned, one path versus another, near versus far.

## Hierarchy and economy

- One primary idea per scene and one focal event per beat.
- One claim and one support idea at most in a frame.
- Typography names or lands the idea; it does not replace staging.
- Every moving element must change attention, state, causality, or emotion.
- Remove decorative motion before adding polish.
- Use negative space as timing and hierarchy, not emptiness to fill.

## Motion craft

- Block timing with holds before refining easing.
- Use the graph editor mindset: deliberate acceleration, deceleration, overshoot, settling, and weight.
- Match motion character to material: paper mounts, light sweeps, fluid flows, mechanical rails snap, heavy objects settle.
- Preserve continuity across cuts with direction, speed, shape, or camera match.
- Use secondary motion only to reinforce mass and environment.
- Apply motion blur, depth of field, grain, and atmosphere consistently; none may reduce comprehension.

## Lessons from the 2026-10-12 bake-off (Shorts and long-form)

The creator called one-pass agent pages "extremely mediocre" and loved the rebuilt Short ("I absolutely love it"). A four-way bake-off (sketchnote, kinetic type, AI frames with video, 3D) showed the gap was craft, not the renderer. These apply to 16:9 pages too:

- **One big hero object per beat.** Half the frame width or more, with mass (a generated object with fill and texture, not a thin line icon). Twelve identical small icons read as grey noise on a phone.
- **Scale contrast is the payoff.** The key thing punches up (about 2.7x) while everything else recedes (dim to about 45 percent, shrink slightly), then a small camera push lands it. A reveal needs a change in size, not just a colour change.
- **Short travel, sharp easing.** Objects move short distances with strong acceleration and deceleration (expo.out slams of about 0.12 s, punch-ups of about 0.34 s, power3.out pushes). Slow fades and back.out bounces read as cheap.
- **Motion locked to sound hits.** Every stamp, click and landing has its own soft hit, mixed 9 to 14 dB under the narration and aligned to the frame. Handwriting and pen strokes stay silent (the creator, 2026-10-13). Silent renders lose the punch.
- **One recurring object or character** carries across beats (the cassette in the voice Short), so the video reads as one story. Reuse it before adding a new symbol.
- **Full frame at 0 s.** The beat's main object is on screen in the first frame and the build adds to it. Never open on blank paper or a lone outline.
- **Phone-size labels.** At least 64 px at 1080 wide (or the 16:9 equivalent in the style's tokens); check at phone size before review.
- **Styleframes before motion.** Two or three stills, pick with a reason, then animate. Pages that skipped this were the mediocre ones.

## Brand and repeatability

- Brand through composition, pacing, material, and intervention logic, not palette alone.
- Reuse motion grammar, not episode metaphors.
- Keep evidence authentic and visually distinct from illustration.
- Test in grayscale and at phone size.
- End on a frame that explains the idea without movement.

## Explanation test

Mute the sequence and hide nonessential labels. A reviewer should still identify:

1. what stayed constant,
2. what changed,
3. where the influence entered,
4. why the result differed.

If not, return to concepting rather than adding labels.

## Worked examples from outside (methods, not looks)

From the Opus 5.5 gallery study (2026-10-21; slugs and details in `../../make-motion-graphics/references/prompt-patterns.md`):

- **The mechanism is the explanation.** A proof staged as a working machine (number wheels, a multiplication belt, remainder dials) where the motion *is* the argument, with the copy locked line by line, one worked example (2, 3, 5, 7, 11, 13 → 30031 = 59 × 509) and a note of what the claim does not mean. Our version: when a line explains how something works, build the thing working (a context window actually filling, tokens actually being sampled), not a labelled picture of it.
- **Simulate, don't illustrate.** A photon's escape from the Sun drawn as a real random walk with real numbers and honest uncertainty, so every frame is true. Our version: where the process has real behaviour (retries, queues, a loop that closes), run it on screen from data or a small simulation.
- **Named grammars for short explainers.** Ten-second pieces each in one declared grammar (3Blue1Brown-style math, an exploded view, an isometric flow, a scale comparison, a timeline), so the style choice is a decision with rules, not drift. Our version: name the grammar in the brief (one of these, or sketchnote/editorial) before styleframes.
