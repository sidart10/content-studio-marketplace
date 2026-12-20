# Hand-offs: requests this skill does not build

Check these before the router table. When a request lands here, stop at `python3 -m tools.motion.mmg route`, return to the caller with the
owner named and the reason, and do not write a spec card for it. A request that mixes both (a route map inside a
sketchnote explainer) is split: the map is a form here, the explainer page is the owner's.

## Diagrams and explainers → `design-explainer-motion`

- **Cues:** "explain how it works", "diagram", "the mechanism", "a metaphor for", "sketchnote page", "pop", "draw it
  like Marcelina", any sketchnote style (`sketchnote-v1-9x16`, `sketchnote-v0`, `sketchnote-explainer-v1`).
- **Why there:** it owns the concept gates, the three reviewers, the sketchnote kits (`tools.motion.explainer.new_page`,
  `tools.motion.explainer.new_short_page`, `tools.motion.explainer.build_short_page`, `tools/audio/sfx/make_pops.py`), the beat workflow
  (`studio-plugin/workflows/sketchnote-explainer.js`) and approved pages that must never be re-rendered (the v4
  voice-clone pages). The router hands it the `diagram` form and every sketchnote style.
- **What to pass:** the request verbatim, the script lines and word times, the aspect and placement, and any form from
  this skill it should mount (a kinetic number or post card it wants as a sub-composition comes back here as its own
  spec).
- **Rejected looks to remember:** VD-003 diagrams ("the diagram are horrendours", 2026-07-20); box-and-logo Excalidraw
  frames (2026-10-10); the clean-object kit (2026-10-12).

## 3D shots → `make-3d-shots`

- **Cues:** "3D shot", "in Blender", "make it 3D", "exploded view", "cutaway", "the chip reacting", "a device with the
  screen recording in 3D", "data flowing through pipes".
- **Why there:** it owns everything Blender: the approved toon + ink look (the chip reaction sample, the quality bar),
  the 5.x API checks, the headless runner that catches Blender's silent script failures, the frame checks and alpha
  delivery. A new 3D look needs a quality sample the creator approves before production (memory note
  `blender-quality-sample-first`).
- **What to pass:** the request verbatim, project, placement and aspect, duration or cue word, and a look hint.
- **Rejected looks to remember:** the near-photoreal phone on a desk ("the table doesn't look real", 2026-10-18).

## Maths and moving mechanisms → `make-math-animation`

- **Cues:** "Manim", "like 3Blue1Brown", "maths animation", "gradient descent", "the loss curve", "vectors", "a
  matrix", "an equation", "a graph or curve that draws itself", shapes that morph into each other.
- **Why there:** it owns Manim (the 3Blue1Brown engine): the pinned environment, the headless runner that catches a
  broken scene, the house look in Manim (`tools/motion/manim/look.py`) and the quality gate. Manim draws real maths *(optional Wave 2, if installed)*
  from the function itself (a curve from its formula, a ball that follows the actual slope), which a hand-keyed
  HyperFrames timeline only imitates. A Manim look needs a quality sample the creator approves before it goes into a video.
- **What to pass:** the request verbatim, the script lines and word times, project, placement and aspect, duration or
  cue word, and the formula or data behind every curve and number (with its source).
- **Not there:** a bar chart or a kinetic number with crisp type is still a form here (`chart`, `kinetic-number`); a
  multi-beat explanation still goes through `design-explainer-motion`'s concepts first, which may then pick Manim to
  render a shot.

## Reactive effects → `make-reactive-effects`

- **Cues:** "react to my hands", "follows my hands", "birds around me", "like the birds one", "swarm", "steered by my
  hands", "on the beat".
- **Why there:** it owns the signals (hand tracking, local Apple Vision), the reactors (the swarm first), the two-layer
  stage round the cut-out and the probe that proves the effect visibly answers the signal. The creator saw a swarm that
  ignored his hands at once ("nothing is happening to the birds", 2026-11-11), and no layout or motion check caught it.
- **What to pass:** the request verbatim, the take, placement and aspect, and cue words.

## Captions and subtitles → the caption tools

| Case | Owner |
|---|---|
| Vlog subtitles: which lines get subtitles at all (real people speaking, never lyrics, car stereo or a nearby video) | `tools/editing/vlog/subtitle_cues.py` (speaker tags plus a local CLAP speech-or-music check), rendered by `tools/editing/vlog/graphics.py` kind `subtitles` in Source Serif 4 Italic *(optional Wave 2, if installed)* |
| Sketchnote Shorts: script-exact word captions burned onto the joined cut | `tools/editing/vertical/burn_captions.py` (Architects Daughter lettering, the spoken word on the lime highlighter) |
| Editorial Shorts: word-by-word captions in the Inter pill | `compose-editorial-short` (`caption_words` in `scenes.json`, pointing at the narration timing) |
| Long-form captions | an uploaded SRT through `package-video` and `publish-video`; burned captions only if the creator asks |

- **Why there:** captions are timed to every word of the cut, follow the cut when it changes, and have their own
  rules (lines, characters a second, people only). A caption is not a motion graphic, even when it animates.
- **Rejects to remember:** Inter subtitles on the vlog ("horrendous", 2026-10-18); subtitles that overlapped or came
  late (2026-10-17); car-stereo lyrics subtitled as speech (2026-10-18); Inter box captions on cutdowns
  ("horrendous", 2026-10-12).

## A whole editorial Short → `compose-editorial-short`

- **Cues:** "make the Short", "an editorial Short about the launch", "like the Meta one", `visual_style: editorial` in
  the short visual plan.
- **Why there:** it builds the whole 9:16 Short as one composition from `scenes.json` (forms `footage`, `headline`,
  `bars`, `rows`, `page-zoom`, `cards-split`, `presenter`), mixes narration, music and SFX, and verifies the render. Its
  builder owns the editorial look in code.
- **What comes back here:** a form the builder lacks (a post card, a count-up, a callout, a UI recreation) is built as a
  recipe with `placement: sub-composition` and mounted by `compose-editorial-short`; the caller passes the scene's
  window and cue words.

## Also not built here

The router hands the first four rows off by their cue words (router table rows, `python3 -m tools.motion.mmg route` returns `handoff` with
the owner): "end screen", "sting", "bookend", "OGraf"; "thumbnail"; "Short cover", "Reel cover", "the cover";
"LUT", "grade". A logo reveal inside one video stays a form here (`logo-reveal`); the channel sting does not.

| Request | Owner |
|---|---|
| Channel bookends, end screens, the channel sting, Resolve OGraf titles, changes to the VD-002 look | `build-channel-brand` |
| Thumbnails | `design-video-thumbnail` (reads the style packs only) |
| Short, Reel and TikTok covers | `social-derivatives` (`tools.packaging.covers.make_short_covers`) |
| Colour, LUTs, grades, grain | `grade-video` |
| Plain dissolves, dips to black, J/L cuts | `edit-vlog` joins in `edit.json` (Resolve), `edit-youtube-video` |
| July Core Video Kit renders (episode title, chapter, lower third, end screen) | `produce-video-assets` (`tools/assets/brand/editorial_titles.py` (or legacy kit if present)) |
| Generated video or image plates, cut-outs | `produce-video-assets`, only with the creator's OK on cost |
| The avatar or a voice | `make-avatar-video` |
