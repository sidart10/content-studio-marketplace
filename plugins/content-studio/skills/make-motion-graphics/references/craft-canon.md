# Motion craft canon

The one home for how motion should look and move in this studio: every rule that came out of the creator's verdicts, the style grammars, the lessons files and the research, each with where it came from. Read it before writing a spec card, before styleframes, and again before showing the creator anything. It merges and replaces as the working reference (their files stay as history and keep their content): `design-explainer-motion/references/motion-design-principles.md`, the camera language and banned list in `motion-brief-format.md`, the vocabulary in `after-effects-techniques.md`, the HyperFrames motion and transition rules, `compose-editorial-short/references/lessons.md`, the vlog craft in `edit-vlog/references/{styles/family-v1.md,picture-qa.md,lessons.md}`, and section 4 of `<banks>/research/motion-system/2026-10-18-motion-research-history.md`.

## How to use it

- **Precedence.** The creator's words in the current conversation, then the style pack (its `tokens.json`, `DESIGN.md` and grammar file), then this canon, then HyperFrames and other third-party defaults. Where two rules here disagree, the line says which wins; open conflicts are listed in "Conflicts" at the end.
- **Values live in the pack.** Numbers below say what the approved pieces used and where; when a pack's `tokens.json` sets a value (type sizes, limits, colours), the pack wins and this file should be corrected.
- **Folding a correction.** When the creator names a craft mistake, add one line here with his words and the date, add the probe or check that catches it, and log it with `python3 -m tools.analytics.learnings apply` (AGENTS.md, "Fold corrections in the same turn"; plan, Phase 5 fold rule).
- **Quotes** in double quotes are the creator's words as recorded in the source named. Lines without quotes are rules or paraphrases.

### Source key

| Key | File |
|---|---|
| MDP | `studio-plugin/skills/design-explainer-motion/references/motion-design-principles.md` |
| MBF | `.../design-explainer-motion/references/motion-brief-format.md` |
| AET | `.../design-explainer-motion/references/after-effects-techniques.md` |
| SK9 | `.../design-explainer-motion/references/sketchnote-9x16-v1.md` |
| SKX | `.../design-explainer-motion/references/sketchnote-explainer-v1.md` |
| SK0 | `<brand>/styles/sketchnote-v0/DESIGN.md` |
| ED9 | `.../design-explainer-motion/references/editorial-9x16-v1.md` |
| EDL | `studio-plugin/skills/compose-editorial-short/references/lessons.md` |
| VF1 | `studio-plugin/skills/edit-vlog/references/styles/family-v1.md` |
| VPQ | `studio-plugin/skills/edit-vlog/references/picture-qa.md` |
| VL | `studio-plugin/skills/edit-vlog/references/lessons.md` |
| VTK | `<brand>/styles/vlog-family-v1-16x9/tokens.json` |
| RM | `tools/motion/runtime/forms/route_map.py` (the route-map recipe the creator approved on its styleframe board, 2026-10-18) |
| DESIGN | `<brand>/DESIGN.md` (channel base layer) |
| SP / EP | `.../<brand>/shorts-profile.md` / `.../<brand>/edit-profile.md` |
| REJ | `.../<brand>/rejected.md` |
| HIST | `<banks>/research/motion-system/2026-10-18-motion-research-history.md` (section 4 unless noted) |
| SOTA | `.../motion-system/2026-10-18-nl-to-motion-state-of-the-art.md` |
| IGS | `.../motion-system/2026-10-18-ig-saves-and-reel-breakdowns.md` |
| CRAFT | `<banks>/research/vlog-editing/2026-10-17-editing-craft.md` |
| AUDIT | `<projects>/VID-YYYY-MM-example/research/2026-10-12-shorts-motion-graphics-audit.md` |
| HFM | HyperFrames "Motion that reads premium" (`hyperframes.heygen.com/prompting/motion.md`), as summarised in SOTA 1a |
| HFT | `~/.claude/skills/hyperframes-animation/transitions/overview.md` |
| HFE | `~/.claude/skills/hyperframes-animation/adapters/gsap-easing-and-stagger.md` |
| HFR | `~/.claude/skills/hyperframes-animation/rules-index.md` ("The contract") and `SKILL.md` |
| MAP | `~/.claude/skills/motion-graphics/categories/maps/module.md` |
| sk.js | `.tools/motion/explainer/assets/sketchnote-9x16-kit/page-assets/sk.js` (the approved helpers' defaults) |
| graphics.py | `tools/editing/vlog/graphics.py` *(optional Wave 2, if installed)* |
| O55 | `<banks>/research/creator-studies/2026-10-opus55-videos/analysis.md` and `prompt-patterns.md` here (Opus 5.5 gallery prompts, cited by slug; 2026-10-21) |
| HSD | alchaincyf/huashu-design @798c423 (MIT), `references/camera-language.md` §0, §4.2, §6; review `<banks>/research/tool-reviews/2026-10-21-github-stars/analysis.md` |
| XH | helloianneo/ian-xiaohei-illustrations @4102eb8 (MIT); same review |
| VEX | nicobailon/visual-explainer @5f37886 (MIT); same review |
| M2C | lovisdotio/motion2code @0f00328 (MIT); `<banks>/research/motion-system/2026-10-21-motion2code-review.md` |

## 1. Concept

- **A causal story first:** constant → influence → transformation → response. Show cause before conclusion; reveal the hidden system through its effect, then expose the cause. (MDP)
- **Find the visual invariant** and keep it spatially and materially stable so states can be compared; change one meaningful variable at a time. (MDP)
- **Forces, rooms, materials, mechanisms and transformations** over collections of labelled nouns. One dominant metaphor per beat; never a bottle, tunnel, UI stack and factory together. (MDP)
- **Draw what is said; show the process, not a label.** If the line says agents "piled in", robots walk into the building one after another; never "700 AGENTS PILED IN" beside a static picture. Numbers may be written, but something on screen acts them out. (SKX; SP; the creator 2026-10-11: static objects with labels "isn't explaining the things properly")
- **A story spine before any page:** recurring characters and how they change, the objects each beat inherits, one hero action per beat. A page that could move to another video unchanged is not part of the story. (SKX; the creator 2026-10-12: "everything that you animate should all be put together and make sense in a story")
- **Lists become visuals:** each named item gets its own drawn object or tab as he names it ("completely visual"). Caveats are an on-page asterisk. (SK0; EP)
- **Data is input, never imagined.** Route geometry, mileage, dates, numbers, logos and UI come from real sources. A model will draw the wrong road (SOTA §2.3: the practitioner's first map had the right style and the wrong route). Every on-screen number has a source; every number, model name or limit on a page carries its source and check date. (plan (b); SK0; RM: "Geometry is data")
- **Real material first.** Official footage, real captures, numbers rebuilt from the real page. Never placeholder cards, generated UI or toy objects where real material exists. Generated images and video only for ideas and mood, never as evidence, and labelled "AI-generated" when a viewer could take them as real. (MBF §1; ED9; SP)
- **Code for anything with letters, numbers or geometry;** generated video only for textures, plates and in-betweens, because image-to-video garbles letters. (SOTA, principle 1)
- **Narrative level only** for security stories: behaviour and consequence, never exploit steps, payloads, commands or endpoints, on screen or in page code. (SKX)
- **Explanation test.** Mute it and hide nonessential labels; a reviewer should still say what stayed constant, what changed, where the influence entered and why the result differed. If not, return to concepting rather than adding labels. (MDP)
- **Delete-the-character test.** Remove the recurring character from the beat in your head: if the metaphor still explains the idea, the character is decoration; give it the action (it carries, breaks, waits, gets lost) or drop it. (XH; the creator's own rule "draw what is said" above)
- **Technique follows the job.** Before picking a technique answer: what must the viewer notice first; which influence is invisible; what physical behaviour expresses it; what stays fixed for comparison; does the move explain causality or only busy the frame; can the renderer reproduce it convincingly. (AET)

## 2. Staging

- **Full frame at 0 s.** The beat's main object is on screen in the first frame and the build adds to it; never open on blank paper or a lone outline. (MDP bake-off lessons; SK9 rule 1; SKX) A cut to a near-empty pencil page read as "one of the early transitions are just awkward" (chat+Cowork Reel, 2026-10-18, `VID-YYYY-MM-example/memory.md`).
- **One big hero object per beat,** half the frame width or more, with mass: a generated object with fill and texture or a sticker, not a thin line icon. Twelve identical small icons read as grey noise on a phone. (MDP; SK9 rule 2; AUDIT reasons 2, 4, 5)
- **One recurring object or character** across the video (the cassette, the chip). Reuse it before adding a new symbol; vary how it is drawn per scene where it continues. (MDP; SK9 rule 3; EP "the chip as the recurring symbol"; memory `sketchnote-full-screen-varied-objects`)
- **Scale contrast is the payoff.** The key thing punches up (about 2.7x) while the rest recede (dim to about 45 %, shrink slightly), then a small camera push lands it. A reveal needs a change in size, not just a colour change. (MDP; SK9 rule 4)
- **One memorable visual event per scene:** puncture, saturation, compression, collision, branching, alignment or environmental change. Build anticipation, action, reaction and a stable hold. (MDP)
- **Contrast:** stillness against motion, clean against conditioned, one path against another, near against far. (MDP)
- **Depth planes.** Establish foreground, mechanism space, the invariant object and the result plane (2.5D blocking, parallax that reveals, not drift). HyperFrames' visual spec asks for at least three depth layers listed back to front. (AET; HFM; SOTA 1a visual spec template) Parallax on landscapes only, never on faces. (CRAFT §5)
- **Full screen, not side cards.** "u can cover the whole screen, dont have to just be on the side like that, it doesnt look as nice" (the creator 2026-10-11). Keep the creator on camera for advice and story beats rather than shrinking graphics beside him. (SP; EP)
- **Cutaways sit over real footage,** not on blank paper; the reference creators' A-roll does most of the work. (EDL "Story and direction"; memory `cutaways-need-footage-not-blank-pages`)
- **The page accumulates.** Earlier elements dim (about 0.45, v0 used 0.3) rather than disappear, so the final frame reads as a finished page. Exception: when narration rewinds, layers may empty to outlines and refill. (SKX rule 9; SK0)
- **Pages hand off.** Each beat starts from the last beat's end state (same board, same character); a hard reset to blank paper only at a section break. (SKX rule 2)
- **A blow-up must read as growth.** On "blew up", "exploded", "grew", the hero's visible area must not shrink at the landing. (SKX, b08 of the OpenAI–Hugging Face video, 2026-10-13)
- **Centre everything horizontally,** no fixed left margins: build groups as full-width containers or `left:0; right:0; margin:0 auto; width:fit-content`; centre bar blocks on their longest element and zooms on the content column. (the creator 2026-10-13: "all the visuals need to be properly centered man"; ED9; memory `center-all-visuals`)
- **Text never on text.** Every text element gets its own lane, planned in the brief before code; mark deliberate layering explicitly. (SKX; `tools.motion.explainer.check_page`; `check_layout.py`: overlap or under 24 px held across two samples) Sources sit in a header band, never a floating label over page text. (EDL, Haiku 5.5)
- **Safe zones** (DESIGN; SK9; SKX; ED9):

| Canvas | Keep content in | Notes |
|---|---|---|
| 16:9, 1920x1080 | x 96–1824, y 54–1026 (title-safe); 80 px outer margins on the 12-column grid | at most five mechanism nodes and one active causal route per state (DESIGN) |
| 9:16 full page | art x 96–984, y 220–1360, centred in that area | caption band y 1380–1580 kept empty; no text at x>930 for y 900–1580 (right rail) |
| 9:16 editorial | x 96–984, y 220–1580 | captions bottom-anchored at y 1580; cards end at 1560 (EDL) |
| 9:16 top panel 1080x960 | critical content y 220–860 | seam caption box starts at y 880 |
| Vlog overlays | stamp/chapter box plus 34 px clearance must not touch a print | overlays end with their shot (VPQ; VL v10s-b) |

- **One style for the whole video.** No dark UI screens or other looks mixed in; a single other-style beat needs a `style_exception_note`. Three visual languages in 47 s was one reason the first Short read as mediocre. (SK9 rule 9; AUDIT reason 7)
- **End on a frame that explains the idea without movement,** and every sequence ends in a stable readable frame. (MDP; DESIGN "Trust and accessibility")
- **Frame-probe catches** to fix before review: content stuck in the top half with an empty bottom; docs text too small at phone size (zoom about 2x on the key line); the caption band covering the key line; labels on a filled bar vanishing through blend modes (move them outside); a big number clipped by an end zoom; a count-up showing misleading in-between values; title text colliding with a control in a card. (EDL "Frame-probe catches")

## 3. Hierarchy and economy

- One primary idea per scene and one focal event per beat; one claim and at most one support idea in a frame. (MDP)
- Typography names or lands the idea; it does not replace staging. Text-only pops "just look awkward" (the creator 2026-10-11); pops need a drawing with the words. (MDP; SK0; EP)
- Every moving element must change attention, state, causality or emotion. Remove decorative motion before adding polish. (MDP)
- Negative space is timing and hierarchy, not emptiness to fill. Restraint and negative space are part of the expensive look. (MDP; EDL "What makes it look expensive")
- Combine properties (scale, rotation, blur, colour) only when they tell one story. (HFM)
- One well-orchestrated moment beats scattered effects. (SOTA §2.1)
- **Commit to scale inside the pack's limits.** "Safe designs read as flat: when unsure, models shrink elements" (SOTA, Code2Video benchmark). The fix is a bigger hero and scale contrast, not bigger type than the pack allows (see Type).
- **Device budget (vlogs).** Each device appears once as a signature moment or as a recurring motif with a fixed design, never once in a throwaway way, and never two devices stacked on one shot. (CRAFT §5)
- **Vary the form per job** so the third Short does not look templated; the reusable layer is the scene job (source, show, compare, change, structure, presenter), not the bars or rows. (EDL "Making it a system")
- Brand through composition, pacing, material and intervention logic, not palette alone; reuse motion grammar, not episode metaphors. (MDP)
- **Every paused frame works as a still.** Pause anywhere outside a fast move: the frame should read as a deliberate composition, not a half-built mess. Mid-move frames are exempt; a hold, a landing or a page between beats is not. (O55: tanabe-fragm-706979; MDP "premium when paused but confusing in motion" is the failure)
- Velocity change, not detail, is what reads as premium ("simple design with great motion", ginyboi via AUDIT reason 6 and IGS §3 transitions).

## 4. Motion craft

### 4.1 Timing

- **Block timing with holds before refining easing;** pacing is set before easing. (MDP; SOTA §2.5)
- **Pacing by genre:** about 1.5–4 s per idea (HFM). Shorts: something changes at least every 2 s and the payoff lands before 3.5 s. (MBF §3)
- **No static stretch:** 2.5 s on sketchnote pages (SKX rule 8; SK0), 3 s in editorial (ED9). If the narration lingers, something keeps drawing (an underline, an arrow, eyes, a counter).
- **Nothing fully stops** (HFM). The final hold breathes: slow drift, faint grain or light, never a frozen frame (SOTA §4; RM). The creator on the Meta v2c ending: the end graphic "just stays as is on the page" (2026-10-13, `VID-YYYY-MM-example/memory.md`); the fix folded and grew the tag, then whipped it out.
- **Land on the word.** Each element arrives within 0.3 s after its spoken word, never before it (SKX rule 7; SK0); pops about 0.1 s after (SKX). The motion-assertion target is ±0.1 s of the word time (plan (d), `landsOnCue`). A key element stays readable at least about 0.3 s. (MAP)
- **Cue from aligned times.** Use `tools/audio/narration/align_master.py` (DTW snapped to voiced onsets) or the waveform; never whisper `-ml 1`, which drifts 0.3–1.0 s around pauses. Cue times are relative to the page's own first frame: re-measure when the page start or the cut moves. (SKX "What v2–v5 taught us"; SK0)
- **Screens change on the phrase.** For UI walkthroughs and explainers over narration, split the narration into phrases and land each screen, highlight or state on its phrase, from the aligned word times; never on a fixed clock. (O55: tetsu-tetsu333-576886, twoclipping-041659)
- **Cuts** must not land after the next line's first sound; snap them back into the preceding pause and hold the page's first frame for the difference. (SKX)
- **Idle motion ends before the next move.** A slow breathing zoom still running past its cue snapped the window back to full size for a few frames: "The transition between animations here is not smooth" (chat+Cowork Reel N001, 2026-10-18, `edit/notes-ledger.json` of that project).
- **Staggers:** irregular, shorter than the animation they delay, and capped so a group arrival reads as one beat (items × stagger ≤ about 0.5 s). Repetition gets a rhythm (about 0.16 s between verdict hits). (SOTA §2.5; HFR; SK9 rule 5)
- **Overlapping action:** parts start and settle at slightly different times. (HFM)
- **Retire the pencil before a hold:** the `SK.write` pencil leaves at `t + d + 0.05`; size the last write so the finished text gets a clean read before any out-move. (SKX)
- **Handles:** render graphics a second longer than used; a graphic with no tail handle killed the dissolve out of it. (VL v10s-e; plan (b) `handles`)

### 4.2 Easing rules

- **Short travel, sharp easing.** Objects move short distances with strong acceleration and deceleration. Slow fades and back.out bounces read as cheap. (MDP bake-off lessons; HIST)
- **Entrances ease out, exits ease in, moves ease in-out.** (HFE; SOTA §2.5)
- **About three easing characters per piece,** varied inside the smooth families by energy (sine/power1 calm, power3 standard, power4/expo punch). One ease everywhere reads flat; bounce everywhere reads cheap, and that is the worse failure. (HFE)
- **Overshoot only on physical transforms,** where a real object would have it, never as the default, never on numbers, never on opacity or colour (split opacity onto its own power2.out tween). (MBF camera language; HFM; HFE) Numbers never overshoot and counters are monotonic. (plan (c), (d))
- **back, elastic and bounce** are never the default anywhere and are banned outright in editorial (ED9). The house settle is power3.out or a critically damped spring (ζ = 1); ζ 0.8–0.85 is the "felt, not seen" register. (HFE)

### 4.3 Easing table by material

| Material or move | Ease | Size and duration | Source |
|---|---|---|---|
| Verdict stamp or slam (ink) | expo.out | from 1.6x to 1, about 0.12 s | SK9 rule 4; sk.js `slam` |
| Payoff punch-up | expo.out | about 2.7x contrast, 0.34 s (sk.js punches from 0.3 to 1) | SK9; sk.js `punch` |
| Landing bump on a hit | power2.out, yoyo once | 7 px, 0.05 s, 0.06 s after the landing | sk.js `hit` |
| Pen stroke (arrow, outline, tick) | power2.out | 0.24 s default | sk.js `draw` |
| Handwriting | none (linear pencil glide), pencil wobble sine.inOut | per word; text never fades or rises in | sk.js `write`; SKX rule 4 |
| Pencil ghost inking in | power2.out | 0.16 s | sk.js `inkIn` |
| Small sketch label rise | expo.out | 0.22 s | sk.js `rise` |
| Sticker (Mochi) pop | back.out, on the spoken word | small; the one sanctioned bounce, because a sticker is a physical object | memory `sketchnote-icons-mochi` (2026-10-18) |
| Growth landing ("blew up") | visible scale-up then settle | 1.0 to 1.15, then settle | SKX |
| Camera push to land a payoff | power3.out | 1.00 to 1.07 on 9:16; 1.00 to 1.04 on 16:9 explainers | SK9 rule 4; SKX |
| Editorial scene rise-in | expo.out | y +560, blur 18 to 0, 0.45 s | ED9 |
| Editorial lift-out | expo.in | y −480 relative (`"-=480"`, never absolute), blur 14, 0.2 s | ED9; EDL code review |
| Editorial page zoom to a line | power3.inOut | about 2x on the key line, framed above the caption band | ED9; EDL |
| Footage or presenter push | slow, continuous | 1.14 or 1.10 to 1.0 over the shot | ED9 |
| Highlight sweep | left to right on the spoken word | accent at 20 % opacity, OCR-measured box | ED9 |
| Count-up | proxy tween + `onUpdate`, `Math.round`, tabular figures | starts near the final value (the fix was value minus 9 instead of 30); no overshoot | EDL; motion-graphics builder contract |
| Vlog stamp or chapter in | power2.out, stagger 0.12 | 0.7 s, rise 14 px | VTK `motion`; graphics.py |
| Vlog overlay out | sine.in | 0.5 s | VTK; graphics.py |
| Vlog mileage counter in a stamp | power1.inOut | at most 2.2 s; 3–4 s on screen at leg starts | graphics.py; CRAFT §5 |
| Route line tip and camera (one shared progress) | power2.inOut | starts at 0.35 s, lasts T−1.9 s (T = the graphic's length) | RM |
| Map zoom (its own curve) | sine.inOut | starts at 0.2 s, lasts T−1.2 s | RM |
| Map labels and pins appearing | power2.out | 0.5 s each, just behind the tip | RM |
| Map final hold | linear drift | +0.02 zoom over the last 1.2 s | RM |
| Print photo push | sine.inOut | 4–5 % over the shot, slight tilt | VF1; graphics.py |
| Ken Burns on stills | eased in and out | 3–8 % over 4–6 s, toward faces | CRAFT §5 |
| Ambient idle, breathing | sine.inOut, finite repeats (in a loop: repeat = L/period − 1, §4.5) | small; must end before the next move | HFE; HFR; chat+Cowork N001 |
| Paper mounts, light sweeps, fluids, rails, heavy objects | match the material: paper mounts, light sweeps, fluid flows, mechanical rails snap, heavy objects settle | | MDP |
| Calm transition (only where the style allows dissolves) | sine.inOut or power1 | 0.5–0.8 s, blur 20–30 px | HFT |
| Vlog dissolve (time passing only) | | 18–45 frames, about one per minute at most | VPQ; VF1 |
| Dip to black (day ends) | | 0.5–1.0 s each way | CRAFT §3; VF1 |
| July HyperFrames kit only (legacy) | reveal `cubic-bezier(.22,1,.36,1)`; traces and cursor travel linear | 8 / 16 / 24 frames at 30 fps; state change at least 12 frames plus a stable end | DESIGN "Motion language" |

### 4.4 Continuity and secondary motion

- Preserve continuity across cuts with direction, speed, shape or a camera match; prefer match cuts and object continuity, measuring positions at runtime to match. (MDP; MBF camera language)
- Secondary motion only to reinforce mass and environment. (MDP)
- Motion blur follows speed and direction on every fast move, is applied to the element that moves (not a whole container), and never smears type. (MBF; AET; HF `references/motion-blur.md`) For whole-frame blur on fast pieces, set the spec's `export.motionBlur.subframes: 2`: the render runs at 60 fps and two frames blend into each 30 fps frame (about 2x render time; not for alpha renders). Don't fake it with a tweened CSS blur on everything. (O55: okapi-fukugyo-166351)
- Motion blur, depth of field, grain and atmosphere are applied consistently, with one light direction, shadow softness, perspective and black level across layers; none may reduce comprehension. Depth of field never blurs required evidence. (MDP; AET)
- Small, deliberate, seeded imperfection reads human; never `Math.random`. (HFM; IGS §3, OpenAI's brand)
- **Strips fade as one group:** handwriting goes first and its paper about 0.1 s later, or both as one parent; never the paper faster than its text. (SKX)
- **One pole per prop:** a stick ends at the character's hand; mask parallel frame edges. (SKX)
- **Whips:** both shots move and blur; the first try with a barely moving outgoing shot failed. (`VID-YYYY-MM-example-vlog/memory.md`, 2026-10-13 transition proof)

### 4.5 Loops

A loop graphic plays its last frame and then its first, forever: a feed post, an X Article figure, a background behind
a talking head, a long hold. The creator asked for them on 2026-10-22 (after the @N01ennn "Turn Opus 5.5 Into a Studio"
study) so that auto-replay keeps viewers watching. A spec carries `loop` (`length_s`, `kind`, `periods_s`, `feeds`);
`python3 -m tools.motion.mmg validate` checks the numbers, the probe and `tools/motion/runtime/seam.py` prove the seam, and `python3 -m tools.motion.mmg export-loop`
makes the feed mp4s, GIFs and in-video holds.

- **Two kinds.** *Ambient*: every layer moves periodically and nothing settles (a drift, a slow spin, a breathing glow).
  *Cycle*: settled, out, build, settled; frame 0 is the finished figure, so a still of it is the poster.
- **Every repeating motion's period divides the loop** (L/1, L/2, L/3 ...): `repeat = L/period − 1`, a yoyo counts as
  two halves, or drive the value from one phase `2π·k·t/L`. Organic drift comes from noise sampled on a circle
  (`n(r·cos θ, r·sin θ)`, θ = 2π·t/L), never from noise along t (3d-moves catalogue, "Loops and backgrounds").
- **No change of speed at the seam.** Periodic tweens use `sine.inOut` or `ease: "none"`; a `power*.out` start or a
  `power*.in` end at the seam reads as a hitch (`loop-seam-velocity`). A cycle loop brings everything to rest at the seam.
- **Nothing one-shot within 0.2 s of the seam** (a flash, a sound hit, text appearing), and nothing that is on screen
  at only one end.
- **The camera moves in a circle and comes back.** No push that does not return.
- **Lengths:** ambient 4–8 s, feed loops 3–6 s; `L·fps` and `L·gif_fps` are whole numbers (4 s works at 30 and 15 fps).
  Render exactly one cycle (frames 0..N−1); never repeat frame 0 at the end (`seam_stall`).
- **Feed loops are silent;** inside a video the edit's music bed carries the sound (a loop Short holds its bed level
  to the end: `tools.editing.editorial.mix_composition` `loop`, `python3 -m tools.audio.music.add_music_bed --loop`).
- **The proof is measured, never a look by eye:** the probe compares every element's state at 0 and L and its speed
  either side of the join (L2–L3), and `tools.motion.runtime.seam` compares the rendered file's last and first frames and its sound (L4).
- **Forms that can loop:** title card, kinetic number, chart, post card, logo reveal, callout, photo moment, UI
  recreation, or a hand-built card. Route maps, place stamps, lower thirds and transitions are one-way moves.

## 5. Camera

- **Default camera language** (MBF, from the Prompt Motion study, 2026-10-12): every shot enters already moving on an exponential ease-out and leaves on an accelerating move, a whip or a blur ramp; no cut on a still frame unless the hold is the point. Motion blur follows speed. Match cuts over resets. One idea per shot, generous negative space, numbers count up, type lands word by word or through masked reveals.
- **The camera is an actor:** one continuous camera move per scene, with idle drift during holds. (HFM; SOTA §2.5)
- **Editorial:** the camera is always moving; footage pushes in, pages drift, zooms use power3.inOut; nothing sits dead still for more than 3 s; blur on fast moves. (ED9; EDL)
- **Sketchnote pages:** the camera follows the pen and ends on a full zoom-out (the @itsmarceliina study: a new object every 4–8 s, a reframe every 13–15 s, a pull-out every 20–30 s, an 8–10 s full zoom-out at the end; IGS §3). At most one move per idea, at least 0.8 s, eased, one direction; never crop an active object; once the page fills title-safe, hold wide and steer attention by dimming and drawing; a pan to fresh paper is allowed for a new idea that needs room. (SK0) Pushes stay centred and small so nothing crops. (SKX)
- **Route maps** (RM; plan Phase 0; SOTA §4): the camera starts close on the start with room ahead, travels with the line on the same eased progress as the tip, and eases out to frame the whole route (about 62 % of the width, leaving room for end labels); zoom is on its own curve; the base is rendered at 2x so the push stays sharp. A slight tilt is optional (direction D on the board) and still the creator's call. Labels and pins live in screen space and stay one size as the camera moves.
- **No explanatory information during fast camera moves.** (DESIGN "Motion language")
- **Camera budget** (HSD §0, §4.2, §6; numbers measured by that project, not by us yet). Every camera change spends the viewer's attention:
  - at least 2.6 s between camera moves that are not one continuous move (`continuous: true` in `camera[]`); at most 5 changes in any 15 s; when over budget, cut the weakest move rather than squeezing the gaps;
  - a push is 1.25x to 2.3x (1.8x for a calm piece); under 1.25x it reads as a wobble, except a slow drift such as the sketchnote 1.0-1.07 push and an opening 1.06x settle, which are not counted as moves;
  - a zoom lasts 0.55 s x |log2(zoom to / zoom from)|, kept between 0.30 and 0.94 s, so every zoom has the same visual speed; a fixed duration for every zoom reads amateur;
  - with narration, a move starts in a pause: snap it earlier to the nearest gap between words (up to 0.8 s earlier, never later). `python3 -m tools.motion.mmg validate` warns on all four (`camera_gap`, `camera_busy`, `camera_zoom_fast`, `camera_mid_word`).
  - Style numbers win where a style has them (the sketchnote reframe cadence above, the route-map travel move).
- A zoom must not clip a big number or push the key line into the caption band. (EDL frame-probe catches)
- Real camera vocabulary to borrow (AET): 2.5D blocking, parallax that reveals hidden layers, null rigs that keep causal groups together, locked-camera resets that prove an object is unchanged, depth of field that isolates the current step.

## 6. Type

**Sizes** (measured at rest, never mid-scale: text inside a scaling element fails contrast transiently, MBF §5):

| Where | Size | Source |
|---|---|---|
| Sketchnote 9:16 labels | at least 64 px at 1080 wide; 62 px words in cold-open pops | SK9 rule 8; SKX |
| Sketchnote 16:9 labels | at least 56 px (v0 pages: at least 52, default 64; secondary 44–46; key word 64–84 with the lime highlight; nothing under 40 except a 36 px footnote) | SKX layout table; SK0 |
| Editorial 9:16 | titles 76–80 px, rows 54–62, scores 124, source lines 26–32 in graphite | ED9 |
| Vlog subtitles | 4.5–5.5 % of frame height (about 52 px at 1080p), at most 42 characters a line, 2 lines, at least 1 s, at most 17 characters a second | VPQ; VTK `limits`; CRAFT §7 |
| Vlog place and date stamps | 2.5–4 % of frame height | VPQ; VTK |
| Vlog chapter titles | target at most 8 %, blocked above 9 % | VF1; VPQ |
| Vlog main title | at most 12 %; over 15 % or wall-to-wall reads amateur | VPQ; CRAFT §7 |
| Route-map labels | 52 px Newsreader (atlas, dusk) or Inter (topo), constant on screen | RM |

- **Phone check:** check at phone size before review (16:9 pages at 384x216), and in grayscale. (MDP; SK0)
- **Families.** At most two families in a frame (DESIGN). Display serif Newsreader and utility Inter are the channel pair. Editorial uses Inter only, weights 500–800, tracking −0.02 to −0.035 em (ED9). Sketchnote uses all-caps hand lettering (Architects Daughter), app names hand-lettered, never logos (SK0). Vlog subtitles are Source Serif 4 Italic: Inter there was "horrendous" (the creator 2026-10-18, VL). The example vlog vlog's Helvetica was "very mediocre" (2026-10-13); he picked the editorial serif pair.
- **Numbers use tabular figures.** (SOTA §4; RM)
- **No halo, stroke or text-shadow on labels.** Legibility comes from placement onto calm ground, colour and measured contrast. "remove that white shading around the fonts and everything" (the creator, N007, 2026-10-18; VL). A dark scrim behind a stamp on paper read as a grey smudge: on paper, stamps and subtitles are plain ink (VL v10s-b; HIST "ink on paper with no scrim").
- **Contrast:** at least 4.5:1 for normal text, 3:1 for large text and meaningful non-text states. (DESIGN)
- **Type that moves:** word by word or masked reveals (MBF); no prose typewriter effects (DESIGN); handwritten text writes or slams, it never fades or rises (SKX rule 4).
- **Captions** come from the locked script, never raw whisper text (SP). Editorial: word-by-word in the dark pill by default ("more punchy ... moving on which word it is on", 2026-10-15). Sketchnote Shorts and cut-downs: the sketch lettering, low; the Inter box was "horrendous" (2026-10-12; SP 2026-10-18). Vlog: subtitles only when a real person speaks, never lyrics, a car stereo or a background video (VF1; memory `vlog-subtitles-people-only`).
- Warm off-white (about #F5F1E8) beats pure white for titles; no system "impact" fonts; no sticker-like drop shadows. (CRAFT §7)
- Premium means "small, quiet, consistent" and consistently placed; amateur means big, centred over faces, several fonts, effects-heavy. (CRAFT §7; HIST §1.7) the creator on v09: "The fonts are so big and so ugly, like the title logo" (2026-10-17).

## 7. Colour

- **Muted and classy, not saturated.** "More vibrant" from the creator means more craft (resolution, label size, line quality, motion), not more saturation; show a before/after still before rebuilding. The saturated relief "looks so cheap, like cheap, low quality... not what posh... looks like" (2026-10-18, VL; memory `vlog-classy-not-saturated`).
- **One accent per video,** used sparingly. Editorial: the creator's brand blue `#5B8CFF` since 2026-10-20 ("we are now creating with black and blue", editorial-v1-9x16 `taste.md`); a subject company's colour stays on its own logos and UI, and in comparisons each side may carry its brand colour on its own logo and bar. Channel base: Terracotta under 7 % of a frame, never body copy, captions or the only indicator of state (DESIGN).
- **A route is not the accent.** The vlog route is ink, slate or ivory, never the orange-red `#C8643C` ("not a red line", N007). Approved directions (RM): atlas, ink route `#2B2620` on a desaturated paper base; topo, slate route `#2F4858` with `#24323D` labels; dusk, ivory route `#F2E9D8` on a darkened base.
- **Colour carries meaning, never decoration** (a data scale, categories that distinguish regions, one or two accents for the subjects over neutral everything-else). (MAP)
- **Sketchnote marker meanings stay fixed:** ink black; red only for fail, no, can't or wrong; lime highlighter only for the one key word; amber for "close", grey for "meh", pencil grey for ghosts. In v0 pages also grey = the harness or app, blue = files and instructions, yellow = notes, mint = messages, teal = the single accent. (SK9; SKX; SK0)
- **Editorial palette:** ink `#191714` on paper `#FAFAF8` or white, graphite `#6F685E` for sources. (ED9)
- **Vlog look:** warm film (soft, warm highlights, lifted blacks); paper `#ECE5D8`; prints with white borders. (VF1; VTK)
- Authentic product UI keeps its original colours. (DESIGN)
- **Covers are not motion:** Short covers use bold saturated colour fields (electric blue, black) and no lime ("I don't think the green color is popping", 2026-10-18; SP). That rule stays with packaging and does not license saturated motion.

## 8. Sound

- **Motion locked to sound hits.** The big landings (a struck or thesis word, a stamp, a section card) get a soft hit, aligned to the frame and placed by its peak (`tools/editing/longform/sfx_peaks.py`). Silent renders lose the punch. (MDP; MBF §4; AUDIT reason 8)
- **Hits only on the big moments,** 9–14 dB under the narration peak, about one every 6 s at most (3 or 4 in a 45 s Short), logged in `mix-report.json`. Never a hit on every card, chip, label or UI element: on the 2026-10-19 talking-head test a pop on every effect (one every 1.5 s) was "happening too much". One exception: brand or logo cards dealt in (ChatGPT, Claude, Grok) get a soft pop as each arrives. This replaces the old 1.5 s spacing. (SP; memory `no-pen-scratch-sfx`)
- **No sound on handwriting or strokes, ever:** no `pen.wav`, `penclick.mp3`, `whoosh-short.mp3` or `reel-whir.wav`. "the scratchy noise… is so fucking bad" (the creator 2026-10-13). `tools.motion.explainer.check_page` and `tools.motion.explainer.check_short_page` fail them. (SK9; SKX; memory `no-pen-scratch-sfx`)
- **Sounds tied to material contact and state change,** not generic whooshes; real sounds over library hits (car door, shutter). (AET; CRAFT §4)
- **Vlog:** no sound on titles that simply fade in; whooshes only on the one or two real whip moments, with the crest on the cut; a silence before the biggest line. (CRAFT §4; VF1; `VID-YYYY-MM-example-vlog/memory.md`)
- **Vlog device sounds are separate from the 6 s rule.** The whooshes, shutters and hits that belong to an edit device (zoom transition, film strip, tile reveal, flip-through) follow that device's recipe in `studio-plugin/references/edit-devices/` and `tools/editing/vlog/sound_devices.py`, not the Shorts spacing above. *(optional Wave 2, if installed)*
- **Route map:** a soft swell under the travel and a single soft hit on arrival, from the kit. (SOTA §4)
- **Beat grid:** with music, cuts land on downbeats or stressed words and UI hits on beats; tell the builder which beat the big move lands on. (MBF §3; IGS §3, withian.t) Grids come from the sound library (`<banks>/sound-library/beats/<id>.json`, `tools/audio/catalog/beat_grid.py`); a spec that cues on beats names its grid as an input with role `beat-grid`, and `python3 -m tools.motion.mmg validate` fails a beat cue more than one frame off the grid.
- **Music as the clock for a chronicle** (timelines, histories, eras): the track sets the shot table before code; tempo or density rises era by era; a year counter and the era name stay on screen; each new era lands with one stamp and one hit on a downbeat. Check every date before delivery. (O55: dotey-927166)
- **Speech is not forced onto a beat.** Voice-led pieces cue on a phrase sheet from the aligned words; the beat grid is for music-led pieces and for the hits under them. (O55: gdgtify-929495)
- **Sonic identity** (DESIGN): soft paper and felt contact with immediate silence; no bright tick, notification chime, pitched resolve or late low bump ("the bump at the end was too harsh", July 2026, `PROJ-YYYY-MM-channel-system/memory.md`).
- **Long-form pages** (EP): soft wooshes when a page comes in, the slide sound between pages, a puff on pops; no sound when a page goes out; never a late effect. (See Conflicts for the whoosh question.)
- **Music levels are per format,** not per graphic: Shorts beds about 8 dB under the voice and clearly audible (SP); vlog beds 15–20 dB under speech (VF1; VTK). Mix at −14 LUFS. (MBF §4; VPQ)

## 9. Build craft and determinism

Every one of these cost a render or a review cycle.

- One paused timeline registered on `window.__timelines`; every frame a pure function of time: no timers, CSS animations, CSS `transition` on animated elements, `Math.random`, `Date` or `performance.now`; finite repeats only (a loop ends exactly at L, §4.5). Never `tl.call` for state (counters, text): use a proxy tween with `onUpdate`. (MBF §4; HFR; MAP determinism rules)
- Spatial motion uses transforms (`x`, `y`, `scale`, `rotation`); never tween `width`, `height`, `top` or `left`; switch knobs move with `x`, not `left`. (HFR; EDL "Build and render")
- Initial hidden states are `gsap.set` before the timeline is built: `tl.set(..., 0)` does not render at frame 0, so chips, kickers and empty caption pills showed on the first frame and in any thumbnail grabbed from it. (EDL code review)
- Use explicit `fromTo` start states; never rely on a value that exists only in a "from" object (make visibility its own set). (SK0; HF builder contract) A second `fromTo` on an element that already has a `gsap.set` or an earlier tween needs `immediateRender: false`, or it overwrites frame 0 (HyperFrames lint `gsap_repeated_fromto_without_baseline`; the b05 practice brief, 2026-10-21).
- No code after a `//` comment on the same line; it silently never runs (three pages shipped with it; `tools.editing.longform.hidden_code_check`). (SK0)
- Pre-calculate layout constants at build time; measure the DOM only after fonts load and only in single-scene compositions. (HFR)
- Do not centre with CSS translate on an element GSAP animates (the tween overwrites the transform): wrap it in a centred parent, or animate opacity only. (memory `center-all-visuals`; MAP)
- Opacity or filters on a preserve-3d element flatten it: fade a wrapper. The sketch wobble filter clips straight and thick strokes: bend straight lines slightly, no filter on thick strokes. (MBF §5; SK0)
- Never put a timed `<video>` inside a timed wrapper; re-encode sparse-keyframe clips with `-g 30 -keyint_min 30`; refuse a video shorter than its scene (pad with `tpad=stop_mode=clone`). Real video enters as decoded frames or framework-owned media, never screenshots of video. (EDL; MBF §4)
- Escape scene text into scripts as JSON (a caption with `</script>` killed every animation); validate colours; pass numbers through float. A scene's shade lives in its own timed layer. (EDL code review)
- Rebuild UI as live components from the real product (copy, colours, logo traced to SVG) instead of flat screenshots; OCR the capture for exact highlight boxes (`tools.editing.editorial.find_text_boxes`). (MBF §4; ED9)
- Bake map imagery; live tiles re-fetch and break determinism. Keep the attribution on screen whenever a basemap is (terrain credit, "© OpenStreetMap contributors" on OSM-derived routes). (MAP; plan (h))
- Match the target timeline's frame rate: pages for a 29.97 Resolve timeline render at 30000/1001 with matching frame counts (Resolve drops frames from 30 fps clips and flashes A-roll). Build segments on the frame grid with one `tpad` and assert frame counts. (SK0; SKX)
- Alpha comes from HyperFrames' own ProRes 4444; an ffmpeg `prores_ks` re-encode drops it. (graphics.py; `VID-YYYY-MM-example-vlog/memory.md`)
- Render in the foreground (the render cancels when the parent session exits) and check disk space first. (EDL)

## 10. Per-style notes

Each style's own files win for that style. These are the craft points from them that the sections above do not already carry.

### Sketchnote (9:16 Shorts, approved 2026-10-12; 16:9 pages still a trial, used on the OpenAI–HF explainer the creator liked on 2026-10-14)

- Cream dot-grid paper fills every frame; one big generated hero (ink outline, flat marker fill, multiply-blended) plus hand ink. (SK9; SK0: paper `#fbf8f1`, dots `#cfc8ba`, 1.7 px at 32 px pitch, ink about 4.5 px with a slight wobble)
- At least half of all animated events are drawn or written, and each beat has at least three drawn events. Objects first appear as a pencil ghost and ink in on their word, or are on screen from frame 0. (SKX rules 5–6)
- Page grammar from @itsmarceliina: a skeleton line first, one drawn object per beat, outline then label then fill, sparse marker colour, camera follows the pen. Inspiration only, never copied. (HIST §1.5; SKX)
- Stamps, ticks and arrows draw on for verdicts. Arrows have one meaning each, and every arrow carries a verb (sends, reads, blocks, waits for) written on it or spoken over it; an arrow with no verb is a decoration (VEX). Meanings: ink = flows into or reads; red dashed with a cross = cannot; an upright ink arrow by a stack = order; a short thick arrow onto layers = pressure. (SK9 rule 5; SK0)
- Small icons are Mochi stickers (`<banks>/icon-kits/mochi-icons/`, or new ones in the kit's recipe); thin ink line icons were "just terrible"; the drawn chat bubble stays. (SP; 2026-10-18)
- Pops: 9:16 cold-open pops sit in the band above his head (y 58–438), alternate sides, 236x172 doodle and 62 px words, and draw the verb, not a smiley (SKX). 16:9 pops: 64 px words in the left third (x 123–792) or right third (x 1252–1813), upper third, clear of his face (about x 780–1240), never on screen with a page; a pop over a page reads as an error. (SK0; EP)
- Example text is honest ("e.g.", plausible and harmless); real screenshots only from the creator's own account, cropped. (SK0)
- Improve approved pages in place: keep the concept and symbols, fix named weak spots, mash up versions when he points at parts; "i actually like your original one better" (2026-10-11). Never re-render the approved v4 pages. (memory `improve-in-place-not-redesign`; SK9)

### Editorial (9:16 Shorts, approved 2026-10-13)

- Real material carries the picture; motion connects it. Scenes are jobs (source, show, compare, change, structure, presenter); the builder owns the grammar, `scenes.json` the content. (ED9; EDL)
- Footage carries a top credit line, numbers a source line, page zooms their source in a header band (solid to y 276, fading by 380). Third-party pages are rebuilt with a source line, not screenshotted. (ED9; EDL)
- The close folds its chips, pulses the tag and whips it out before the end; headlines exit on a zoom-blur. (ED9)
- At most three rows or cards; bar numbers sit inside the bar; strike width is measured over the word. (EDL code review)
- What makes it look expensive: constrain facts, assets, brand and timing and leave the motion vocabulary to the model; camera always moving at a cut; restraint; one type family, one accent; real UI rebuilt; numbers that count up; word-by-word type; storyboard before code; probe 20+ frames before anyone sees it. (EDL, from the Prompt Motion study)
- 16:9 editorial is untried; build one long-form section and get the creator's watch before calling it approved. (ED9 open points)

### Vlog, family road trip v1 (16:9, trial)

- The family and the road carry the film; graphics are small, quiet and few. Tone: "slow, poetic, nice, lovely, very happy, very fun". (VF1)
- Uniform scale on every clip and photo (ZoomX = ZoomY): "the photos are completely broken and warped" (v09, 2026-10-17). Upscale over 1.5x is reviewed, over 2x blocked. (VPQ)
- Portrait clips are prints on paper at 80 % height, singles, pairs or triptychs with 40 px gutters, 10 px white borders and staggered starts of 0.25–0.6 s; at most two portrait treatments per chapter; the blurred echo is a last resort. Staggered triptych panels must never show a blank print; a dissolve between prints of different sizes ghosts. (VF1; VPQ; VL v10s-e)
- Joins: hard cuts with J/L sound; dissolves only where time passes; dip to black at day ends; no whips, spins or glitch transitions. "Are we going to only have cuts like this" (v09) is answered with chosen dissolves and J/L cuts, not effects. (VF1; VL)
- The approved example vlog devices: the Snapshot burst (viewfinder, 2-frame flash, prints piling up, orange date stamp, shutter and puff), editorial serif titles, and a light leak plus 0.4 s dissolve plus a J-cut (next day's sound 0.6 s early) for day changes. The reference creators' photo bursts run about 0.5–1 s a photo; the approved Snapshot bursts gave each later print 1.6 s. (HIST §1.14 and §6; `VID-YYYY-MM-example-vlog/memory.md`)
- Device recipes from the research, each at most as often as stated: route map at leg starts (5–8 s) and a final recap; odometer 3–4 s at leg starts; freeze-frame labels at most 4 a film; light leaks at most 3, screen blend 30–60 %; scrapbook under 5 % of runtime; one rotoscoped title a film; letterbox for one section only, bars eased in over 1 s; parallax at most 3 % displacement, landscapes only. (CRAFT §5; HIST §6)
- The end fade covers every picture on screen, not just the clip. (VL v10s-e)
- **Route map** (RM; the Phase-0 board, "Yeah, I love this. This is much better.", 2026-10-18): the real road from OSRM or GPX, never hand waypoints; muted relief; route not the accent; labels with no halo placed onto calm terrain with measured contrast; the start label sits clear of the route (the route once ran through it, VL v10s-e); one eased progress for tip and camera, zoom on its own curve; labels appear just behind the tip; a settle on arrival; a breathing final hold. Privacy: the public route is trimmed to city centroids because the trip starts at the creator's home (plan (h)).

### 3D in Blender (approved bar: EEVEE toon chip, 2026-10-19)

- Nothing made in Blender is used until the creator approves a short high-quality sample (2026-10-18). The toon chip reaction passed on 2026-10-19 and is the bar; each new Blender look still gets its own sample first, and `make-3d-shots` holds that gate. The bar is EEVEE toon, not Cycles: Cycles was the failed photoreal phone. The research and samples are in `<banks>/research/motion-system/2026-10-18-blender-research.md`.
- Near-photoreal reads as fake when anything is slightly off. The phone-on-desk sample got: "the table doesn't look real. It looks fake for sure" and "I don't want such realistic stuff... maybe depends". Prefer a deliberate stylized look over almost-real.
- Every light and prop needs a reason to be in the scene. The sample's room lights beside the desk got: "why would I have like that lighting right next to my table?"
- What a screen shows must make sense in that shot. A mid-Short line ("best model from May... 2% of the price") on a phone lying on a desk read as random.
- **The approved quality bar** (2026-10-19, "Yes, this motion clears the bar"): the chip reaction sample, `<banks>/research/motion-system/2026-10-19-chip-mascot-concepts/anim/chip-reaction-sample--16x9--r001.mp4` (`tools/motion/blender/chip_animate.py`). What makes it work: *(optional Wave 2, if installed)*
  - The look is stylized toon with ink outlines: EEVEE, Shader to RGB, Freestyle, and the Standard view transform, so the sketchnote kit's hex values hold.
  - A seamless paper backdrop with no props.
  - A contact shadow that shrinks as the character rises.
  - Acted motion: a blink, a look with the body following the eyes, anticipation squash, stretch on takeoff, gravity easing, a landing squash with one small settle, and instant face swaps.
  
  The chip in it is a test character, not an approved mascot or logo.

### July Core Video Kit (HyperFrames, legacy)

- Five primitives only (uncover, mount, trace, focus, page) with profile-owned durations; no bouncing chips, persistent wiggle, glitch or animated texture. Used only for the July components still in service. (DESIGN "Motion language")

## 11. Banned list

**Default, everywhere** (MBF §2, from the best Prompt Motion prompts, 2026-10-12): shockwave rings, particle bursts, RGB split, camera shake, lens flares, neon glows, grid floors and grid-paper backgrounds, flashing backgrounds, bouncy back/elastic easing as a default, crossfades, frozen frames, stock UI kits, placeholder cards, beige "artsy" texture, eyebrow labels, clip-art or toy 3D objects floating on empty backgrounds, `Math.random`.

**Exception, collage style only** (the creator, 2026-11-24: "of course we should keep them"): white shockwave rings and shake on impacts stay a collage device (`<brand>/styles/collage-v0-9x16/DESIGN.md`, as in the published AI one-summer Short). Everywhere else they stay banned.

**Also banned:**
- Glow, glassmorphism, pill-heavy layouts, circuit patterns, floating icon clouds, cyberpunk gradients, decorative tech particles; full-frame border grids, corner crosses or mottling used just to look designed; visible paper grain over the whole canvas. (DESIGN)
- On maps: decorative ambient glows, light blobs, floating particles, lens flares, gratuitous bloom; colour as decoration. (MAP)
- White halos, strokes or text-shadows on labels; a red or accent route line. (N007, 2026-10-18)
- Pen, pen-click, reel-whir and short whoosh sounds on strokes. (2026-10-13)
- Thin line icons as heroes; repeated identical icons as the visual event. (AUDIT; 2026-10-18)
- Side cards beside his face; isolated objects on blank grid paper; text-only pops; a pop over a page; pasted-looking screenshots; graphics after the word. (EP; SP)
- Fading the outgoing scene out and then fading the next in: that is a dip, not a transition. A different transition on every seam: pick one primary family (60–70 % of changes) plus one or two accents. (HFT)
- Vlog: whips, spins, zoom-blur, glitch or gradient-wipe presets; stretched pictures; huge type. (VF1; CRAFT §3)
- Editorial: bounce, elastic or back easing; grid paper; floating objects on blank pages. (ED9)

**Rejected looks** (do not propose again in the same form; REJ unless noted): the clean-object kit; kinetic type, AI frames with first-and-last-frame video and Three.js 3D as Shorts styles (the 2026-10-12 bake-off); the four A/B edit treatments (hook teaser, hand-lettered chapter card, punch-in plus hit, burned-in Inter captions); the avatar outro; the drawn long-form end page; and, from HIST §3, the July Quiet Systems electric blue and the SaaS-like first motion proof, the VD-003 diagrams and VD-004 screen demo, the motion-led "Dispatch Rail" direction (keep his real video and screen visible), card layouts with separate blocks and empty lanes, box-and-logo Excalidraw frames, and the Editorial Tactile frames as "Claude-esque".

## 12. What the creator called cheap

His words, what they were about, and the rule each became.

| The creator said | About | Date | Rule now | Source |
|---|---|---|---|---|
| "one of the cheapest motion graphics I've ever seen... nowhere close to what that guy's was" | clean-object kit: lone toy objects on grid paper, bouncy pops, keyword boxes | 2026-10-12 | cutaways over footage; no grid paper or bounce; full video, not a kit demo | REJ; EDL |
| "looks so cheap, like cheap, low quality... not what posh... looks like" | saturated "vibrant" relief map | 2026-10-18 | muted palettes; improve craft, not saturation | VL |
| "Whatever you have here is terrible, but even the previous one didn't look good... choose better colors, not a red line, and remove that white shading around the fonts" | route map N007 | 2026-10-18 | route not the accent; no label halos | VL; RM |
| "extremely mediocre" | one-pass agent pages on the voice-clone Short | 2026-10-12 | styleframes first; big hero; full frame at 0 s | SK9; AUDIT |
| "some parts are good animated, some parts are like lazily animated"; "just writing text on the screen as opposed to building out the penciled animations" | OpenAI–HF v1 | 2026-10-12 | draw what is said; half the events drawn | SKX |
| "overlapping over other text" | OpenAI–HF v1 | 2026-10-12 | text never on text, measured | SKX |
| "doesnt look as nice"; "sloppy in design" | side cards beside his face (V11) | 2026-10-11 | full-screen pages | memory `sketchnote-full-screen-varied-objects` |
| "she doesnt just use the same image again and again" | repeated chip and bottle images | 2026-10-11 | varied objects; recurring symbol only where it continues | same |
| "just look awkward" | text-only pops | 2026-10-11 | pops carry a drawing | SK0; EP |
| "They're just terrible" | thin ink line icons | 2026-10-18 | Mochi stickers | SP |
| "the diagram are horrendours" / "what even is this????" | VD-003 diagrams / VD-004 screen demo | July 2026 | not re-approved; diagrams go through design-explainer-motion | HIST §3 |
| "horrendous" | Inter box captions on cut-downs; Inter vlog subtitles | 2026-10-12; 2026-10-18 | sketch lettering; Source Serif 4 Italic | SP; VL |
| "the font is very mediocre" | Helvetica titles, example vlog vlog | 2026-10-13 | Newsreader + Inter editorial serif | `VID-YYYY-MM-example-vlog/memory.md` |
| "The fonts are so big and so ugly"; "the photos are completely broken and warped" | parents' trip v09 | 2026-10-17 | measured type limits; uniform scale | VL; VPQ |
| "the scratchy noise… is so fucking bad" | pen-scratch SFX | 2026-10-13 | no sound on strokes | SKX |
| "just stays as is on the page" | Meta v2c ending | 2026-10-13 | the final hold moves; the close exits | `VID-YYYY-MM-example/memory.md` |
| "one of the early transitions are just awkward"; "The transition between animations here is not smooth" | cut to a near-empty page; a breathing zoom running past its cue | 2026-10-18 | full frame at 0 s; idle motion ends before the next move | `VID-YYYY-MM-example/memory.md` |
| "Literally every single one of them was not good. All of them were terrible." | four A/B edit treatments | 2026-10-13 | keep the published style; don't pitch new treatments | REJ; EP |
| "2/10" | bookends v0.2 | July 2026 | retired | HIST §3 |
| "the bump at the end was too harsh" | July sonic identity v0.1 | July 2026 | soft paper settle, immediate silence | DESIGN |
| "zero good animations... none of the good backgrounds" | talking-head claude-edits rough v1: small headroom cards only | 2026-10-19 | composite with the cut-out: reframe the creator, swap backgrounds, at least one depth effect | SP; memory `talking-head-needs-real-compositing` |
| "my head popping off just doesn't look cool"; "my hair is not being cropped properly" | frame-break on close-ups, rough v2 | 2026-10-19 | repair the hair crop, card shape and return; never drop the effect | `effects/frame-break.md` |
| "very snappy, rough, not so great" | returns to full frame, rough v2 | 2026-10-19 | restages ease back slowly (about 0.9 s), never a snap | `effects/frame-break.md` |
| "this section made no sense"; "there is no logical coherence on why you would show my videos in the background" | effects filled with whatever was handy (an app window on "you don't need an app", a wall of his covers) | 2026-10-19 | every effect says what its line says; build a graphic when nothing fits | `effects/README.md` |
| "Animation that is extremely weak... Just horrendous" | chart-line, effects sampler v01 | 2026-10-19 | a stronger build, not removal | `effects/chart-line.md` |
| "I do not like that line zooming effect" | zoom-through's speed lines | 2026-10-19 | speed lines gone; the zoom stays | `effects/zoom-through.md` |
| "happening too much" | a pop on every effect | 2026-10-19 | hits on big moments only, about one every 6 s | §8 |
| "Claude logo is wrong" | a dot-and-word Claude mark | 2026-10-19 | brand marks come from the logo kit | SP |
| "he was doing them so much better than how you are doing each of these" | the effects next to @tenfoldmarc's | 2026-10-19 | side-by-side fidelity work against the reference before more edits | memory `fix-dont-remove-v2-beat-v3` |

## 13. Process that protects craft

- **Styleframes before motion:** two or three visually distinct real-size stills (opening, signature move, landing), a pick with a stated reason, the creator's when he is around, then animate. The pages that skipped this were the mediocre ones. No variants during late fine-tuning: make direct parameter edits instead. (MDP; SK9; SOTA §3)
- **Brief and storyboard before code;** a timed storyboard for a sequence. (MBF §6)
- **Inject taste on every build:** the pack's tokens plus a short taste brief, or output regresses to the safe middle. Tokens beat adjectives: mood words, then tokens, then a full spec when matching a look. (SOTA §2.1–2.2)
- **Reuse vetted blocks** before hand-authoring; never invent block names. (SOTA §2.4) For approved styles the kit's verbs are the vocabulary; for new forms, do not hand the builder a fixed kit of pop and slam verbs. (MBF principle)
- **Probe before showing:** at least 20 frames plus every cut, both sides of every transition, opening, signature move and final hold; fix clutter, overlaps, unreadable text, dead frames and rushed holds; compare side by side with the reference frames: "if it would not sit next to them, it is not ready". (MBF §6; SOTA §2.7)
- **Iterate surgically:** one variable per pass, absolute targets, freeze what works; strip a misfiring scene back and rebuild. (SOTA §2.8)
- **Judge on five axes** (Code2Video): engagement, prompt intent, composition, temporal and craft; motion is the weakest axis. A critic is pairwise and never the only gate. (SOTA 1c; plan (d))
- **When the creator names a class of mistake, turn it into a check,** not just a fix ("can we create some checks for those things?", 2026-10-13). (memory `measure-layout-not-eyeball`)
- **A note repairs, never removes.** "Fix that animation" means repair what he named and keep everything he did not flag; drop an effect only when the creator says remove it. Compare against the last version he liked before showing a new one. (memory `fix-dont-remove-v2-beat-v3`)
- **Before skipping a tool the creator sends, find its core and show a sample.** Judge a library by how it looks on his graphic types (editorial Shorts, vlog maps and titles, long-form callouts, numbers, lower thirds), never by its wrapper: thinking-orbs was first skipped as "React only" and turned out to be a pure geometry engine the creator liked. (memory `motion-runtimes-brush-orbs`)
- **Get the full-watch notes before timing graphics** to a cut; label what you show plainly (proof, rough cut, final). (memory `full-watch-before-graphics`; MBF §6)

## 14. Conflicts

**Resolved here:**
- *Full frame at 0 s vs HyperFrames' "every scene uses entrance animations".* The hero is on screen at frame 0; entrances apply to what the build adds. (MDP wins.)
- *Crossfades banned (MBF) vs vlog dissolves and HF's calm blur crossfades.* Banned in Shorts and explainers; in the vlog, dissolves only where time passes, about one a minute. (Style wins.)
- *HF "exit animations banned between scenes" vs editorial lift-outs.* Editorial's lift-out is its approved transition; what both forbid is the fade-out-then-fade-in dip.
- *Overshoot.* Physical transforms only: the Mochi sticker pop and the blow-up settle are allowed; numbers, opacity, colour and editorial easing never.
- *Display type "about a tenth of frame width" for kinetic titles (SOTA) vs vlog limits.* The pack limit wins (vlog title at most 12 % of height); the advice applies to Shorts and editorial where packs allow.
- *DESIGN.md "captions Inter Semi Bold".* Superseded per style: editorial Inter pill, sketchnote lettering, vlog Source Serif 4 Italic.
- *Vlog banned list ("no whips, spins, zoom-blur") vs the device library.* Named edit devices the creator rated keep on the device sampler (zoom transition, film strip, hero grid, smooth tiles, glass PiP; round 2 approved 2026-10-19) are allowed in recaps and as one or two accents in the long film; presets and gimmick transitions stay banned. (memory `device-picks-2026-10-18`)
- *Camera budget "move on a pause" vs "the camera is always moving".* The budget counts discrete moves only; a continuous drift or a camera that travels with the action (`continuous: true`) is one move and may run through speech. (HSD vs MBF/ED9; settled 2026-10-21)
- *Vlog tokens "44 px labels on a paper halo" and graphics.py's accent route.* Superseded by RM and N007; `tools.editing.vlog.graphics` still draws them until its `route_map` kind delegates to the recipe (HIST §7). *(optional Wave 2, if installed)*

**Open (ask the creator or settle in the pack):**
- VF1 says type over footage is "white with an outline"; N007 asked to remove the white shading around fonts on the map. Whether over-footage stamps and subtitles keep a thin outline is not decided.
- EP (long-form) lists "soft wooshes when a page comes in" and a slide sound between pages, while the 2026-10-13 rule retired `whoosh-short.mp3` on sketchnote pages. Read as: edit-level page entrances may have a soft woosh, strokes never; confirm with the creator.
- Which board direction (A atlas, B topo, C dusk, D dusk tilted) the route map uses, and whether it may tilt; the 2026-10-18 approval covered the direction set, not a single pick.
