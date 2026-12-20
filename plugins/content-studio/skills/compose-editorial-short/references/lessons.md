# Lessons from the first motion Short (Meta Muse Wonder, 2026-10-12)

Each line cost a render or a rejection. Newest first.

## Code review of the builder (2026-10-13)

Three reviewers plus a stress-test Short (every form the Meta video didn't use) found these; all fixed in build_composition.py:
- Scene text was injected raw into the script tag: a caption containing `</script>` killed every animation. JSON in scripts goes through `js_json`; colours are validated; numbers pass through float.
- A footage scene's dark shade lived in an untimed wrapper and covered every earlier scene; it now sits in the scene's timed layer.
- Exits moved to an absolute y, so a zoomed page (y -920) dropped downward on its "lift". Exits are relative (`y: "-=480"`).
- `tl.set(..., 0)` initial hides don't render at frame 0: chips, kicker and an empty caption pill showed on the first frame (and in any thumbnail grabbed from it). Initial states are now `gsap.set` before the timeline; captions are one div per phrase.
- The split twin clip (7.83 s) was shorter than its scene (8.0 s): about 0.17 s of empty top half in the approved v2f. The builder now refuses a video shorter than its scene; pad with `tpad=stop_mode=clone`.
- Captions at top 1500 ended at about 1596-1640 and split cards at 1660, below the channel safe zone (y 1580). Captions are now bottom-anchored at 1580; cards end at 1560; everything sits in x 96-984.
- Smaller: bar numbers near max ran off the frame (now inside the bar), the strike width was guessed (now scaleX over the word), multi-word `*marked phrases*` lost their highlight, four cards overflowed (max 3), a caption carried across a cut kept the old position.

## Making it a system (2026-10-13)

- The creator named the need: bars and leaderboards are this story's content; the reusable layer is the scene job (source, show, compare, change, structure, presenter). The builder owns the grammar; scenes.json owns the content.
- The scenes.json rebuild of v2f (short-v3) matched v2f frame for frame and passed verify (-14.6 LUFS, transcript 0.94+). It was the first worked example; v4 (`assets/motion/short/scenes.json`, the published cut) replaced it and v3 is archived.
- `tools.editing.editorial.mix_composition` with `lufs: -13` lands about -14.6 integrated after the AAC encode; -14 landed -15.1 and failed.
- Risk to watch: if every Short uses the same bars and rows, the third one looks templated. Vary the form per job and let the material differ.

## Story and direction (the creator's verdicts)

- A launch Short tells the launch: what shipped, how good (independent proof), what you can use, why it matters, thesis. A fine-print angle (Contributor mode) was rejected as "nonsensical" even though the creator had picked it from my list. Don't oversell a niche option.
- When a proof lands ("going in the right direction"), extend its story and look. Re-angling threw away progress.
- Blank-background object cutaways, bouncy pops and extruded keyword boxes read as "the cheapest motion graphics". The reference creators' cutaways sit over real footage and their A-roll does most of the work.
- Twin: primary landscape look cropped; the portrait look is the one the creator does not like.
- Make the video, not a kit demo: "make a video on X" means voice, face, footage, music and a full cut.

## What makes it look expensive (Prompt Motion analysis)

- Constrain facts, assets, brand and timing; leave the motion vocabulary to the model.
- Camera always moving at a cut; blur on fast moves; restraint and negative space; one type family, one accent.
- Real UI rebuilt from the real page, real footage, numbers that count up, word-by-word type.
- Storyboard before code; probe 20+ frames after the render, before showing anyone.

## Material

- Official launch films sit on newsroom pages as plain MP4s (about.fb.com wp-content). The server can be slow: download with `curl -C - -m 500` in a retry loop, and check the size against `Content-Length` before probing.
- Launch films burn name captions into the first seconds; pick ranges without them.
- `python3 -m tools.assets.broll.clip_official_video --crop-x` is a fraction of the leftover width, not of the frame: centre x of the subject c (0-1) maps to crop-x = (c*W - cropW/2) / (W - cropW).
- Headless captures may come back in the site's dark theme; fine as evidence, but say so.
- Find the exact line to zoom on with Apple Vision text recognition on the capture (pyobjc `VNRecognizeTextRequest`), then frame it above the caption band.
- Third-party pages (benchmark leaderboards): rebuild the values with a source credit; mark the screenshot `reference-only`.
- Facts: go to the company's own docs when coverage disagrees (the Contributor-mode default was disputed in press and settled by dev.meta.ai).

## Build and render

- `video_nested_in_timed_element`: never put a timed `<video>` inside a timed wrapper.
- Sparse keyframes freeze frames: re-encode clips with `-g 30 -keyint_min 30`.
- `gsap_non_transform_motion`: switch knobs and sliders move with `x`, not `left`.
- The HyperFrames render cancels itself when the parent session exits (`render_cancelled_parent_exited`); run it in the foreground.
- ACE-Step on this Mac: 16 s with `thinking = false`, `batch_size = 1` works; 44 s and any run beside a render run out of MPS memory. Extend instead.
- Disk filled to 0.3 GB once mid-session; check `df -h /System<local-path>` before long renders.

## Frame-probe catches (fix these before review)

- Content stuck in the top half with an empty bottom.
- Docs text too small at phone size; zoom to about 2x on the key line.
- The caption band covering the key line on a zoomed page.
- Labels on a filled bar disappearing (blend modes); move the label outside.
- A big number clipped at the frame edge by an end zoom.
- A count-up showing misleading in-between values (count from value minus 9 instead of from 30).
- Title text colliding with a control in a card.

## Haiku 5.5 Short (2026-10-13): layout collisions become a check

- The creator on v3: the "2% of the price" kicker sat 7 px under a two-line source line, and the floating source label on every page zoom covered page text ("that source ... is covering certain parts of the screen"). Frame probes had shown both; nobody measured them.
- Fixes in the builder: page sources live in a header band across the top (solid to y 276, fading out by 380), so pages scroll under it like a header; on rows with kickers, the kicker sits right under the rows and the source line under the kicker.
- `tools/editing/editorial/check_layout.py` (run by `--check`) measures it now. On v3 it found 17 errors; v4 passed with 0. Captions over page text are counted as notes, not failures: the pill is the approved design.
- Forms reused from the Meta Short: rows, page-zoom, presenter (chips, cta). New: rows `kickers` and per-row `at`; pages rebuilt verbatim when they render client-side (Anthropic's essay, OpenAI's post, Anthropic's pricing section).
- The verifier read "100,000" as digits and failed a correct line; it now speaks large numbers.
- Word-by-word captions (2026-10-15): `caption_words` in scenes.json points at the narration timing; script words are matched to whisper words (difflib, then a fuzzy pass for names like METR/"meter"). The creator: "this looks fine". Default from now on.
- Posting cuts (the creator, 2026-10-18): one master with the music bed for every platform; `"music": null` (a clean cut) only if the creator asks for one. The older clean/`-music` split is retired.

## Talking-head test (2026-10-18, memory-video passage, 5 renders)

- **v1:** the closing word went fully behind the head. The head-track median for the whole clip (top y 505) hid that the creator leans in for the close (top y 177 to 361). Fix: place each effect from the head position during its own line; with no headroom, the word goes in a paper slab in front.
- **v1:** a punch-in during the close raised the head further. Don't punch in where the head already fills the top.
- **v1:** file chips overflowed the drop zone. Chip widths are now measured at about 19 px per character at 28 px.
- **v2:** rendered past a failed check, because the command chain tested a `grep`, not the check's exit code. Render only on `Check passed`.
- **v2:** the slab box was visible from frame 0 and covered the opening line; only its letters were hidden. Containers of late effects must be hidden too.
- **v3:** the slab's label wasn't offset, because the label variable was emptied before the offset check. In slab mode the label now rides inside the slab, on paper; a grey line over dark hair doesn't read.
- **v4:** rising letters showed below the slab over the hair. Fix: `overflow: hidden` on the slab.
- `remove-background` lost blown-out skin on the lit cheek. Text behind the head stays above the hairline.

## Talking-head v8 (2026-10-19, 46 s passage, 11 effects, built after the parallel effect sessions)

- **Effects are modules now** (`tools/editing/editorial/th_effects/`, one per family). Four sessions built 16 kinds in parallel without touching shared files, and the self-test renders every kind's EXAMPLE. A new kind is a new module plus a spec in make-motion-graphics/references/effects/.
- **The storyboard paid off before any render.** It caught a label sitting on its big word (HARNESS) and a behind-the-head word colliding with the tracker (LEARNING). Rule: a big word goes into the slab when there's no room under its label and the tracker.
- **Index-panel numbers:** count the numbers shown, not the list entries (an item may step back to an earlier number).
- **Glyphs are taller than their line box.** The slab label needs padding below it, or the layout check flags the overlap.
- **Placeholder text** must clear 3:1 contrast (#8f897f on white). The send arrow on the accent is a known 2.95:1 warning.
- **Sound cue names** are relative to `sfx_dir` with no `.mp3`. The mixer keys peaks by that name, so hits land on their peak, not their file start.

## Talking-head v9 (2026-10-19, production quality)

- The creator on v8: "There were issues in the production quality." Measured against the source, the composition was clean where nothing was punched in (mean difference 3.6, same sharpness). The loss came from `auto_punch` firing on every 4-word caption chunk: 39 punch-ins in 46 s, each upscaling a 1080-wide take 6%.
- Fixes:
  - Auto punches land on sentence boundaries at least 3 s apart (`punch_gap`).
  - Feed the take at its native crop (1215x2160 from a 4K master), so a punch downsamples instead of upscaling.
  - The cut-out is mounted only when a word actually sits behind the head. That also made the render 3x faster.
  - The phone copy is encoded at crf 23 with 160k audio (crf 25 was too soft).

## Compositing kinds (2026-10-19, tenfoldmarc study)

Eleven kinds that use the cut-out as a layer (depth, walls, panels, motion modules), built after the creator's "zero good
animations" note on the claude-edits rough v1. Checked on the test take at normal and lean-in headroom, then on one
46 s sampler (`talking-head-test/sampler-2026-10-19/`).

- **The matte drops lit skin, so every fill has a head-shaped hole.** A fill behind the cut-out (green-screen's ink,
  wall, ui-world) showed through a window-lit forehead and cheek. `_head.head_oval` (hairline to chin, 96% of the
  face width; an ellipse narrows at its top, so it stays inside the hair) is cut out of every fill, so the take's own
  face shows there. Green-screen shows its fill only while the head holds still: a fill over a moving head shows holes.
- **clip-path paths use the nonzero rule.** Frame-break clips the take to card ∪ head oval. An anticlockwise oval
  cancelled the clockwise card and cut a hole in the face. Draw every subpath clockwise.
- **A blurred backdrop needs a heavy blur.** At 34 px the blurred head made a dark aura behind the real one; 90 px at
  brightness 0.42, scaled 1.35, reads as plain shade.
- **Module class names collide with the builder's.** ui-world's `.row` picked up the rows form's white 210 px card and
  broke the prompt box. Prefix every class or nest it under a `th-` parent with a name the builder does not use.
- **One `<mark>` per word, not per letter.** Per-letter highlights overlapped and failed the occlusion check.
- **The check sees the cut-out video as opaque.** Behind-layer text is marked `data-layout-allow-occlusion` by the
  builder now (OCCLUDE), not by each module.
- **Every headroom kind needs a lean-in fallback.** On the lean-in window the head fills the frame: headline-wall's
  cards vanished behind it, ui-world's prompt box hid, and chart-line ran downhill. Each now moves in front over the
  hair (on paper where ink would sit on dark hair), the same rule as giant's slab. Run `python3 -m tools.editing.editorial.effect_preview <kind>
  --start 19` for every new kind.
- **Close-ups change the geometry.** Marc films wide; the creator's face spans about 700 of 1080 px. Orbit rings the crown,
  not the chest; frame-break lets half the head out, not all of it; green-screen scales the creator to 0.75 with his bottom
  edge on the frame's.

## Sampler v02-v03 (2026-10-19)

- **A note on an effect means repair it.** On v02 I answered "not a fan" and "extremely weak" by blocking frame-break
  and dropping chart-line; the creator's rule (claude-edits v3) is fix, don't remove, and a fix changes only what the note
  names. The block is gone; both are repair work.
- **Check the take's first frames.** The v8 46 s take began with 2 frames of another video's sketchnote page (the cut
  was taken from the memory video's edit a few frames early); the cut-out's first 3 frames were empty. The creator: "First
  frame itself is of the wrong video" (N006). Look at frames 0-5 of any take before building on it.
- **Builder class collisions are a self-test check now** (`css_collisions`): `.row`, `.chip`, `.bar` and `.full` leaked
  the builder's own rules into effects (ui-world, shell, swatch, jiggle-delete). Prefix effect classes `th-<kind>-`.
- **A slow return eats the end of a short line.** With the 0.9 s return, a 2.5 s shell lost its tag; give a staged
  effect 3 s, or move the next effect's start a little, so the payoff holds for half a second before the return.

## Effects eval, first full run (2026-10-19)

`tools.editing.editorial.effects_eval` runs every kind through the take check, `hyperframes check`, the layout check and the motion check at
normal headroom (start 0) and a lean-in (start 19). The first run failed five kinds the self-test had passed:

- **Typing into a centred line must not reflow.** type-on and title-card revealed letters with `display`, so the
  centred word re-centred on every key and typed letters slid 28-71 px a frame. Letters now hold their place with
  `visibility`, and the caret is one zero-width mark per gap that turns on as its letter lands.
- **Anything already on screen eases in and out.** wipe-compare's divider swept from rest on `power3.out` and leapt
  86 px in its first frame. `power2.inOut` or `sine.inOut` for moves of a visible element; a sweep's length never
  exceeds the gap to the next `fromTo` on the same property (an overlapping `fromTo` snaps back).
- **Headroom text needs the lean-in slab.** type-on's ink line sat on the creator's hair at the lean-in (1.2-2.7:1 contrast);
  it now types inside a paper slab when the head top is within 110 px of the line.
- **Full-screen kinds take the captions out.** reel-feed is a whole phone screen with its own handle and caption
  lines, so the creator's captions step out while it is up, the same as green-screen and shell.
- **An effect's front clip sits under its own front parts.** green-screen's clip was mounted after the front layer and
  covered its tag; front clips now mount before it at the same z.
- **A check that stops early hides the next one.** reel-feed's contrast failures stopped `--check` before the motion
  check ran; fixing them surfaced a take snapping back 4 ms before the feed covered the frame. Re-run the whole chain
  after every fix.
- **The jolt rule is about starting at full speed, not moving far.** A 1920 px ease-in whip moves 59 px in its first
  frame and is fine; the rule now also requires that first frame to be the fastest. Re-run on a copy of the old
  jiggle-delete build (expo.out reflow) still flags it (18 findings), so the loosening lost nothing.
- **Off-screen and covered moves are not seen.** The motion check skips elements outside the frame, and take jumps
  under an opaque full-frame effect marked `data-covers-frame` (reel-feed, title-card). A gone card is also hidden.

- **Clips an effect plays need a keyframe every second.** The grid's reel clips (2026-10-20) were cut with ffmpeg's default GOP (keyframes 3-8 s apart); HyperFrames seeks every frame and warns "sparse keyframes... seek failures and frame freezing". Cut any clip a grid, video card or file drop plays with `-c:v libx264 -r 30 -g 30 -keyint_min 30 -movflags +faststart`, and read the render's compiler warnings before sending.

- 2026-10-20 (stage-split preview 1). A hair matte from remove-background keeps chunks of a bright window where dark
  hair meets it, and clean_matte.py can't drop them (they touch the hair). Over a dark stage they read as "this white
  thing right next to my hair". `tools.editing.editorial.crown_matte` weighs the edge band by brightness outside the face. Matte the source
  the effect actually shows (the landscape twin render), not the 9:16 crop scaled down. And a reference's hard cut
  only works when the video lives in that layout; dropped into a full-frame Short it reads as "very off", so glide in.

- 2026-10-21 (memory passage v13). A take cut from a long video can carry the next shot in its last frames: the
  passage ran on into the long-form's neural-net drawing at 45.97 s, so the Short's final frame, which phones show as
  the poster, was the drawing ("Is my face not there? This is a weird snapshot."). End the build before any shot change
  (head_track shows no face there), and verify_short_render.py now fails a cut that jumps in its last half second
  (`ends_on_another_shot`, end_jump > 40; the v13 end jumped 70, v14 4).
- 2026-10-21 (Claude Duet launch Short v1). The cta pill's down-arrow showed as a squashed oval on the creator's phone ("that
  arrow sign for comment down is just squished. Why is that happening? So we are not like looking into those things
  properly"). The ask ran about 1,140 px wide at 46 px in a 1,080 frame, and the flex row shrank the round icon to 30x54.
  Fixed in the builder (`cta_html`: the icon never shrinks, a long ask steps its font down to fit one line) and the layout
  check now measures shapes every 0.2 s: `squished` (a round icon off square by more than 2 px, a logo drawn off its
  file's aspect) and `spills` (a pill, chip or card whose content is wider than its box). Re-run on the v1 build with the
  bug put back: FAIL squished 30x54. Same video: company rows read better with the company's real logo beside the
  product name ("I would rather recommend using logos"); light footage (Anthropic's lavender film) needs `credit_dark`.
- 2026-10-21 (Claude Duet launch Short v2). The take's `cards-split` looked "very cheap because it's empty and it's just
  like not carefully put... Things are not aligned... this is not the correct graphic I would choose here". The form was
  built for the Meta Short: three 520 px cards, each with a logo filling its lower half. Used without logos, two thirds of
  every card stayed blank, and the `.who` label has a left inset but no right one, so "Personal agents" (34 px) ran into
  the card's right edge. Never use a form with its slots unfilled; pick the graphic that shows what the line says (here,
  an opinion about adoption, not three labels). The frame probe showed the empty cards and nobody flagged them.
- **The seek check flagged every twin video as missing (ai-security-race, 2026-10-22).** `--check`'s determinism step
  (`tools/motion/runtime/determinism.py`, via `probe.js`) counted every failed request as `asset-missing`, and Chrome aborts a
  `<video>`'s range request (`net::ERR_ABORTED`, resource type media) whenever it seeks or swaps buffers. The files were
  there. `probe.js` now ignores aborted media requests only; a real miss (`ERR_FILE_NOT_FOUND`) still blocks. Reused
  forms on this Short: headline (with change), page-zoom, rows, footage (still sequence for a headline stack built from
  registered captures), cards-split and presenter; no new forms.
  - **verify_short_render.py failed a correct line (0.79) because whisper wrote "$50" for "fifty dollars"** (ai-security-race, 2026-10-22). norm() now spells "$N" as "N dollars" before matching.
- **Rows never lined up, and the Short was text everywhere (ai-security-race v1, 2026-10-22).** The rows card put names
  at a fixed x 150 (a logo slot even with no logo), a fixed top (so shrunk names sat high) and guessed widths at 30 px a
  character ("Companies broken into" ran into "100+"). Now a centred flex card sized from measured text (`row_sizes`:
  Pillow with Inter's opsz and weight axes and tabular digits, like Chrome), and `tools.editing.editorial.check_layout` fails `misaligned`
  rows; run on v1 it found all 13 faults. The creator also asked for pictures over text: v2 used the new picture forms
  (`tools.editing.editorial.ed_forms`: tiles, counter, icons, logo-wall, squeeze, race, checklist, stack) and the stage split with a race
  on the stage for the take. The layout check caught the new forms' first-draft faults (tilted stack cards, a pin
  over the source line, crowded counter labels) before render; the frame probe caught icons bunched at the top.
