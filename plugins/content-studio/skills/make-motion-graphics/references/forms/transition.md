# Transition

A designed move between two shots, rendered as its own short clip that sits over the cut: a light leak for a day
change, a whip for a location change, a push for an energy beat.

- **Status:** `ready` for `leak`, `whip` and `push` (`tools/editing/longform/render_transition.py`, made for the
  example vlog vlog). New families are `recipe-only`.
- **Renderer:** HyperFrames, with FFmpeg cutting the A and B windows from the real shots.
- **Default style:** one transition family per style. `vlog-family-v1-16x9`: hard cuts with J/L sound, dissolves of
  about 1 s only where time passes, dip to black at day ends, a light leak allowed for a day change; no whips, spins or
  glitches. The example vlog look also used whip and push. Editorial Shorts: the builder's own rise-in and lift-out with
  blur (`compose-editorial-short`). Sketchnote: page-to-page moves stay with `design-explainer-motion`.
- **Placement:** an opaque clip on its own track over the cut, covering [cut - pre, cut + post].
- **Not this form:** plain dissolves, dips and J/L cuts are edit joins (`edit-vlog` `edit.json` joins, the Resolve
  build), not graphics.

## Viewer jobs

- **Connect:** carry the eye from one place or time to the next so the change reads as intended.
- **Mark time:** a day change (leak) or a jump in place (whip), where the pack allows it.

## Variants

| Variant | Use | Window (`tools.editing.longform.render_transition`) |
|---|---|---|
| `leak` (default) | day changes: a light leak blooms over a 0.4 s dissolve | pre 0.6 s, post 0.7 s |
| `whip` | location changes: both shots smear sideways with motion blur (not in `vlog-family`) | pre 0.25 s, post 0.35 s |
| `push` | energy beats: zoom through the outgoing shot into the next (not in `vlog-family`) | pre 0.3 s, post 0.4 s |

## Renderer and starting blocks

- Today: `python3 -m tools.editing.longform.render_transition <kind> <a_path> <a_end_s> <b_path> <b_start_s> <out.mov> [--work DIR] [--a-vf ...]
  [--b-vf ...]`; graded pictures go in through `--a-vf` and `--b-vf` so a graded cut gets graded transitions.
- Registry pieces (exact catalog names):
  - block `organic-light-leak-overlay`: a finite CSS light-leak overlay for memory beats and motivated transitions.
  - block `light-leak`: a shader light-leak transition.
  - component `whip-pan-cut`: scene A whips off with capped directional blur, B enters at matched velocity.
  - component `cut-the-curve`: a velocity-matched directional hard cut.
  - component `zoom-through-transition`: zoom through a focal element into the next scene.
  - components `match-cut`, `text-match-cut`: object or type continuity across a hard cut.
  - component `fade-through`: a calm wash between layers (a dip; use only where the pack allows a dip).
  - block `transitions-dissolve`: dissolve showcase, as a reference for dissolve timing.
- Avoid (banned or off-style): blocks `glitch`, `chromatic-radial-split`, `ridged-burn`, `swirl-vortex`,
  `gravitational-lens`, `thermal-distortion`, `cross-warp-morph`, `domain-warp-dissolve`, `flash-through-white`,
  `cinematic-zoom`, `whip-pan` (shader version), blocks `transitions-destruction`, `transitions-distortion`; components
  `chromatic-aberration-wipe` (RGB split), `grid-pixelate-wipe`, `halftone-dissolve`, `curtain-reveal`; block
  `hw-scribble-transition` (sketchnote only).
- Read: `~/.claude/skills/hyperframes-animation/transitions/overview.md` and `catalog.md` (one primary family for 60 to
  70 % of changes plus one or two accents; never a different transition on every seam).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Outgoing shot A and its out point | the edit's timeline (working copies) | A's own frames up to and a little past its out point |
| Incoming shot B and its in point | the same | B's frames from a little before its in point |
| Handles | the clips themselves | missing handles are filled by holding the first or last frame; a graphic going into a dissolve needs a tail handle |
| Grade | the colour group's filter chain | build transitions from graded pictures (example vlog v17 lesson) |

## Beats

Set by the variant windows above; the cut sits at `pre` seconds into the clip. Motion peaks at the cut. Shots enter
already moving and leave on an accelerating move; nothing stops on the seam.

## Camera

The transition is the camera move; it hands off to the incoming shot's own motion without a snap back.

## Sound

Picture only; the sound stays on the clips underneath. A whoosh, if any, has its crest on the cut (example vlog
lesson: inaudible push whooshes until the crest moved to the cut). J-cuts are the editor's (`tools.editing.longform.render_transition`
leaves them to the timeline).

## Default assertions (until `assets/forms/transition/` exists)

- L4: duration equals pre + post within one frame; the first frame matches A at `a_end_s - pre` and the last matches B
  at `b_start_s + post` (frame difference near zero), so the clip lines up with V1 at both ends.
- L3: `keepsMoving` across the seam (no frozen frame); no snap-back of any element in the 0.3 s around the cut.
- Style: the variant is allowed by the pack (`vlog-family` refuses `whip` and `push`); one family per video.

## Knobs the creator may tweak

Which seams get a designed transition (few), the family, the window lengths within the variant, the leak's strength.

## Approved examples

- example vlog vlog: leak, whip and push proofs (2026-10-13); the cut with them approved on 2026-10-14 (v26c: "This is
  great").
- Not yet in the graphics bank.

## Rejects (the creator's words)

- 2026-10-17, chat and Cowork Reel: "one of the early transitions are just awkward" (a cut to a near-empty pencil page).
- 2026-10-18, same Reel, `b1`: "The transition between animations here is not smooth. That needs to get fixed here." (a
  slow breathing zoom ran past the cue and snapped the window back for a few frames).
- 2026-10-17, N004 on parents' trip v09: "Are we going to only have cuts like this, these fast cuts that you have?"
- 2026-10-13, example vlog v05: hard cuts only, and the four A/B treatments (punch-in plus hit among them): "Literally
  every single one of them was not good."
- July 2026: the sonic "bump at the end was too harsh".
- 2026-10-18, v10s-e (agent review): a graphic with no tail handle killed the dissolve out of it.

## Current tools

- `tools/editing/longform/render_transition.py` (still on HyperFrames 0.8.124 and GSAP from the memory-video folder
  until the Phase 2 migration).
- `edit-vlog` joins (cut, dissolve, dip) in `edit.json`, built in Resolve.
