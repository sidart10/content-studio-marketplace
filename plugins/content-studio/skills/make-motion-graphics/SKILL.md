---
name: make-motion-graphics
description: "Make motion graphics for the creator's videos from a brief: spec, form recipe, styleframes, HyperFrames build, checks, independent critique and graphics-bank record. Use for animated maps, titles, kinetic numbers, charts, system diagrams, callouts, UI recreations, lower thirds, transitions, logo reveals and vlog graphics. Routes sketchnote pages and explainer mechanisms to design-explainer-motion. Not for whole editorial Shorts, captions, thumbnails or channel-wide brand work; use their owning skills."
---

# Make Motion Graphics

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

The front door for every motion graphic in the studio. A request in the creator's words becomes a spec card, the card picks a
form recipe, the creator picks a look from real styleframes, and only then is anything animated. The mechanical gates run in
`tools/motion/mmg.py` instead of living as prose an agent may skip (the 2026-10-18 audit found every old gate was prose).
Built on the Phase 0 route map, where the creator said of the styleframe board: "Yeah, I love this. This is much better."
Plan: `<banks>/research/motion-system/2026-10-18-motion-system-plan.md`.

## Read first (they outrank this skill)

1. The project's `AGENTS.md`, `content-manifest.yaml`, `memory.md` and `edit/notes-ledger.json`.
2. The style pack: `<brand>/styles/<pack>/` (`DESIGN.md`, `tokens.json`, and
   `taste.md` and `rejects.md` where they exist), plus `rejected.md` beside `styles/`. For a Short,
   `shorts-profile.md`; for long-form, `edit-profile.md`.
3. `references/craft-canon.md`: the one home for motion principles, camera language and the banned list.
4. `references/forms/index.md` (intent cues to form, variant, renderer and default style), then the chosen form's
   recipe in `references/forms/<form>.md`.
   For a same-origin canvas engine with `render(seconds)`, use [the canvas form](references/forms/canvas.md).
5. `references/intake.md` and `references/spec-card.md` before writing a spec; `references/verification.md` before
   any check; `references/budget.md` before spawning an agent or spending money.

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

## When not to use this skill

| Request | Goes to |
|---|---|
| A sketchnote diagram page, an explainer mechanism or metaphor sequence, a sketchnote Short page or pop, and **any graphic that explains across several script beats or shows a mechanism or flow** (how parts talk, what moves between them), whatever the look: a board, a connector map or a collage carrying most of a Short is an explanation | `design-explainer-motion` for its three concepts, Concept Gate and animatic (the router hands it the `diagram` form and every sketchnote style). A form from this skill may still render the shots it picks, as below. A **system diagram** ("system diagram", "node diagram", "like the Dwarkesh reel") is built here as chart / `system-diagram` (`references/forms/chart.md`), but a multi-beat one still passes the Story gate below first |
| A 3D shot (Blender): a character or object acting, a device in 3D, an exploded view, a cutaway | `make-3d-shots` (if Wave 2 is installed) |
| Maths drawn from its formula (Manim): a curve or graph that draws itself, gradient descent on a loss curve, vectors, an equation building | `make-math-animation` (if Wave 2 is installed); a bar chart or count-up with crisp type stays a form here |
| A whole Archive Story video | `compose-archive-story` (if Wave 2 is installed) |
| A whole editorial Short | `compose-editorial-short`; it calls this skill only for a form its builder lacks (sub-composition placement is not wired yet; see the caller contract) |
| An effect that reacts to the presenter's hands, body or the beat (if the optional Wave 2 `make-reactive-effects` skill is installed) | `make-reactive-effects` (if installed; hands off the `hand-off` row "reactive effect") |
| A talking-head effect on a matted presenter (frame-break, orbit, cover, wall, window-reveal, ui-world, shell ...) | `compose-editorial-short` talking-head mode; the effects library is `references/effects/README.md` here (one spec per kind), the code is `tools/editing/editorial/th_effects/` |
| Captions and subtitles | `tools/editing/vertical/burn_captions.py`, editorial `caption_words`, or optional Wave 2 `subtitle_cues.py` (if installed) |
| Thumbnails and Short covers | `design-video-thumbnail`; covers through `social-derivatives` (`tools.packaging.covers.make_short_covers`) |
| Channel-wide components (bookends, end screens, title kits) | `build-channel-brand` and `produce-video-assets` |
| Generated video or image plates | `produce-video-assets`, only with creator approval on cost |

The user-level `hyperframes`, `hyperframes-*` and `motion-graphics` skills are references and runtime here, not
workflows: use their composition contract, animation rules, registry blocks, map determinism rules and
`bake-basemap.mjs`. In this workspace every motion graphic enters here, whatever their descriptions say; their
autonomous flow skips styleframes and the creator's pick. Never run `hyperframes init` in a VID project (its boilerplate
AGENTS.md tells agents to bypass the studio skills); `tools/motion/runtime/project.py` scaffolds every build.

## Caller contract

Callers: `compose-editorial-short`, `design-explainer-motion`, `edit-vertical-short`,
`social-derivatives`, `plan-short-visuals`, `plan-video-visuals`, optional Wave 2 `edit-vlog` (if installed), or the creator directly. `design-video-thumbnail` only
reads the style packs.

| The caller passes | Example |
|---|---|
| `request`: the creator's words, verbatim | "animated route map from starting city to Joshua Tree, classy, muted" |
| `project` | `VID-YYYY-MM-example-topic` |
| `placement`: `overlay`, `full-frame` or `sub-composition` (not wired yet, below), and what it sits over (`footage`, `paper`, `presenter`) | `full-frame` over nothing |
| `aspect` (and the size of a panel) | `16:9`; `9:16` top panel 1080x960 |
| `duration_s` or a cue (a word in `timing.json`, a beat, a time) | `6.5`; cue word "miles" |
| A style hint: a pack name or mood words | `vlog-family-v1-16x9`; "posh, muted" |

The caller gets back: the spec path, the render paths, the contact sheet, the graphics bank item and the spec
`status`. A caller waiting on the creator's pick gets `status: frames` and the board path, nothing else.

**Sub-composition placement is not wired yet.** `tools/motion/runtime/project.py` has no `<template>` mode, so no other
composition can mount `build/`. Until it has one, a graphic for an editorial Short is a `full-frame` card at the panel
size with export `mp4`, or an `overlay` with export `webm-alpha`; render it with `python3 -m tools.motion.mmg render` and hand the file to
`compose-editorial-short`, which places it in its scene. `python3 -m tools.motion.mmg new` defaults a post card, a UI recreation and a
9:16 kinetic number to `full-frame` for that reason (since 2026-10-21).

## Where things live

- Per graphic: `<VID>/assets/motion/<spec-id>/` with `spec.json`, `frames/` (styleframe stills and the board),
  `build/` (the HyperFrames project, with `spec.resolved.json` and the `index.motion.json` sidecar), `checks/` (the
  check and probe reports), `sheets/` (contact sheets), `renders/` (content-hash names), `critic/<run-id>/` (one
  folder per L5 run) and `critic.jsonl` (the critic's judgements, the creator's picks and veto waivers). `frames/`, `sheets/`,
  `renders/` and the critic run folders are git-ignored, because a graphic over family footage shows that footage
  (AGENTS.md rule 12). The spec id is lowercase kebab case, form first: `route-map-santa-monica-joshua-tree`. Large ProRes for a vlog goes to
  the SSD work folder the caller names (the laptop disk filled once at 17 GB of ProRes cache). `render` and
  `critic-prep` tidy the card after they run: judged critic runs keep only their sheets and JSON, and renders two builds
  old that nothing names go (docs/operations.md, Disk space). To compare against an older version, name it in the
  edit or pass `--against` before it ages out; `MMG_NO_TIDY=1` keeps everything for one command.
- Runtime: `tools/motion/runtime/`. `tools.motion.runtime.versions` (one `HF_VERSION`, GSAP 3.14.2, font files, and the pinned
  canvas `RUNTIMES`: `pixi` for GPU glow, glitch and displacement, `orbs` for the nine thinking orbs; how to drive them frame-exactly is in `vendor/README.md`), `tools.motion.runtime.project`
  (scaffold; `make(..., runtimes=("pixi",))`), `tools.motion.runtime.render` (draft, looks, delivery; MOV is HyperFrames' own ProRes 4444 with alpha), `tools.motion.runtime.board`
  (styleframe board on the review-page kit), `tools.motion.runtime.route` (real road geometry from OSRM), `tools.motion.runtime.probe` (measured layout
  and motion predicates), and recipe code in `forms/<form>.py` (`tools.motion.runtime.forms.route_map` is the approved v1).
- Spec schema: `tools/motion/assets/motion-spec.v1.schema.json`; human guide: `references/spec-card.md`.

## The library and the gap scan

**Ideas only: the creator picks before anything is built.** **No new templates without a reason** (the creator, 2026-10-18): a template is built only from an approved pitch on a real cut or from his ask, never pre-built to fill the library. Templates keep the idea and its swappable props, not a fixed look: sketchnote is the current style, not a lock, so when the creator changes direction a template is redrawn in the new style rather than rebuilt from scratch. The graphics library is the numbered templates every video can
reuse (G01 Screenshot in a sketched browser ... G11 Route map; `python3 -m tools.motion.explainer.graphics_bank library`). New graphics reach it
through pitches, never by being built first:

1. **Gap scan, after the creator's plain-cut watch** (edit runbook stage 5). `python3 -m tools.motion.gap_scan prep <VID> --cut vNN` writes
   `edit/verification/graphics-gaps-vNN.packet.json`: the cut's lines with timestamps, which ones already carry a
   graphic, and the three closest library templates for every line. Read it and pitch at most five moments where a
   new graphic would explain what he says better than anything in the library. Each pitch quotes the exact line and
   its time, says what it shows, what other videos it serves, and names the closest templates with why each falls
   short. No pitch where a template already fits: that moment uses the template (`add ... --template Gnn`).
   `python3 -m tools.motion.gap_scan record <VID> pitches.json --cut vNN` checks them, logs them in the graphics bank and writes
   `graphics-gaps-vNN.md`. Long-form and vlogs only for now; Shorts later.
2. **The creator decides on the library page**: `python3 -m tools.motion.library_page serve` (local review server on port 8767), Approve / Pass / Add
   a note on each pitch, saved straight into the bank in his words. The same page shows the library and any library
   candidates (pieces we keep rebuilding; approving one adds it as the next G-number).
3. **Approved pitch -> build.** `python3 -m tools.motion.gap_scan brief <P0nn>` prints the build brief. A form goes through this skill with
   `python3 -m tools.motion.mmg new --form <form> --project <VID> --from-pitch <P0nn>` (refused unless the creator approved it; `lineage.pitch`
   links back); a sketch page or diagram goes to `design-explainer-motion` with the brief. Stills first, the creator picks,
   then build, as below.
4. **Into the library.** Once the creator approves the built piece (a blanket "approve everything" on a batch of pitches covers the stills pick and the finished renders of that batch: show the result, don't ask again; if he dislikes one after watching, fix it or `retire` it): `python3 -m tools.motion.explainer.graphics_bank template --name ... --use-for ... --from
   <VID>/<item> --from-pitch <P0nn> --sid-said "<his words>"`. It gets the next G-number; numbers are never reused.
**Series kits** are built once and filled per episode: Open Source You Should Know's six shared scenes are `tools/editing/editorial/repo_kit.py` (doc `<brand>/styles/editorial-v1-9x16/kits/open-source-you-should-know/kit.md`); a repo episode builds only its hook and one or two mechanism graphics here.

5. **Using a template** in a later video: log the new piece with `python3 -m tools.motion.explainer.graphics_bank add ... --template Gnn`, which
   counts as a use, so reuse shows in the catalog.

## Workflow

1. **Intake** (`references/intake.md`). Copy the request verbatim. When the motion comes from a studied creator
   effect, cite its `recipe.json` as an input (role `motion recipe`) instead of copying numbers off the findings. Find the form in `references/forms/index.md`,
   take defaults from the recipe and the pack, and ask at most one question. Data comes first: every on-screen
   geometry, number, date and name is an input with a source (`tools/motion/runtime/route.py` or a GPX for roads; the facts
   register or claim ledger for numbers). For a story beat or a hero image, write this video's own idea for it first
   (`DIRECTOR.md` §5); the library and bank then lend a technique or an approved builder, never the idea. Search the library first (`python3 -m tools.motion.explainer.graphics_bank find "<the request>" --library
   --semantic`): a template that fits is reused, not redesigned. Then search the bank: `python3 -m tools.motion.mmg find --form <form>
   --style <pack>` and `python3 -m tools.motion.explainer.graphics_bank find "<the request>" --semantic`, and put approved pieces, rejects and swipes
   in `references`.
2. **Spec card.** `python3 -m tools.motion.mmg new <VID> <spec-id> --form <form> --request "<the creator's words>"` writes a draft
   `spec.json`; fill it per `references/spec-card.md`, then `python3 -m tools.motion.mmg validate <spec.json>` (L0). Status `spec_ok`.
3. **Route.** `python3 -m tools.motion.mmg route <spec.json>` confirms form, variant, renderer and starting blocks against the router
   table. A hand-off stops here and goes back to the caller with the owning skill named.
4. **Styleframes.** Two or three visually distinct directions (different palette, material or framing; never
   cosmetic variants; `python3 -m tools.motion.mmg frames` warns `recolour_only` when two rows have the same shapes in every still), each at
   three moments: opening, signature move, landing (an overlay's opening is its first full frame after the fade-in). Real size, real data, real fonts,
   built with the recipe itself so the pick is what gets animated. The main agent renders the stills
   (`python3 -m tools.motion.mmg frames <spec.json>`) and the board (`python3 -m tools.motion.mmg board <spec.json>`, from `tools/motion/runtime/board.py`). Open
   `board.html` for the creator with a short plain note per row and any known rough edge stated. Run the critic's styleframes
   pre-screen (`python3 -m tools.motion.mmg critic-prep <spec.json> --mode styleframes`, then the `motion-critic` subagent) right after
   `frames` and before the board goes to the creator: after his pick it can't calibrate the critic, and critic-prep refuses
   it then unless `--after-pick "<why>"`. The critic reads the run's `spec.blind.json`, never the card. Status `frames`.
   New data on an approved look (a second leg map, another stamp) gets one row, the approved direction at the three
   moments, so the creator can check data and labels; no new directions. **That exemption covers only a single-beat graphic
   of 15 s or less.** An approved look does not approve a new explanation: anything longer, anything over several
   beats, and any mechanism or flow goes through the Story gate below, however familiar its look.
   **Story gate (multi-beat, over 15 s, or a mechanism or flow).** Before styleframes, run
   `design-explainer-motion`'s concept step on the script beats: its three concepts, the Concept Gate and the
   animatic (its SKILL.md, workflow steps 2 to 5), so the creator watches an animatic with the narration. If the caller wants the shots rendered
   here, do at least the same step inside this skill: three concepts that each show a different physical action for
   the beats (not three palettes of one board), each with a per-beat table of what visibly changes on screen with
   the sound off, the creator's pick, then the animatic. The card then carries `beats[]` (one per script line it acts out,
   cued on its word) and a `copy[]` with every on-screen string; `python3 -m tools.motion.mmg check` fails a graphic over 15 s with no
   beat list, and the critic scores `storytelling` per beat with a floor of 3. Rules for the concepts:
   - every beat changes the picture: a new composition, a new object doing something, or the camera finding a new
     subject; a beat that only adds a label to the last composition is a repeat;
   - a flow between parts uses `system-diagram` grammar (`references/forms/chart.md`): something visibly travels each
     link (an item moves, a box fills, a pulse runs along it) on the line that names it; a connector-map rope that
     only draws out is for lineage ("who built on what"), never for "this sends that to that";
   - staging explains, labels only name: if deleting a label loses the idea, restage the beat;
   - no stand-ins on screen. A demo that is not recorded yet stays out of the graphic (cut the beat or wait for the
     recording); `python3 -m tools.motion.mmg check` fails STAND-IN, PLACEHOLDER, TODO and lorem in the build, layout exemptions or not.
   Research behind this: `<banks>/research/2026-11-14-explainer-visual-storytelling.md`.
5. **Pick.** `python3 -m tools.motion.mmg log <spec.json> --pick <variant id> --sid-said "<his exact words>"` records
   `styleframes.pick`, a graphics bank note in his words and the `creator_pick` (or legacy `sid_pick`) line in `critic.jsonl` that calibrates
   the critic against him (format in `studio-plugin/agents/motion-critic.md`). A mix ("C's colours with A's labels")
   is a valid pick: `--mix sf-dusk,sf-atlas --reason "colours from C, labels from A"`, then add the mixed variant row,
   `python3 -m tools.motion.mmg frames --only <its id>` so he sees it, and build that row. When the creator is away, the agent picks only if the
   caller says so (`--agent-reason "..."`, recorded as `by: agent`) and shows the alternatives at review. Status
   `picked`.
6. **Build.** `python3 -m tools.motion.mmg build <spec.json>` writes `build/` through `tools/motion/runtime/project.py` from the recipe code or
   vetted registry blocks (never invented block names). **A form with no mmg.py builder** (`frames` and `build` exit 3)
   is hand-built: write `builder.py` in the spec folder with `from_spec(spec, params, ctx) -> (body, script, css, fonts,
   assets)`, the contract of `tools/motion/runtime/forms/*.py`, and set `build.builder: "builder.py"` on the card; then `frames`,
   `build`, `render` and `check` run as usual. A direction that the form's params can't express (the params schema
   allows no extra keys) is chosen in the builder from `ctx["variant"]`, the styleframe row's id. Promote it to
   `tools/motion/runtime/forms/` when a second video needs the form. Every frame is a pure function of time. Times in the spec
   are seconds from the graphic's start; cues come from narration word times. Change one variable per pass and
   freeze what already works. Status `built`.
7. **Verify** (`references/verification.md`). `python3 -m tools.motion.mmg check <spec.json>` runs the mechanical layers in order (L0 spec,
   L1 on-screen text audit and structure, L2 measured layout, L3 motion assertions, L4 render checks and the phone
   text check), `python3 -m tools.motion.mmg render <spec.json> --quality
   draft` before `delivery`, and `python3 -m tools.motion.mmg sheet <spec.json>` builds the contact sheet at the opening, the signature
   move, the landing and both sides of every transition. Then L5: `python3 -m tools.motion.mmg critic-prep <spec.json>` prepares
   `critic/<run-id>/` (one sheet per side with the same moments, frames named by time, flattened previews, the
   candidate's probe report, a sealed `key.json`, A/B drawn at random) against the previous build, or
   `--against bank:<VID>/<item>` for the closest approved piece of the same form and style. A graphic over 15 s or
   with three or more word-cued beats is never judged only against its previous version (a better board than last
   time can still be mid): critic-prep refuses that and needs `--against bank:<VID>/<item>` or `--against <reference
   render> --against-kind reference`; the previous version can be a second run. The `motion-critic`
   subagent judges it and appends its line to `critic.jsonl`; `python3 -m tools.motion.mmg check` reads that line. The critic advises until it
   is calibrated (the creator, 2026-11-29): its vetoes block only while `python3 -m tools.motion.critic_calibration` says
   `trusted` (20 or more scored picks at 0.65 or above). Then a veto blocks until it is fixed or waived with a
   measured reason: `python3 -m tools.motion.mmg log <spec.json> --waive <code> --run <run id> --option <id>
   --reason "<what was measured>"`. While it is `calibrating` or `advisory`, L5 passes and lists them as
   `advisory_vetoes`: fix them or name them to the creator with the draft. `python3 -m tools.motion.mmg check --skip-critic "<reason>"` skips L5 in two cases only: an approved
   recipe with new data that one batch critic run reviews, and the first piece of a form in a pack, which has no
   comparator yet, after a styleframes pre-screen (`--skip-critic "first <form> in <pack>; styleframes run <run id>"`).
   Never while a trusted critic's veto is open (`references/verification.md`, L5). The L1 text audit fails on any placeholder copy
   (STAND-IN, PLACEHOLDER, TODO, lorem) in the built markup, its CSS `content`, image names or `form_params` labels,
   whatever `data-layout-allow-*` says; on an empty `copy[]` while the build shows words; and on a graphic over 15 s
   with no `beats[]`. L4 runs `tools/motion/runtime/phone_text_check.py` on the current render (every `copy[]` string read by
   local Apple Vision OCR at 390 px, held long enough, WCAG contrast); it is headless but macOS only. It reports and
   never blocks (the creator, 2026-11-29): the layer is `report_only`, its misses are listed in the check's `next` text for
   you to fix or tell the creator, and they never stop the critic, approval or delivery. Off the Mac it says "not run". `--skip-phone-text "<reason>"` only for a graphic with no words on screen.
   At most two repair passes per layer, then escalate.
   Status `verified`.
8. **The creator in context** (L6). The caller places the render (edit-vlog builds a new version letter; compose-editorial-short
   places the rendered file in its scene) and opens the cut player (`python3 -m tools.review.cuts.cut_player serve <VID> vNN`). Status
   `sid_review`. His notes land in the notes ledger; each becomes a fix, and when it is a rule, a recipe line, a probe
   check where it can be measured, and a `python3 -m tools.analytics.learnings apply` entry. Status `approved` or `rejected` in his words.
9. **Log.** `python3 -m tools.motion.mmg log <spec.json>` writes the graphics bank events through
   `tools/motion/explainer/graphics_bank.py` (the only writer of the bank), then rebuilds the catalog:
   `add` once (kind `graphic`, the bank's motion-system kind, with `--form`, `--style` and `--spec`; tags
   `form:<form>`, `style:<pack>`, `variant:<variant>`, `placement:<kind>`), `version` for each new render (with the
   build's code and the latest sheet), `verdict` for the creator's decision (`--verdict approved|rejected|revise --sid-said
   "..."`), `feedback` for his notes (`--verdict note`), `note` for an agent observation (`--note ... --source ...`)
   and `place` once it lands in an edit (`--place --timeline ... --start ... --dur ...`). A piece already in the bank
   under another name, such as `VID-YYYY-MM-example-topic/opening-route-map`, is logged with
   `--item <its id>`. `--dry-run` prints the bank commands without running them. `--no-bank` saves the card (pick,
   status, `critic.jsonl`) and writes nothing to the bank: use it for practice and benchmark cards
   (`tools/testing/motion_system/`), which are not graphics for a video. A practice card may stop at `built` with
   L5 open; it never needs `--skip-critic`.

## Loops

A graphic for a feed post, an X Article figure, a background or a long hold can be a seamless loop (the creator, 2026-10-22):
add `loop` to the card (`length_s`, `kind` ambient or cycle, `periods_s`, `feeds`) with `duration_s` equal to the loop
and no handles, build it by `references/craft-canon.md` §4.5 (every period divides the loop, no speed change at the
join), check it as usual (L0 loop rules, the probe's seam check, the render's seam at L4), then
`python3 -m tools.motion.mmg export-loop <spec> --feed x,linkedin,instagram,article [--hold S]` for the files to post or place. Loop Shorts
(the edit, not a graphic) are the loop-shorts experiment in write-short-script and social-derivatives.

## Gates that are never skipped

- **Data truth.** No route, number, date or on-screen name without a source in `inputs`. A model never draws the
  road. A number that is someone's words is shown as their attributed words, never as a measured fact (for example, an anecdotal estimate quoted on camera against an unverified route measurement).
- **Ideas only before the creator picks.** A gap-scan pitch is never built until he approves it on the library page.
- **Styleframes before animation, and the creator picks.** No exceptions for small pieces or tight deadlines.
- **No rejected look.** `rejected.md` and the pack's rejects; `python3 -m tools.motion.mmg validate` refuses them, as `tools.motion.explainer.new_page` does.
- **Mechanical layers pass before the creator sees anything.** Phone text reports only. The critic's vetoes block only once
  it is calibrated (`trusted`); it never approves; the creator decides.
- **Label what you show plainly:** styleframe, draft render, proof, final.
- **Personal/private footage.** When the optional Wave 2 footage bank is installed, frames of a shoot are viewed only with its recorded `agent_vision` consent, never sent to a cloud model. `tools/motion/runtime/render.py` always
  passes `--describe false` to `hyperframes snapshot`, which otherwise sends frames to Gemini when a key is set.
- **No paid step without the creator's OK** (`references/budget.md`).

## The creator's taste, for every form

- Muted and classy, not saturated; the accent colour is not a route or a default highlight.
- Labels have no white halo, stroke or text-shadow; they read through placement and colour, at one size while the
  camera moves.
- The frame is full at 0 s. One hero object per graphic.
- Short travel with sharp easing (expo.out, power3.out); no bouncy back or elastic easing; nothing floats in.
- Numbers never overshoot and use tabular figures; counters only go one way.
- The final hold keeps breathing (a slow drift), never a frozen frame. One transition family per style.
- 9:16 graphics are centred horizontally with no fixed left margins, clear of the caption band and platform UI.
- Type sizes come from the pack's `limits`; huge type reads amateur ("Premium = small, quiet, consistent").
- No sound on writing or strokes; soft hits only where something lands, 9 to 14 dB under the voice.
- The banned list in `references/craft-canon.md` (from `design-explainer-motion/references/motion-brief-format.md`).

## Budget

Full tier by default (AGENTS.md; `references/budget.md`): styleframes, an animator, an independent reviewer and up
to two re-animates, about 9 to 11 subagents for a new graphic or look. The lean tier only when the creator asks for a cheaper
pass: then a new graphic or look uses 1 to 2 subagents (an optional critic pre-screen of the styleframes and one
critic on the proof), an approved recipe with new data uses none plus one batch critic per about five pieces, and a
revision from the creator's note uses 0 to 1. State the expected agent count before starting. Local renders, OSRM routes and free terrain tiles cost $0;
anything billed (Gemini breakdowns, image or video generation, ChatCut, vidIQ) needs the creator's OK first.

## Study mode

When the creator sends a reference ("like this"), or before a form's first styleframes, follow
`references/reference-intake.md`: refresh the Instagram saves, read frames in the in-app browser, send YouTube URLs to
Gemini only with his OK on cost, and log each finding as a graphics bank swipe tagged by form and technique.
References are analysis-only: learn the technique, never copy the sequence.
Before skipping a tool or library the creator sends, find its framework-free core (a React wrapper often hides a plain
engine) and show him a sample; judge it by how it looks, never by its packaging. Frame every tool across all his
graphic types (editorial Shorts, vlog maps and titles, long-form callouts, numbers, lower thirds), not only sketch.
Runtimes in use: `tools/motion/runtime/vendor/` (`pixi`, `orbs`), set with `project.make(runtimes=...)`.

## Tools

| Tool | Does |
|---|---|
| `tools/motion/mmg.py` | `new`, `validate`, `route`, `frames`, `board`, `build`, `check`, `render`, `sheet`, `critic-prep`, `log`, `find`, `upgrade-check`, `export-loop`; `--self-test` |
| `tools/motion/runtime/phone_text_check.py` | every `copy[]` string read at phone width (390 px, Apple Vision, local), held 1.0 s + 0.3 s a word, WCAG contrast; run by `python3 -m tools.motion.mmg check` at L4; `--self-test` |
| `tools/motion/runtime/seam.py`, `tools.motion.runtime.loop_export`, `tools.motion.runtime.determinism` | the loop seam check (picture and sound), feed mp4 / GIF / hold export of a loop, and the shared determinism lint and seek-order proof (all `--self-test`) |
| `tools/motion/assets/motion-spec.v1.schema.json` | the spec schema; the source of truth for field names |
| `tools/motion/runtime/` | versions, scaffold, render and stills, board, road geometry, probe, recipe code |
| `tools/motion/runtime/recipe.py` | reads a creator study's `recipe.json` (from optional Wave 2 `reverse-engineer-motion`, if installed): moves, pulses, eases; a card cites it in `inputs[]` with role `motion recipe`, and validate pins and checks it |
| `tools/motion/runtime/forms/light_leak.py`, `tools.motion.runtime.forms.film_burn` | drifting light leak (cut / drift) and frame-count film burn, Screen-blended overlays (device library) |
| `tools/motion/runtime/forms/place_title.py`, `tools.motion.runtime.forms.date_stamp` | write-on place title with a small caps line; location tag, camcorder date stamp |
| `tools/motion/runtime/forms/route_progress.py` | route progress gauge: line, moving dot and mile counter (`side="top"` centred) |
| `tools/motion/runtime/forms/pip_glass.py` | iPhone-style glass picture-in-picture window (rounded corners, soft shadow, inner glass rim, spring moves between corners) as a full-frame alpha overlay; `self-test`; recipe `../../references/edit-devices/recipes/layouts-pip-glass-v2.md` |
| `tools/motion/runtime/forms/overlay_lab.py` | sample builder for those forms in Resolve (`render-overlays`, `build`, `samples`, `list`); recipes in `../../references/edit-devices/recipes/overlays-*.md` |
| `studio-plugin/agents/motion-critic.md` | the pairwise L5 critic (registered subagent) |
| `tools/motion/explainer/graphics_bank.py` | the graphics bank (add, version, verdict, feedback, note, place, swipe, `find --form --style`), the library (`template`, `retire`, `library`, `find --library`) and pitches (`pitch`, `decide`, `pitches`) |
| `tools/motion/gap_scan.py` | `prep` (the cut's lines, coverage, closest templates), `record` (checks and logs pitches), `brief` (build brief for an approved pitch); `--self-test` |
| `tools/motion/library_page.py` | `serve`: the library and pitches page on this Mac, Approve / Pass / Add a note saved into the bank; `--self-test` |
| `tools/editing/longform/hidden_code_check.py` | code after a `//` comment (part of L1) |
| `tools/review/cuts/cut_player.py` | The creator's in-context watch (L6) |

Moving `HF_VERSION` goes through `python3 -m tools.motion.mmg upgrade-check`, which runs the benchmark first and refuses while the
benchmark scores routing only (its build, check and render scores come in Phase 2).
`python3 -m tools.testing.motion_system.run_benchmark` scores the router on 12 briefs and 2 negatives; run it after changing the
router table or `python3 -m tools.motion.mmg route`.

## Manual runs

A run without registered subagents (headless, or outside Claude Code) runs L5 by hand. `python3 -m tools.motion.mmg critic-prep` makes the run folder; read
`studio-plugin/agents/motion-critic.md` as the prompt, judge the sheets before opening `key.json`, and append the same
`judgement` line to `critic.jsonl`. Every other step is a shell command above and runs the same way.

## Boundaries

Never: re-render to the same file name or over an approved build (a change is a new version in `lineage`);
re-encode ProRes 4444 with ffmpeg's `prores_ks` (it dropped the alpha); stretch an image; change a fixed duration to
hide a defect; put footage, frames or voice of the creator's family in git or a cloud call; change locked script wording;
run heavy local models; upload or publish.
