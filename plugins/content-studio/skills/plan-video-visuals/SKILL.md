---
name: plan-video-visuals
description: Convert a locked YouTube script into a macro visual plan covering A-roll, screen recordings, practical B-roll, diagrams, renderer ownership, generated ingredients, and 16:9 to 9:16 behavior. Use after script lock when asked for the whole-video B-roll map, evidence plan, shot plan, scene manifest, renderer routing, or visual consistency. Route individual explanatory motion concepts and styleframes to design-explainer-motion.
---

# Plan Video Visuals

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Require a locked script. Load the project, manifest, active brand source, `references/renderer-routing.md`, `references/visual-production-contract.md`, and `../produce-video-assets/references/media-library-contract.md`.

## Workflow

Read `DIRECTOR.md` at the repo root first: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

1. **Pick the style by the story's shape** (`../../references/style-lifecycle.md`; live styles: `python3 -m tools.motion.styles list`): a long video may set `visual_style` in its manifest (for example `documentary` for the Johnny Harris look), which `make-motion-graphics` maps to that style's 16:9 pack. Without it the video uses the published edit (`edit-profile.md`) and each graphic's pack. Then write the plan in the project's `visual-plan.md` and the manifest's `scenes` and `assets`. (The per-video Visual Production Google Sheet was retired on 2026-10-18; don't create one.)
2. Check the graphics library first (`python3 -m tools.motion.explainer.graphics_bank library`, and `find "<beat>" --library --semantic` per beat): a numbered template that fits the beat is the visual owner, logged later with `add ... --template Gnn` so the reuse counts. Approved gap-scan pitches for this video (`python3 -m tools.motion.explainer.graphics_bank pitches --video <VID> --status approved`) are planned in too. Then read the graphics bank (`<banks>/graphics-bank/catalog.md`, `python3 -m tools.motion.explainer.graphics_bank patterns`) for past pages on the same idea and creator verdicts (record a reused page with `python3 -m tools.motion.explainer.graphics_bank reuse <source VID> <item> --in <this VID>`; the lean graphics tier depends on reuse), then search the shared media library by concept, narrative role, metaphor, aspect ratio, and renderer before requesting new B-roll or motion. For practical B-roll already shot locally (trips, studio, behind-the-scenes), if the optional Wave 2 `search-footage` skill is installed, search the footage bank and note useful hits (path and time) on the beat in `visual-plan.md`. Record every query, timestamp, matched immutable asset ID/version, and selection or rejection note in `media_library.search`; a zero-result search still sets the receipt to `completed`.
3. Mirror the complete locked script into `01 Script`, then break it into semantic beats, not arbitrary time slices.
4. For each beat, state the viewer question and the evidence that must remain visible in `02 Visual Beat Map`.
5. Choose one primary visual owner: A-roll, screen recording, practical B-roll, HyperFrames, image model, intentional hold, or an exact approved shared-library version.
6. Use HyperFrames, the main motion renderer, for exact text, diagrams, citations, UI framing, explanatory pages, native HTML or GSAP sequences, cinematic transitions, website capture, channel kit pieces (lower thirds, chapter breaks, end screens), and audio-reactive treatments. Route each new motion graphic to its maker: `make-motion-graphics` for titles, maps, numbers, charts, callouts, cards and transitions; `design-explainer-motion` for explainer pages and mechanisms.
7. Use `imagegen` or `tools.generation.generate` with supplied references for stills and identity-preserving conceptual shots. Use a deliberately selected provider model only through the unified generation layer (`generation-overrides.json`).
10. Specify diagrams using `assets/diagram-scene.yaml`; include question, nodes, relationships, reading order, source, motion order, emphasis, aspect-ratio behavior, and renderer. When the local `/diagram` capability is available, use it to test structural clarity and create grounded static styleframes, then restyle those structures through the active channel brand. Do not copy its reference styling into the channel automatically.
11. Create `03 Motion Briefs` rows only for beats needing designed explanation. Decompose every approved scene into `04 Asset Register` rows with provenance, trust class, canonical filename, destination, renderer owner, reuse classification, and any immutable library asset ID/version.
12. Write `visual-plan.md` for rationale and update manifest scenes for canonical status. The sheet is a collaborative mirror, not a competing approval database.
13. Produce an optional filming `shot-list.md` as a generated convenience view.
14. Route every diagram, comparison, evidence mechanism, annotated interface, or explanatory motion beat that needs creative development to `design-explainer-motion`; do not mistake a text storyboard, generic flowchart, diagram contract, or successful render for finished visual design.
15. Run the media-library audit at the production gate. Reconcile sheet, manifest, and script at the visual-direction gate, then stop. Do not render the full video automatically.

Every scene must earn its motion. If a static artifact explains the idea better, keep it static.

Automatically reject a visual-production row when a diagram is represented only as a list of steps, its relationships or motion order are missing, the landing frame cannot explain the causal claim, or a screen-demo proof lacks authentic capture. Return it to the semantic-spec or concept gate instead of rendering a polished placeholder.

## Resources

- `references/renderer-routing.md`: ownership boundaries.
- `references/visual-production-contract.md`: required per-video sheet, asset catalog, storage, and gate reconciliation.
- `../produce-video-assets/references/media-library-contract.md`: shared-library search, versioning, promotion, usage, and validation contract.
- `assets/diagram-scene.yaml`: diagram contract template.
- `../plan-short-visuals/references/storyboard-board.md`: the editable storyboard board (one claude.ai canvas for every video). When the creator asks to storyboard a long-form video, add its page there with `--aspect 16x9`; never make another storyboard artifact.
- `python3 -m tools.planning.visuals.visual_plan_page <VID> --out <source.html>`: the plan as a review page (manifest scenes plus visual-plan.md), on the review page kit; check and build it with `tools.review.review_page`, then publish.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `visual_planning` when planning starts: `python3 -m tools.pipeline.phase advance <VID-project> --to visual_planning --by plan-video-visuals`
- `asset_production` when the creator approves the visual direction: `python3 -m tools.pipeline.phase advance <VID-project> --to asset_production --by plan-video-visuals`
