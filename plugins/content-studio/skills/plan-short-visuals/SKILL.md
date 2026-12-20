---
name: plan-short-visuals
description: "Plan a vertical Short, Reel or TikTok from its locked script: choose the lane and visual style, assign 9:16 layouts per beat, check coverage, safe zones and shot holds, and route each asset to its owning skill. Use for a Short's visual plan, shot plan, layout, graphics coverage or style choice. Also owns the shared editable storyboard board for any video, including long-form: add a page per video, Start/Change/End frames per beat, and revise commented frames. For long-form 16:9 visual planning beyond the storyboard, use plan-video-visuals."
---

# Plan Short Visuals

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Stage 4 of the Shorts system (`<projects>/PROJ-YYYY-MM-channel-system/shorts-system-design.md`). Input is a locked short script packet from `write-short-script`. Output is `short-visual-plan.json` plus a short rationale, approved by the creator.

Load first:

- the project `AGENTS.md`, `content-manifest.yaml`, and the locked packet (`short-script.json`, shape in `../write-short-script/assets/short-script.template.json`);
- `references/vertical-layouts.md` (layout vocabulary, geometry, safe zones, caption band, cadence);
- `references/visual-ideas.md` (a picture per line: the method, the `visual_idea` fields, the shared-stage limit, the device catalogue) and the style pack's device list;
- `<brand>/DESIGN.md`, "Portrait video";
- the grammar for the video's style: `../design-explainer-motion/references/sketchnote-9x16-v1.md` or `../design-explainer-motion/references/editorial-9x16-v1.md`;
- `<banks>/research/youtube-channels/shorts-pattern-analysis.md`, section 7 and rule 12.

Do not plan against a draft script. If the packet's `status` is not `locked`, stop and send the creator back to `write-short-script`.

## The creator's rules for Shorts visuals

- **Two lanes.** Demo-led: at least 70% of runtime is screen, graphics or B-roll. Story or opinion-led: mostly face. A 40-60% mix fails (0 of 22 mid-visual corpus Shorts reached 2x) unless the creator gives an override note.
- **Hook and close on the creator's face** by default. The exception is a hook that is a live result better shown on screen; top corpus Shorts open on the demo already playing. Record the reason in `hook_on_screen_reason`.
- **Same-day launch Shorts lean demo lane**, built from official footage and screenshots that `gather-broll` collects with provenance. Credit the source on screen for claims the creator has not tested.
- **One visual style per video**, from the style registry (`python3 -m tools.motion.styles list`: every live pack with its style word, aliases, status and missing layers; today sketchnote, editorial, archive-story, and on trial collage and transit-map). Read `visual_style` from the packet; if it is missing, suggest one and ask. **Pick by the story's shape, not its topic** (2026-10-22): news, a launch, a demo or a comparison is `editorial`; a mechanism, how something works, is `sketchnote`; a sequence of moments (a history, a timeline, an anecdote then a lesson) is `collage`; a narrative (one protagonist, a bet, a turn and a payoff: an origin story, how X nearly died) is `archive-story` ("Archive Story", "Hex style"); a career or lineage over time (one person's path through companies, who went where, which labs came from which) is `transit-map` ("transit map", "metro map"); a network of who connects to whom, argued on one evidence board, is `documentary`, and a claim argued with evidence and charts is `vox`, once those packs exist; a personal story or pure opinion is any (mostly face). The creator may name a style by its alias ("Johnny Harris style"): `python3 -m tools.motion.styles resolve <words>` gives the style word. The creator confirms the style when he approves the plan. A beat of the other style is allowed only with a `style_exception_note` on that beat.
- **Sketchnote** (approved 2026-10-12; `../design-explainer-motion/references/sketchnote-9x16-v1.md`): graphics are full-screen drawn pages, specific objects varied per scene, showing the process happen. No small side-card overlays, no repeated stock icons. When improving an approved page, fix it in place and keep its symbols. Full pages keep y 1380-1580 for captions, splits caption on the seam at y 880, and a page that carries its own labels gets `captions: none`.
- **Editorial** (approved 2026-10-13; `../design-explainer-motion/references/editorial-9x16-v1.md`, brand entry `<brand>/styles/editorial-v1-9x16/`): real material carries the picture: official footage, rebuilt real pages and posts with measured highlights, real numbers, the creator's twin. Clean Inter type, every layout centred, camera always moving, blur on cuts. Every non-face beat names its `scene_job`: `source` (zoom into the real page, post or doc), `show` (footage, screen recording or generated B-roll), `compare` (numbers side by side), `change` (was X, now Y, strike-through), `structure` (cards, timeline) or `presenter` (twin full frame, or split top with cards). Captions: a dark pill whose bottom sits at y 1580 on full frames (inside the usual caption band), seam at y 880 on splits, `none` on scenes that carry their own labels.
- **Collage** (trial since 2026-10-22, one video so far; `<brand>/styles/collage-v0-9x16/DESIGN.md`): a story told as a run of moments, one duotone cut-out per beat on the blue plate, the voice-over typed on in two sizes, motion from the Rituraj Das recipe. Every beat is `full-graphic-page` with `captions: none` (the type is the words); scenes are `motion` assets owned by `make-motion-graphics`. No face by default, so record `hook_on_screen_reason` and `close_on_screen_reason`. Objects are props, never evidence; each claim's source page shows small and credited.
- **Archive Story** (`<brand>/styles/archive-story-v1-9x16/DESIGN.md`; built by optional Wave 2 `compose-archive-story`, if installed): a narrative told as a sepia collage of layered scenes. Every shot is `full-graphic-page` with `captions: none` (the voice-over is placed in the scene as caption bars), a `motion` asset with `source_owner: make-motion-graphics` (the checker's owner names), and no picture holds longer than 4 s. No face, so record `hook_on_screen_reason` and `close_on_screen_reason`. Generated images are layers (empty plates, objects and people from behind) and go in `generation_budget`; documented moments use real credited photos.
- **Transit map** (trial since 2026-11-28, practice card only; `<brand>/styles/transit-map-v1-9x16/DESIGN.md`): careers and lineage as metro lines on a printed map under a tilted lens, every station and year a checked fact. Its signature move (the creator's pick) rides one person's line stop by stop, then pulls back to the whole map. A ride is a `motion` asset owned by `make-motion-graphics` (canvas form, engine `tools/motion/runtime/engines/transit-map/`), and one map carries several beats only with a `picture_sentence` per beat (a new stop or camera move each, see Shared stages); nothing to read sits below y 1380, so the caption band stays free. No face or sound layer yet: record `hook_on_screen_reason` and `close_on_screen_reason`, and ask the creator before adding sound.
- **A picture per line, not a board per Short** (the creator, 2026-11-14, after Short 1 of the agents series put nine graphic beats on one evidence board and he called it "so lazyy... mid to poor"). Every graphic or screen beat has its own visual idea: something happens on screen that acts out the line's verb. One concrete case comes first, then the pull-back to the general shape. A connection is drawn only if something travels along it. Labels are a last resort.
- **Shared stages.** A series map or board may open and close a Short and come back as a hub, but it is never the stage for every beat. Hub time is at most 25% of the runtime unless each reuse states its own new visual idea; the checker fails one graphic asset on more than 2 beats or 20 s unless every one of those beats has its own `picture_sentence`.
- **Generation in editorial.** Image and video model generations are for ideas and atmosphere where no real material exists, never evidence: no fake product UI, headlines, people or numbers. Label it on screen when it could pass for real. The plan's `generation_budget` costs every `generated_image` and `generated_video` asset; the creator approves that one total with the plan instead of each image.

## Workflow

Read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, with his words as evidence, and a rule there wins over this skill's defaults.

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

1. **Read the locked packet.** Note `lane`, `format`, `visual_style`, `target_seconds`, each beat's `id`, `intent`, `visual_intent`, `est_seconds`, and which claims the creator has tested.
2. **Confirm the lane with the creator.** Add up `est_seconds` by `visual_intent` (split counts half face) and show the estimated non-face share next to the packet's lane. If the estimate sits in the 40-60% zone, say so and offer the two fixes: push the demo beats to screen, or move them to face and make it a story Short.
3. **Find the picture for each line, before choosing layouts** (`references/visual-ideas.md`). For every beat that will be graphic or screen, circle the verb in the line, write a `picture_sentence` (what the viewer sees happen, as a verb, readable with the sound off), and pick a named `device` from the style pack's devices list or the research note's catalogue. On hero beats (the hook picture, the main mechanism) write at least three `candidates` and pick on sound-off clarity first, surprise second. Order the ideas so one concrete case comes first and the pull-back to the map comes after. Draw a connection only if something travels along it; use a label only when no device can carry the line. A shared map or board is a hub to return to, not the stage for every beat. Record it all in the beat's `visual_idea` (fields in the template).
4. **Assign a layout to every beat** from `references/vertical-layouts.md`. Use the corpus cues: deictic lines ("look at this", "here") need the screen; a number with a consequence gets a text card or comparison page; a named mechanism gets a sketchnote page (in editorial, a `structure` or `change` scene; a quoted claim gets a `source` zoom into the real post); the "but" turn, opinion, caveat and thesis stay on face. Split a script beat into `B3.1`, `B3.2` when it needs two layouts. For screen recordings, name the mode (fit, zoom or pan) in the description.
5. **Time the beats.** Before narration exists, lay beats end to end from `est_seconds` and set `timing_source: "estimate"`. After `narrate-and-integrate` produces word timings, retime every beat from them, set `timing_source: "narration"`, and rerun the checker. Coverage is provisional until then.
6. **Plan visual changes.** Mark `visual_changes_s` wherever the picture changes inside a beat (a new object drawn, a zoom landing, a new screen state). Nothing holds longer than 4 s without a change; this cadence is a hypothesis until the corpus is measured. Separately, graphic runtime needs a new visual idea (a new device or scene state, not a camera move) every 3-5 s: list those times in `visual_idea.state_changes_s`.
7. **Place on-screen text** inside the safe box. Layouts without a default text box (`full-screen`, `broll-full-bleed`) need an explicit `text_box` with backing. Set each beat's `captions` (`band`, `seam` or `none`) where the default is wrong.
8. **List the assets and route each to its owner:**

   | Kind | Owner skill |
   |---|---|
   | `avatar` | `make-avatar-video` (dry-run first; credits only on the creator's go) |
   | `screen_recording`, `official_footage`, `screenshot`, `logo` | `gather-broll` (provenance and usage rights) |
   | `sketchnote_page` | `design-explainer-motion` (9:16 mode) |
   | `motion` (titles, maps, numbers, callouts, cards, transitions) | `make-motion-graphics` |
   | `text_card`, still pages | `produce-video-assets` |
   | `editorial_scene` (rebuilt page or post, comparison, change, cards) | `compose-editorial-short` |
   | `generated_image`, `generated_video` | `produce-video-assets` (only after the creator approves the `generation_budget`) |

   Once the plan's fresh choices are written (`DIRECTOR.md` §5: structure, opening image, hero images, signature move, camera path, ending; the bank and other projects come after them, never before), check the graphics bank (`<banks>/graphics-bank/catalog.md`, `python3 -m tools.motion.explainer.graphics_bank patterns`) and the B-roll bank (`<banks>/broll-bank/catalog.md`) for an approved page or clip on the same idea before briefing a new one. When a beat needs the creator's own footage (a trip, family, a pet or studio clip), search the footage bank with `search-footage` instead of briefing a capture. Record the outcome either way: a reused page with `python3 -m tools.motion.explainer.graphics_bank reuse <source VID> <item> --in <this VID>` (the lean graphics tier depends on reuse), or one line per beat in the plan's notes saying what was looked at and why nothing fit. Each asset gets a one-paragraph brief tied to the words it covers.
9. **Run the checker** and fix every error:

   ```bash
   python3 -m tools.planning.visuals.check_visual_plan <project>/short-visual-plan.json \
     --script <project>/short-script.json --write-computed
   ```

   It checks the visual style, contiguous beats that cover the runtime, coverage and the lane rule, the longest hold (`--max-static`, default 4 s), owners on every asset, scene jobs and style exceptions, a costed generation budget, and text inside caption-safe zones. Warnings for a non-face hook or close need a recorded reason.

   Visual ideas fail hard: a graphic or screen beat without a `visual_idea` or `picture_sentence`, a repeated `picture_sentence`, one graphic asset carrying more than 2 beats or 20 s unless each of those beats has its own `picture_sentence`, and a plan that sets `cut_ready: true` while any asset is `planned`, `stand-in` or `placeholder`. Before the cut is built, run it again with `--for-cut`, which fails on any asset that is not `ready` (or `approved`). It warns on a `label` or `card` device, a hero beat with fewer than 3 candidates, more than 5 s of graphic runtime without a new idea, and a hub over 25% of the runtime.
10. **Show the creator the plan**: a beat table (time, words, layout, asset), the coverage line from the checker, and the asset list by owner. Approval is his and covers the style and the generation budget; record it in the plan's `approval` block (and `generation_budget.approved_by`), and the manifest's `visual_plan` entry with the plan path and `visual_style`. Show each graphic beat's `picture_sentence` in the beat table, so he approves pictures, not layouts. Do not brief owners or spend credits before he approves.

## Where the plan lives

- Path B original Short (its own `VID-` project): `<project>/short-visual-plan.json`.
- Path A Short cut from a long video: `<project>/publish/shorts/<short-id>/short-visual-plan.json`.

## Boundaries

- Does not write or change script words (`write-short-script`), make assets, cut the vertical edit, or post.
- Paid generation needs the creator's explicit go: avatar renders each time; editorial image and video generations through the one approved `generation_budget`, and anything beyond it goes back to him.
- Long-form 16:9 visual plans belong to `plan-video-visuals`.
- Wordless, music-timed travel recaps (`video_format: footage-recap`) are not Shorts; if optional Wave 2 `edit-vlog` is installed, it owns them.

## Resources

- `references/vertical-layouts.md`: 9:16 layouts with geometry, safe zones, caption band, cadence.
- `references/visual-ideas.md`: the visual-idea pass (a picture per line), the `visual_idea` fields, the shared-stage limit and the device catalogue.
- `assets/short-visual-plan.template.json`: plan schema with field notes.
- `references/storyboard-board.md`: the editable storyboard board (one claude.ai canvas for every video, a page per video, three key frames per beat). Use it when the creator asks to storyboard a video or to see a beat's picture before it is built; `assets/storyboard-frame.dc.html` is its blank frame. Made on request, not as a pipeline step (the creator's go, 2026-11-11).
- `tools.planning.visuals.storyboard_page`: lays out a video's page on that board from the script's beats (notes plus blank key frames); `--self-test`.
- `tools.planning.visuals.check_visual_plan`: stdlib validator; `--self-test` runs the fixtures in `assets/fixtures/`.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `visual_planning` when planning starts: `python3 -m tools.pipeline.phase advance <VID-project> --to visual_planning --by plan-short-visuals`
- `asset_production` when the creator approves the plan: `python3 -m tools.pipeline.phase advance <VID-project> --to asset_production --by plan-short-visuals`
