# Verification: L0 to L6

Cheapest layer first. A layer runs only when the one before it passes. Every failure goes back to the builder as one
specific message: the layer, the check, the element (its `data-role` or layer id), the time in seconds, the
measured value against the limit, and a `fix` line saying what to change (the probe's `FIX`, HyperFrames' own
`fixHint`, `tools.editing.editorial.check_motion` `RULE_FIX`; since 2026-10-22). "Looks off" is not a finding.

`python3 -m tools.motion.mmg check <spec.json>` runs L0 to L4 in order and stops at the first failing layer (`--keep-going` runs them all),
then reads L5 from `critic.jsonl`. Its report goes to `checks/check-<time>.json`, with the HyperFrames and probe
reports beside it. Each layer can also be run by hand with the commands below. Checks prove the graphic did what the card says; they cannot judge the story or the
taste. That is L5's advice and L6's decision.

## Repair rule

- At most **two repair passes per layer**. Each pass changes one variable, uses absolute values ("labels 52 px",
  "end zoom 0.62"), and freezes what already passed.
- After two failed passes on the same layer, stop and escalate to the caller or the creator with the finding, both attempts
  and a proposal. `python3 -m tools.motion.mmg check` counts the passes itself (each failing check stores its build's content hash; a new
  hash on the same failing layer is a repair) and writes `escalate` into its report on the third failure: stop there.
  An agent running the repair loop unattended stops when `check` exits 0 or its report has `escalate`. Two failures in the same dimension mean the direction or variant is wrong; change it rather than
  polish it.
- Never change a fixed duration, hide an element or loosen a limit to make a check pass. L0 to L4 have no waiver: fix
  the finding or escalate it. The only written exceptions are at L5: a veto waived with a measured reason, and
  `--skip-critic` in the two cases below. Both are recorded, and the creator sees them.

## L0, the spec

`python3 -m tools.motion.mmg validate <spec.json>`
- The card matches `tools/motion/assets/motion-spec.v1.schema.json`; `form_params` match the recipe's params schema.
- Every on-screen number, date, route and name in `copy[]` traces to an `inputs[]` entry with a `source`.
- The pack exists and `pack_sha` matches its `tokens.json`; `overrides` touch only allow-listed tokens.
- The look is not rejected (`design-systems/<brand>/rejected.md`, the pack's rejects).
- Times (beats, camera, moments, assertions) end inside `duration_s` plus the tail handle; cues reference real words
  in the caller's timing file; no back, elastic or bounce ease; a paid step has the creator's `approved_by`; every string the
  recipe draws is in `copy[]`.

## L1, structure and determinism

In `build/`, with `HF_CMD` from `tools/motion/runtime/versions.py` (today `npx --yes hyperframes@0.8.150`):
- `<HF_CMD> check --strict --json --at-transitions`: lint, runtime errors, failed requests, layout, contrast (text
  against the pixels behind it) and the `*.motion.json` sidecar. `--strict` gates warnings too; a held overlap is an
  error. HyperFrames evaluates a sidecar assertion only when its selector matches exactly one element. A form default
  meant for every match (`staysInFrame` on `[data-role]`) comes back as `motion_selector_ambiguous`; `python3 -m tools.motion.mmg check`
  lists it under `measured_by_probe`, and L2-L3 measure it per element. The canvas host has one additional exception described below.
- `python3 -m tools.editing.longform.hidden_code_check build/index.html`: code after a `//`
  comment on the same line silently never runs.
- Determinism lint (`tools/motion/runtime/determinism.py`, strict profile; shared with the editorial and sketchnote paths, which
  use its composed profile): no `Math.random`, `Date`, `performance.now`, `setTimeout`, `setInterval` or
  `requestAnimationFrame`; no CSS `@keyframes`, `animation` or `transition`; no `tl.call` that changes state (use
  `tl.set`); no network requests or remote fonts at render; fonts and GSAP come from `tools/motion/runtime` copies in
  `build/assets/`. Every frame is a pure function of time, so a seek to any t gives the same picture.
- Seek-order check (in the probe, L2-L3, since 2026-10-21): the same five moments are seeked forward, backward and
  interleaved and each frame is fingerprinted (every element's computed state plus a small read of each canvas);
  any difference blocks as `nondeterministic-seek`. The lint above reads the code; this one catches what slips past
  it (an `onUpdate` that adds up, state carried between seeks).

- A loop (`loop` on the card) also fails an infinite repeat (`repeat: -1`): the timeline must end at L.
- WebGL context loss blocks both the probe and the render. The page records the canvas and time through a
  capture-phase listener. If a render worker reports a loss, the render is discarded before delivery.

### Canvas engine checks

For the built-in canvas form, L1 scans copied JS modules and inline HTML scripts for random, clock and timer use. Use a local seeded generator and reset it per draw. The strict HyperFrames report is saved intact. Only its `layout.sweep_static` warning on the generated composition root can be reassigned to the pixel check. Errors, other selectors, custom builders and unrelated warnings retain their usual handling.

L2–L3 uses one software Chrome worker at native composition size and waits for the bridge's readiness promise. It hashes the decoded RGBA pixels of every forward frame, then checks up to six sampled frame numbers in reverse and by direct jumps from fresh pages. A mismatch, wholly static picture or identical run longer than one second blocks verification. A single changed pixel counts as movement. The normal L4 phone-width OCR, hold-time and contrast checks run on the rendered video.

## L2, measured layout

`python3 -m tools.motion.runtime.probe build --spec build/spec.resolved.json --tokens <pack>/tokens.json` makes
one seek pass in Chrome, every 0.2 s plus every tween boundary, the way HyperFrames' renderer seeks, and reads text by
its `data-role` (`title`, `label`, `number`, `sub`, `credit`, `caption`). Flags are `block`, `review` or `info`; any
block fails the layer. It checks:
- text overlapping text, or two text blocks closer than 24 px, held across two samples;
- type size: at least the pack's minimum px and at most its maximum share of frame height (vlog: title at most 12 %,
  chapter at most 9 %, stamps 2.5 to 4 %; Shorts labels at least 64 px at 1080 wide). A role element with runs of
  different sizes (a big numeral and a smaller line in one title) is measured by its smallest visible run for the
  minimum and its tallest glyphs for the maximum;
- safe zones and the caption band for the aspect (editorial 9:16 content box x 96 to 984, y 220 to 1580; sketchnote
  art box ends at y 1360, caption band 1380 to 1580; the right rail on Shorts);
- horizontal centring on 9:16;
- reading time: measure each rendered text value at the composition's fps. Text must enter fully in frame
  and stay readable for at least 1.0 s + 0.3 s per word in its first continuous hold. Type-on prefixes and rapidly
  changing counter values are part of their reveal. The report also includes the comparison threshold of
  1.5 s + one second per 15 non-space characters (see `tools/testing/motion_system/reading-time-calibration.md`);
- the halo policy (the pack's `policies.label_halo`): no `-webkit-text-stroke`, `text-shadow`, drop-shadow or SVG text
  stroke on labels when the pack forbids it;
- frame 0 is full (no blank paper, no empty map);
- no static stretch longer than 2.5 s.

Pixel contrast behind each label is measured on the rendered page by L1's `hyperframes check` (its contrast audit),
not by the probe.

## L3, motion assertions

The merged assertions (pack, form, card; `spec-card.md`), resolved by `python3 -m tools.motion.mmg build` into
`build/spec.resolved.json` in composition seconds and tested on the same seeked timeline. A failed `error` entry
blocks; a failed `warn` entry is a review flag. HyperFrames' four kinds also run from the `*.motion.json` sidecar inside
L1's `check`:
- `appearsBy`: an element is visible by a time;
- `before`: one element appears before another;
- `staysInFrame`: once visible, an element stays on the canvas;
- `keepsMoving`: no fully static window longer than the limit.

The studio's predicates run in `tools.motion.runtime.probe`:
- `reaches`: the route tip is at a marker by time t, and stays there;
- `labelTrailsTip`: each stop label appears just after the tip comes within 80 px of its stop, never before;
- `landsOnCue`: an action lands (appears, or settles) within ±0.1 s of its cue word's time;
- `noOvershoot`: a number never passes its final value, and a physical overshoot never touches type;
- `monotonic`: a counter only moves one way;
- `finalHoldBreathes`: the last hold, up to the graphic's end (the tail handle is not part of it), keeps a slow change
  (drift, zoom) instead of freezing, and no text moves more than its limit;
- `minTextPx`, `maxTextPct`, `noHalo`: the type rules, by role.

`followsGeometry` (the drawn path within 3 px of the projected route input at 50 samples) has no predicate in probe.py
v1 yet: it reports a review flag "not checked", never a pass. Until it does, the road is protected at L0 (the route
is an `inputs[]` file from `tools.motion.runtime.route` or a GPX, never hand waypoints) and by the critic's `wrong_geometry` veto.

- A loop card (`loop`): `loop-seam-jump` (any element's state at L differs from its state at 0: moved over 1 px,
  opacity over 0.02, scale or rotation over 0.005, colour, text or canvas changed), `loop-seam-velocity` (an element's
  speed changes across the join, measured on its centre, with an allowance for the curvature just inside the loop) and
  `loop-length-mismatch`. The L0 loop rules (`check_loop`): duration equals `loop.length_s`, no handles, whole frames,
  every declared period divides L, no motion blur, a form that can loop (craft-canon §4.5).

- Hit-to-sound pairing appears in the probe's `hit_sound` report. For each deliberate sound-bearing landing, put a
  GSAP label on the main timeline using `tl.addLabel("sfx-hit:<id>:<sound>", time)`. Give each hit a unique id and use
  the sound name from the mixer. Place the label on the picture event in composition seconds. The editorial builder
  labels its planned landings and writes `build/sfx-cues.json` with rows of `[sound, peak_time_s, gain_db, optional_reason]`.
  The probe pairs labels and cues one-to-one by sound name within one picture frame plus 1 ms for timestamp rounding.
  Missing sounds, orphan cues and invalid entries are review flags. When both inputs are absent, the status is `unavailable`.
  The approved v04 motion builds `title-mission-slip-9x16` (Thiel Pitch) and `board-part3-open-9x16`
  (Google Buys DeepMind) had zero hit labels and no cue file. Keep the check warning-only pending calibration.

## L4, the render

After `python3 -m tools.motion.mmg render <spec.json> --quality draft` (and later `delivery`), checked with ffprobe and frame samples:
- duration equals `duration_s` plus handles, within one frame; fps equals `canvas.fps`; size equals the canvas;
- `mov-4444-alpha`: ProRes 4444 with an alpha channel (yuva pixel format). HyperFrames' own MOV keeps alpha; never
  re-encode with `prores_ks`;
- square pixels: `sample_aspect_ratio` 1:1 or unset (a non-square SAR makes some players squeeze the picture);
- a loop card: `tools/motion/runtime/seam.py` on the render, picture and sound. The last frame must differ from the first no more
  than 1.5 x the 90th-percentile frame step around it (`seam_jump`), the shapes at the join must match like ordinary
  steps (`seam_structure`), the first frame must not be repeated at the end (`seam_stall`, review), and the sound must
  not fade or fall silent at the end (`audio_fades_out`, `audio_silent_end`; `audio_level_jump` and `audio_click` are
  review). Then `python3 -m tools.motion.mmg export-loop <spec> --feed ... [--hold S]` writes the feed mp4s, GIFs and holds, each seam-checked
  again, into `renders/loops/` and `outputs.loops`;
- the contact sheet (`python3 -m tools.motion.mmg sheet <spec.json>`) at the opening (0 s), the signature move, the landing (start of the
  final hold) and both sides of every transition. The picker compares luminance, contrast, adjacent change and detail
  against the film's medians. It replaces black, flash, flat, mid-cut and blurred frames with nearby clean frames
  within 2.5 s, or skips that moment. The sheet records the selected times. The same picker supplies cover frames.
- phone text, **report only** (the creator, 2026-11-29): `mmg check` runs `tools/motion/runtime/phone_text_check.py` on the
  current render (macOS; by hand, `python3 -m tools.motion.runtime.phone_text_check <spec.json>`). Every `copy[]`
  string should OCR at 390 px wide, hold 1.0 s + 0.3 s a word, and reach 4.5:1 contrast (3:1 at 60 px glyphs) on its
  worst frame (collage-recipe.md, "Text on screen reads at first glance"). The layer entry is `report_only: true` with
  `text_passed` and the `failed` strings, and the check's `next` names them: fix them or tell the creator with the draft. They
  never fail L4 and never block the critic, approval or delivery. The render checks above still block.

For a finished Short, the Short render and edit QA reports measure each narration line against the rest of the mix in
300–4000 Hz. The cut fails if a measured line is less than 8 dB above the rest. When a placed effects stem is
available, the report also gives the strongest SFX peak relative to the voice peak per line and for the whole cut.
A cut without matched narration inputs gets a warning. At L0, sound hits under 6 s apart still trigger a spacing
warning (craft-canon §8). [Published Short calibration](../../../../tools/testing/voice_over_mix_calibration.md)

Inspect flattened stills over dark and light plates for fringes along alpha edges, listen for sound on writing or strokes,
and report the evidence for both checks to the creator.

## L5, the motion critic (advice; vetoes block once it is trusted; never approval)

The registered subagent `studio-plugin/agents/motion-critic.md`, with a fresh context. Without subagents, read that file as
the prompt and do the same by hand. Modes: `styleframes` (an optional pre-screen of the board's variants) and `proof`
(the finished candidate against a comparator).
- **Input:** `python3 -m tools.motion.mmg critic-prep <spec.json>` prepares `<spec-dir>/critic/<run-id>/`: a contact sheet per side with
  the same clean moments and tile size, full-size frames named by time, flattened previews, the candidate's probe report and
  a sealed `key.json`, in an A/B order drawn at random. The comparator is the previous build by default, or
  `--against bank:<VID>/<item>` (the closest creator-approved piece of the same form and style, from `python3 -m tools.motion.mmg find`) or
  `--against <render>`. `--mode styleframes` does the same for the board's variants. Alpha overlays are flattened over
  the pack's neutral matte; judging one over its footage needs that shoot's `agent_vision` consent and is done by
  hand. The agent file lists every input.
- **Rubric:** the five Code2Video axes (engagement, prompt intent, composition, temporal, craft) plus taste, from the
  pack's `taste.md`, `rejects.md` and `tokens.json` policies, `rejected.md` and the craft canon.
- **Output:** a preference with a confidence, one-variable tickets (one change each, to an absolute value) and
  vetoes with evidence, appended to `<spec-dir>/critic.jsonl`.
- **Vetoes block only once the critic is calibrated** (the creator, 2026-11-29: his watch of a draft is the real gate until
  the critic's picks match his). `python3 -m tools.motion.critic_calibration` scores its judgements against the creator's
  picks across the projects and the critic eval set (`<banks>/research/motion-system/critic-eval/`);
  `mmg check` reads the same function. When the status is `trusted`, an open veto fails L5, `--skip-critic` is refused
  and approval waits, until the veto is fixed or waived with a measured reason (`python3 -m tools.motion.mmg log
  <spec.json> --waive <code> --run <run id> --option <id> --reason "..."` writes the `veto_waived` line in
  `critic.jsonl`). When it is `calibrating` or `advisory`, L5 passes with the vetoes listed as `advisory_vetoes` and a
  note naming the status and pick count; fix them or tell the creator about them with the draft, and nothing is refused
  because of them. Tickets go back through the repair rule above.
- **Skipping the critic.** `python3 -m tools.motion.mmg check <spec.json> --skip-critic "<reason>"` passes L5 without a proof judgement
  and writes the reason into the check report. Use it only in two cases:
  - an approved recipe with new data, batch-reviewed by one critic run per about five pieces (`references/budget.md`):
    `--skip-critic "batch run <run id>"`;
  - the first piece of a form in a pack, which has no comparator yet (no earlier build and no creator-approved bank piece
    of that form and style), after a `--mode styleframes` pre-screen of its board: `--skip-critic "first <form> in
    <pack>; styleframes run <run id>"`.

  Never skip it while a trusted critic's latest judgement of this build has an open veto; fix or waive the veto first.
  A skipped critic never stands in for the creator's pick or his verdict.
- **Calibration:** `python3 -m tools.motion.mmg log --pick` appends a `sid_pick` line to `critic.jsonl` whenever the creator picks. Under 20 picks the
  critic is `calibrating` (it only breaks ties); at 65 % agreement or more it is `trusted` (it may order a board); below
  that it is `advisory` (notes only). Only `trusted` vetoes block (above). In every status it approves nothing.
- **Family footage:** a sheet showing frames from a family shoot, under the graphic or inside it (a print, a photo
  moment), needs that shoot's `agent_vision` consent; without it, the critic sees the graphic over a neutral plate
  only, with any photo or clip inside it replaced by a plain placeholder.

## L6, the creator

- Styleframes on the board before anything is animated (`frames/board.html`, `board.jpg` for chat).
- Finished pieces in context, in the cut player, never as a bare file. His words go into the notes ledger and the
  graphics bank verbatim. Each note becomes a fix and, when it is a rule, a recipe line, a probe check and a
  `python3 -m tools.analytics.learnings apply` entry.
