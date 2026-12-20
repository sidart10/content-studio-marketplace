---
name: design-explainer-motion
description: Design visually inventive, production-ready explanatory motion graphics using an After Effects creative-director mindset, physical and spatial metaphors, styleframes, boards, animatics, renderer routing, and independent review gates. Use when a locked video beat needs cinematic B-roll, a mechanism explanation, a metaphor sequence, a motion-graphics scene, HyperFrames direction, or when an existing storyboard feels text-heavy, generic, box-based, static, or creatively weak. Also use for sketchnote Shorts' graphic pages (9:16, the approved sketchnote-9x16-v1 kit). Maps, titles, numbers, charts, callouts, post cards and other new forms enter at make-motion-graphics, which hands diagram and sketchnote work here; editorial-style Shorts themselves are built by compose-editorial-short. Run after macro visual planning and before full asset production.
---

# Design Explainer Motion

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Turn one explanatory beat into a visual experience that communicates through space, material, transformation, and motion before relying on labels. Treat After Effects as a design and choreography discipline; the final renderer is HyperFrames (the main motion renderer).

## Graphics go through make-motion-graphics

Sketchnote pages, pops and panels, diagram and explainer pages, and mechanism and metaphor sequences start here directly. Every other motion graphic enters at `../make-motion-graphics`, whose router also hands this kind of work here (its `diagram` form and every sketchnote style) with the spec card's inputs (the creator's words, project, placement, aspect, cue, style); such a request goes back with the same returns (spec, renders, contact sheet, bank item, status). Maps, titles, numbers, charts, callouts, post cards, lower thirds, transitions and logo reveals are recipes there, not pages here; a new editorial form is built and rendered there as a recipe and placed by `compose-editorial-short` (sub-composition mounting is not wired yet). The gates, reviewers, kits and page scripts below are unchanged.

## Load

Read the locked script beat, project visual plan, evidence pack, content manifest, and the beat's row in `visual-plan.md`. Resolve `manifest.design_system.source`, verify its recorded checksum, then read both the referenced executable profile and its human design document. Never infer channel styling from this skill. Then read:

- `references/motion-design-principles.md` for concept and craft rules.
- `references/motion-brief-format.md` before any motion code: write the six-section brief (inputs, direction, structure, build, gotchas, start), show the creator a timed storyboard, and frame-probe the render before he sees it. It holds the default camera language and banned list.
- `references/after-effects-techniques.md` when choosing spatial, compositing, or animation techniques.
- `references/review-protocol.md` before any review gate.
- `references/artifact-contracts.md` before writing production artifacts.
- The Short's `visual_style` decides the 9:16 grammar. `references/sketchnote-9x16-v1.md` for a sketchnote Short's page or top panel (grammar, layout and kit). `references/editorial-9x16-v1.md` for an editorial Short; its scenes are built by `compose-editorial-short`, so come here only for a new form or a one-off scene.

For diagram-led scenes, also use the local `/diagram` skill when available to test factual structure, nodes, relationships, boundaries, labels, and reading order. Treat its output as a structural styleframe or editable geometry source. Adapt it using the manifest-selected design profile's typography, materials, palette, evidence treatment, stage modes, and motion grammar; never import another diagram library's surface style as the brand.

Require one message, one visual invariant, one changing variable, and one causal transformation. Stop if the script claim or evidence status is unresolved.

Create or update one scene file conforming to `tools/motion/explainer/assets/motion-scene.schema.json`. Validate it with `tools/motion/explainer/validate_motion_scene.py`. The design profile owns brand-wide graphic and motion grammar; the scene file owns script binding, exact inputs, causal events, frame timing, disclosures, and responsive strategy; renderer components own implementation geometry. Never move any of those values into skill prose.

## Gates that are never skipped (Shorts and long-form)

One-pass pages are what the creator called "extremely mediocre" (2026-10-12); the pages he loved went through these steps. No page, pop or panel skips them, however small the beat or tight the deadline:

1. **Brief**: the line, the one hero object, the recurring object, the payoff word, the sound hits.
2. **Two or three styleframes** (full-composition stills at real size, not wireframes).
3. **Pick with a stated reason**. When the creator is available, he picks; otherwise record the reason and show him the alternatives at review.
4. **Then animate**, timed to whisper word times.
5. **Quality checklist before the creator sees it**, read on frames at the start, middle and end of the beat:
   - the frame is full at 0 s (never blank paper);
   - one big hero object (about half the frame width or more) and one recurring object or character across the video;
   - a scale-contrast payoff on the key word (punch-up about 2.7x while the rest recede, then a small camera push);
   - short travel with sharp easing (expo.out slams, power3.out pushes), no floaty fades;
   - no sound on handwriting or pen strokes; soft hits only where something lands, 9 to 14 dB under the narration, logged in `mix-report.json`;
   - labels at least 64 px at 1080 wide, readable on a phone; one key word on the lime highlighter;
   - nothing in the caption band or platform UI zones; one style for the whole video;
   - every arrow carries a verb (written or spoken); the recurring character does something the idea needs (delete it in your head: if the metaphor still works, it is decoration);
   - pause on any hold or landing: it reads as a finished still (craft-canon §3).
   For 9:16 pages this is enforced by `tools/motion/explainer/check_short_page.py` (exit 0 required); for 16:9 pages check the same list by eye on the frames.
6. **Log** the page and every version in the graphics bank.

## Long-form sketchnote explainers (16:9 and 9:16): fan out, grade, re-animate

The creator, 2026-10-12, on the OpenAI–Hugging Face rough cut v1: "some parts are good animated, some parts are like lazily animated". He also flagged text sitting on text and pages that didn't tell one story, and asked to break the work down by beat across agents with grading. For any explainer longer than a Short:
- **Grammar:** `references/sketchnote-explainer-v1.md`. A story spine runs across the whole video. Text is handwritten (`SK.write`) and shapes are drawn (`SK.draw` / `SK.drawSeq` / `SK.ghost`), with at least 50 percent of events drawn. Nothing sits on text. Safety stays at narrative level.
- **Narration first:** use one stitched master (`python3 -m tools.presenter.voice.presenter_voice --stitch`, then `tools/audio/narration/build_narration_master.py`). Cue every page from `timeline.json`, and cut the picture over the master. Twin clips are lip-synced to master slices, and their own audio is dropped.
- **Beat plan:** one beat-planner agent (`studio-plugin/workflows/sketchnote-roles/beat-planner.md`) writes `assets/motion/beat-plan.json`, and the creator approves it. The plan starts with the show's component kit (`components`: each recurring character, object, arrow and stamp drawn one way for the whole video) and a coverage list of on-camera stretches over 20 s, so no stretch is missed and every page looks like the same show. (Method from a published 35-50-graphic podcast pass, `make-motion-graphics/references/prompt-patterns.md`.)
- **Fan-out:** run the saved workflow `sketchnote-explainer` (`studio-plugin/workflows/sketchnote-explainer.js`, linked from `.claude/workflows/`) for design → independent grading → animate → re-grade, with up to two re-animate cycles per beat. Beats run in waves of 3 so renders don't hang the laptop. Role files are in `studio-plugin/workflows/sketchnote-roles/`.
- **Gate:** `python3 -m tools.motion.explainer.check_page <page>` (both aspects) must exit 0. It checks text overlap in a real browser, the drawn ratio, text leaving the safe box, a blank frame 0, label size and hidden code. Start 16:9 pages with `python3 -m tools.motion.explainer.new_short_page --kind wide`.
- **Quality first (the creator, 2026-11-11, replaces the lean default of 2026-10-13):** "now that we have like the new models and etc., I think we should invest as much resources in making sure that the animations are realistic, very high quality, production grade for all the videos." Every page now gets the full gates:
  - three styleframes;
  - an animator per page;
  - an independent reviewer per page (the `motion-critic` agent on a contact sheet);
  - up to two re-animate cycles before the creator sees it.
  Renders still run in waves of about 3 so the laptop doesn't hang. State the agent count and paid generations up front, as before. The older lean tier below stays available when the creator asks for a cheaper pass.
- **Lean tier (the creator, 2026-10-13, now opt-in):** "spawning hundreds and thousands of agents" was too expensive then. The OpenAI–Hugging Face run took about 330 page agents and about 45M tokens for 22 beats. The **lean tier** was:
  - reuse banked pages and patterns, and design only the new beats;
  - one animator per beat, gated by `tools.motion.explainer.check_page`;
  - one combined reviewer per section on contact sheets;
  - at most one re-animate;
  - one cut review plus a re-check.

  The saved workflow uses full quality when `args.tier` is omitted and the lean workflow when `args.tier` is `"lean"`. It returns its actual `agent_runs`. Pass `pagesDir` to override the project’s `assets/motion/pages` folder and use `safety` to add a rule to every agent prompt. State the expected agent count up front and pause for approval before any paid generation.
- **Cold-open pops over the twin:** `python3 -m tools.audio.sfx.make_pops <pops.json> --aspect 9x16` makes sticky notes (a doodle plus a few of his words, landing on the word) in the band above his head, alternating sides. The creator asked for these on 2026-10-13, after the memory video's pops. Doodles live in the style's `templates/pop-sticky/doodles.json`. Time each pop from the waveform, not whisper.
- **Approved reference:** the OpenAI–Hugging Face vertical v5 (`VID-YYYY-MM-example`), which the creator called "pretty good... Everything is great". Its 22 pages are the pattern bank for the next explainer. Lessons are in `references/sketchnote-explainer-v1.md`, "What v2–v5 taught us".

## Graphics bank

Every page, pop, overlay, capture and end screen is logged in the graphics bank (`<banks>/graphics-bank/`, script `tools/motion/explainer/graphics_bank.py`, contract `../../references/bank-contract.md`).
- After concepts, never before: write the video's fresh choices (`DIRECTOR.md` §5: structure, opening image, hero images, signature move, camera path, ending) and the three concepts first. Only then run `python3 -m tools.motion.explainer.graphics_bank find "<the beat>" --semantic` and read `python3 -m tools.motion.explainer.graphics_bank patterns` and the catalog, to borrow a technique for an idea that already exists: which objects and styles stayed in edits, needed the most revisions, or got reused. The bank never sets the idea (the Elon 2008 graphics came back "exactly like our first video" after the bank was read first).
- While making: `add` the item (kind, beat, tags such as `object:bottle`), `version` after every render, `feedback --sid-said "<his exact words>"` for each note the creator gives, `note` for your own observations (never as the creator's words).
- After the edit: `place` each item at its timeline start, `cut` what was dropped, then `catalog`.

Icon kit: `<banks>/icon-kits/mochi-icons/` holds 60 cute sticker-style icons (MIT) as SVG and 1024 px PNG, for pops and small objects in motion graphics. Check `contact-sheet.png`, then use `svg/<slug>.svg` in place. The creator approved them for small icons on sketchnote Short pages (2026-10-18: spreadsheet, deck, computer, file); draw a missing object as a new sticker in the kit's recipe rather than a thin ink icon. For other styles propose them first, and never use them as stand-ins for real product logos.

## Page styles and the sketchnote kit

The hand-drawn page style from the AI memory video is kept as a trial style at `<brand>/styles/sketchnote-v0/` (`DESIGN.md` rules, `tokens.json`, shared `kit/`, `objects/`, proven `templates/`, and a `reference/gallery.md` of every page and pop). It is not the channel's final design; use it when an episode chooses the sketchnote look.
- Start a page from a template with `python3 -m tools.motion.explainer.new_page <template> <VID>/assets/motion/<page-id>` (`--list` shows them). The page gets its own copy of the kit, so approved pages never change when the kit does.
- Or build a whole 16:9 page from a small JSON spec with `python3 -m tools.motion.explainer.make_spec_page <spec.json> --project <VID>` (objects, labels, sticky notes, stamps and count-ups, each cued to a spoken word of the page's own narration, with one SFX hit per item; `--render` renders it). It is the builder the OpenAI-HF horizontal master's 16 pages came from (promoted 2026-10-26, output identical).
- Never run `npx hyperframes init` or copy a sibling page's folder inside a VID project: init drops HyperFrames' boilerplate instruction files, which tells agents to bypass this skill. Start pages only with `tools.motion.explainer.new_page`, `tools.motion.explainer.new_short_page` or `tools/audio/sfx/make_pops.py`. If init is unavoidable, keep only AGENTS.md with the one-line pointer back to this skill; remove any legacy instruction file.
- Make sticky-note pops from the episode's `pops.json` with `tools/audio/sfx/make_pops.py`.
- Before every render, run `tools/editing/longform/hidden_code_check.py index.html` (code after a `//` comment silently never runs).

Photo bursts for personal vlogs: `python3 -m tools.motion.explainer.snapshot_burst <spec.json> <work-dir> <out.mov>` renders the "Snapshot" look the creator approved on 2026-10-12 (viewfinder, flash and shutter, prints piling up; ProRes with sync SFX). See edit-youtube-video, "Personal vlog / family edit".

**Sketchnote Shorts (`visual_style: sketchnote`) use sketchnote 9:16 v1**, approved by the creator on 2026-10-12 (style record `<brand>/styles/sketchnote-v1-9x16/`, grammar `references/sketchnote-9x16-v1.md`, kit `tools/motion/explainer/assets/sketchnote-9x16-kit/`):
- Start every page with `python3 -m tools.motion.explainer.new_short_page <VID>/assets/motion/<id> --kind full|top-panel [--objects cassette-cut,reel] --line "..." --duration <s>` (`--list-objects` shows the reusable objects). The page owns its copy of the kit, objects, SFX and tools.
- Cue times from whisper: `<page>/assets/tools/cues_from_whisper.py`; check payoff words against the audio envelope.
- Render and mix with `.venv/bin/python -m tools.motion.explainer.build_short_page <page> --stills 0,<mid>,<end>`: `renders/<id>-picture.mp4`, `<id>-sfx.wav` and `mix-report.json`. Narration is added at assembly, never baked into the page.
- Gate with `.venv/bin/python -m tools.motion.explainer.check_short_page <page>` (frame 0 not blank, labels at least 64 px, SFX present and within level, caption band and panel zones clear, right-rail margin). `--self-test` runs its fixtures.
- After a re-voice, retime instead of rebuilding: `python3 -m tools.motion.explainer.warp_short_page <page> <page>-vN <new.mp3> <new.alignment.json> [--alias respelled=real]` copies the page and maps its timeline and sound hits onto the new take word by word (a master timeline plays the page's own `tl`; the anchors are written to cues.json). Then build and gate as usual. First used on How AI learns 1/8 rough-v11, when 8 pages moved to a natural-brisk take (2026-11-12).
- New generated objects (paid, the creator's OK each time) use the prompt template in `tools/motion/explainer/assets/sketchnote-9x16-kit/objects/objects.json` with the cassette as the style reference; cut them with the kit's `tools/cutout.py`.

## Workflow

For a Short, Reel or TikTok, read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, and a rule there wins over this skill's defaults.

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

### 1. Extract the visual problem

Write a motion brief using `assets/motion-brief.yaml`.

- State what the viewer must understand after one watch.
- Identify the constant, the variable, the cause, and the result.
- Separate factual evidence from illustrative metaphor.
- Define the emotional job: surprise, clarity, tension, relief, scale, or trust.
- Remove explanatory nouns that do not affect the causal story.

Do not begin with components, boxes, arrows, or renderer selection.

### 2. Explore three genuinely different concepts

Develop at least three concepts:

1. Physical or material transformation.
2. Spatial, mechanical, or environmental mechanism.
3. Evidence-led or cinematic contrast.

For every route, define the invariant, transformation, reveal, response, and final remembered image. Use one dominant metaphor per route. Reject cosmetic variations of the same layout.

Create rough visual thumbnails or frames for all three routes. A text-only concept board does not satisfy this step. Use sketches, generated plates, composited references, or deterministic rough frames. Labels may clarify the idea but may not carry it.

### 3. Run Concept Gate

Give the raw brief and concept frames to independent `story_brand_reviewer` and `integrity_feasibility_reviewer` subagents. Do not provide the preferred route, suspected weaknesses, or previous critique. Apply Gate 1 in `references/review-protocol.md`.

Present the passing routes to the creator with the tradeoffs and obtain concept approval before polishing. If no route passes, return to concept exploration.

### 4. Design styleframes

Build two to four full-composition frames for the approved concept:

- opening assumption
- hidden cause or transformation
- explanatory peak
- stable landing frame

Design the actual frame, not a labeled wireframe. Resolve scale, lens, depth, light, material, typography, compositing, evidence treatment, and negative space. Judge at full size, 50%, and normal phone size.

Use authentic captures for product truth. Use image or video models only for text-free metaphor ingredients. Add exact copy, UI, citations, and brand elements deterministically.

### 5. Build the animatic

Time the frames to real narration and pauses before full production. Show anticipation, action, reaction, and a readable hold. Use temporary geometry only where final assets are unavailable; do not hide an unresolved concept behind camera movement.

Bind the scene file to the exact `script.md` line range and selected-text SHA-256. Express the animation as named profile primitives on the scene timeline. An unbound proof may be explored, but `python3 -m tools.motion.explainer.validate_motion_scene --production` must reject it.

For the `sequential-context-packet` template, generate renderer props from the validated scene file with `python3 -m tools.motion.explainer.build_context_packet_props <scene.json> <render-props.json>`. The scene file remains canonical; the props file is a derived render input and must be regenerated after any script, timing, input, or design-profile change.

Run the styleframes and animatic through all three independent reviewers using Gate 2. Aggregate scores only after every reviewer finishes. Address vetoes before implementation.

### 6. Choose the production technique

Choose techniques by communication function, not novelty. Read `references/after-effects-techniques.md` and declare the rationale.

- HyperFrames (main renderer): explanatory pages, exact type, diagrams, citations, evidence framing, camera choreography, tactile depth, parallax, light, atmospheric transitions, and reusable channel kit pieces. Every frame stays a pure function of time, so exact text is deterministic here too.
- Hybrid: cinematic plate plus deterministic factual overlay.
- Screen recording or A-roll: authentic behavior or personal trust.
- Image or video model: text-free metaphor source only.

Keep reusable motion templates, renderer helpers, and validation logic inside `youtube-content-studio`. Keep episode-specific ingredients and renders in the active `VID-` project. Use the configured coding root only for an independently deployed renderer product or repository. Register every source and generated asset.

### 7. Produce a motion proof

Render the smallest continuous sequence that proves the mechanism, normally 5–15 seconds. Build it from the motion brief with real material (footage, real UI, real logos) under or around the graphics; isolated objects on empty backgrounds are not a proof of the look. Probe at least 20 frames and every cut against the reference frames before showing it. Include final easing, motion blur, compositing, sound intent, and stable reading holds. A collection of stills is not a motion proof.

Run Gate 2 again on the actual render. Revise one failure hypothesis per cycle. After two failed cycles in the same dimension, change the system or concept instead of adding polish.

### 8. Lock and hand off

Create the manifests defined in `references/artifact-contracts.md`. Run Gate 3 on the reusable package. Mark work `production-ready` only when all gates pass. If subagents or required review media are unavailable, mark it `unverified`; never self-certify it as production-ready.

The episode manifest scene record must point to the validated motion scene file and its checksum. Changing the script, design profile, scene specification, or renderer requires a new validation receipt.

Update the content manifest and route approved work to `produce-video-assets`. Do not approve the rough cut or publish.

Record the approved brief, renderer choice, asset decomposition, proof path, and review disposition in the manifest's scene and asset records; the manifest is authoritative for approval state.

## Non-negotiable creative tests

- The viewer can perceive the causal relationship before reading every label.
- The unchanged thing remains visually unchanged.
- Motion reveals cause and effect; it does not merely add activity.
- The sequence contains one memorable visual event.
- Removing color and texture does not destroy the explanation or brand structure.
- The idea works as a coherent image at the landing frame.
- A different topic can reuse the technique without copying the metaphor.
- Replacing the manifest's design profile changes the surface language without changing this workflow.

## Automatic rejection conditions

- A box-and-arrow diagram is the first or only concept.
- A runtime schema or successful render is presented as proof of visual design.
- A screen-demo concept uses empty, generated, or beautified placeholder UI instead of authentic capture.
- The output is a written shot list presented as visual design.
- Every object is labeled because the staging does not explain its role.
- The same information appears simultaneously as narration, headline, label, and diagram.
- The model visually changes when the claim says the model is constant.
- Product UI is fabricated or beautified and presented as evidence.
- Camera moves, particles, texture, or transitions have no narrative job.
- The design looks premium when paused but becomes confusing in motion.

## Review agents

Use fresh independent reviewers when possible:

- `story_brand_reviewer`: concept clarity, visual storytelling, brand fit, motion-language discipline, recall.
- `craft_legibility_reviewer`: After Effects craft, hierarchy, readability, mobile legibility, repeatability.
- `integrity_feasibility_reviewer`: factual integrity, UI authenticity, narrative utility, feasibility, efficiency.

The designer may not sign off its own work. Pass raw artifacts and the brief, not the intended answer or prior diagnosis.
