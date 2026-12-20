# Talking-head effects library

Per-line motion devices that sit on a single talking-head take: one graphic per spoken line, in the headroom or
behind the head, gone when the line ends. Learned from Justyn Berkovits' Claude-edited reels (study:
`<banks>/research/creator-studies/2026-10-justyn-ai/effects-catalogue.md`, his 18 named effects read
frame by frame). We take the devices, never his assets, palette or type: every effect renders in the creator's editorial kit
(`<brand>/styles/editorial-v1-9x16/`, Inter, ink and paper, one accent).

Built as the `talking-head` form in `../../tools/editing/editorial/build_composition.py` (effect kinds
below). Placement comes from `tools/editing/editorial/head_track.py` (the head box) and the presenter
cut-out from `npx hyperframes remove-background` (text behind the head).

## Rules every effect follows

0. **Composite, don't decorate.** A talking-head Short reframes the creator (smaller and lower, for headroom), swaps the
   background behind the cut-out on several sections, and uses at least one depth effect (orbiting carousel, big type
   behind the head). The small headroom cards are accents. The creator on rough v1 of the claude-edits Short (2026-10-19):
   "zero good animations... none of the good backgrounds".

0b. **The effect says what the line says.** Its content illustrates the spoken words. When no kind fits a line that
   matters, build one (the creator on sampler v02: "the app around the AI model... should have a graphic there" became `shell`).
   Never fill an effect with whatever is handy (the creator on the sampler, 2026-10-19: an app window on "you don't need an
   app" "made no sense"; his covers behind "most people get it wrong" had "no logical coherence"). A named app is
   shown as that app's real screen: `ui-world` with `app` (skins in `tools/editing/editorial/th_effects/_apps.py`, reference in
   `../app-ui/README.md`).

1. **One effect per line.** It enters on its cue word (from the word timings), holds while the line is spoken and
   leaves before the next effect enters. No two effects on screen at once.
2. **Never on the face.** Cards and bars sit in the headroom band (y 0 to the head top) or across the lower body;
   big words may cross the head band only as `behind` layers, under the cut-out, so the head covers them.
3. **Text moves, the camera barely does.** Type-on, drop, deal, strike. Punch-ins stay rare (Justyn's camera-move
   time halved when he switched to this style; text on screen rose to 90% of frames).
4. **Fast in, fast out.** Entrances 0.25 to 0.45 s with expo/power3 ease-out, exits 0.2 s. No bounce, elastic or
   back ease, even on drops (the editorial grammar bans them; Justyn's drops bounce, ours land with expo.out).
5. **Inside the safe box.** Everything sits in the editorial content box (x 96-984, y 220-1580). On a tight
   talking-head crop the headroom band is only y 220 to the head top (about 285 px on the 2026-10-18 test), so
   headroom cards stay small and big words go `behind`.
6. **Two type voices.** A big word (Inter 800/900) with a small label line (Inter 500) above it.
7. **Captions stay small and low**, word by word in the dark pill; the effect carries the emphasis.
8. **Centred.** Every effect is horizontally centred (the creator's rule for 9:16 overlays), even the type-on line.

## Effect kinds

Code: one module per family in `tools/editing/editorial/th_effects/` (contract in `tools/editing/editorial/th_effects/__init__.py`).
Preview any kind on real footage with `python3 -m tools.editing.editorial.effect_preview <kind>`; storyboard a whole
build with `tools.editing.editorial.storyboard`. Status: `seen` = in a test the creator has watched; `built` = built, previewed at normal and
lean-in headroom, waiting on his watch.

| Kind | Module | What it does | Use it for | Justyn's name | Spec | Status |
|---|---|---|---|---|---|---|
| `type-on` | text | A short line types on with a block cursor in the headroom | The hook, a question | Kinetic hook | (this file) | seen |
| `strike` | text | A big word drops in behind the head, then a red bar strikes it (paper slab when no headroom) | A myth, "it's not X" | Gravity drop | (this file) | seen |
| `giant` | text | One huge word behind the head with a small label (slab when no headroom) | The thesis word | Giant captions | (this file) | seen |
| `giant-caption` | kinetic | A word on a block rises from over the hair to its place as it grows; a second-voice companion slides in under it; wipes off left | Emphasis on one word, the reference's way | Giant captions | (kinetic.py) | built 2026-10-19 |
| `gravity-drop` | kinetic | A second-voice label, then each letter of a huge word falls in from above the frame and lands hard; falls out of the bottom at the end | One heavy word | Gravity drop | (kinetic.py) | built 2026-10-19 |
| `kinetic-hook` | kinetic | A small kicker shrinks up while one or two huge lines type on behind a block cursor | The opening hook | Kinetic hook | (kinetic.py) | built 2026-10-19 |
| `film-look` | looks | The frame warms and softens with moving grain and a vignette, eased in and out | A mood switch, "cinematic" | Film look | (looks.py) | built 2026-10-19 |
| `deck` | cards | 2-4 cards deal in and fan; a brand card carries its real logo (`logo` slug from the logo kit) and gets a soft pop as it lands (the creator, 2026-10-19) | Sets, brands, "same for everyone" | Storyboard deck | (this file) | seen |
| `file-drop` | cards | File chips fall into a dashed zone; a badge lands | Files, memory, inputs | File drop | (this file) | seen |
| `tree` | cards | A file tree card builds row by row | Folders, "your system" | (ours) | (this file) | seen |
| `prompt-bar` | ui | A chat input types a prompt; send turns to a check | Asking an AI | Prompt bar | (this file) | seen |
| `flap` | flap | A split-flap board rolls to a word or number | Places, big numbers | (the "3 styles" reel) | (this file) | seen |
| `timeline` | ui_apps | A dark editing timeline with a running playhead | Editing, process | NLE timeline | [timeline.md](timeline.md) | built |
| `jiggle-delete` | ui_apps | iPhone edit mode: app icons wiggle and get removed | Replacing tools | Jiggle delete | [jiggle-delete.md](jiggle-delete.md) | motion fixed 2026-10-19 (no jolts); in review |
| `comment-ask` | ui_apps | A comment bar types the keyword or question and posts; `drop` variant | The closing ask (the creator's one-ask rule) | Comment CTA / drop | [comment-ask.md](comment-ask.md) | built |
| `video-card` | frames | A 16:9 card with a play button | Pointing to the long video | Video card | [video-card.md](video-card.md) | built |
| `grid` | frames | The creator's own Short covers tile across the headroom | Volume, "look how many" | Playing grid | [grid.md](grid.md) | built |
| `phone-frame` | frames | The take shrinks into a phone and grows back | "This is the reel" | Title card (phone push) | [phone-frame.md](phone-frame.md) | built |
| `title-card` | frames | The one full-frame card, max 1.6 s | Section break | Title card | [title-card.md](title-card.md) | built |
| `reel-feed` | frames | A whip into a small feed of the creator's own Reels | Social proof | Reel feed | [reel-feed.md](reel-feed.md) | built |
| `wipe-compare` | compare | Before/after divider sweeps the whole frame | Any improvement | Grade slider | [wipe-compare.md](wipe-compare.md) | built |
| `swatch` | compare | An eyedropper fills colour chips with hex codes | Brand, colour, design | Eyedropper grade | [swatch.md](swatch.md) | built |
| `logo-strike` | compare | Real app logos pop in, get struck, tumble off | Dropping a tool | Icon strike | [logo-strike.md](logo-strike.md) | built |
| `index-panel` | objects | Persistent centred "02 / 05" tracker strip; others move below it | List videos | Index panel | [index-panel.md](index-panel.md) | built |
| `ticket` | objects | An admit-one ticket slides in and gets punched | Launches, early access | (the "3 styles" reel) | [ticket.md](ticket.md) | built |
| `calendar` | objects | Tear-off pages flip to a date | Dates, "months ago" | (the "3 styles" reel) | [calendar.md](calendar.md) | built |
| `stamp` | objects | A rubber-stamp badge slams in | Verdicts, "shipped" | (the "3 styles" reel) | [stamp.md](stamp.md) | built |
| `frame-break` | depth | The take shrinks into a phone-shaped card on ink, cut at the chin; his whole head rises out over the bezel | "The app around the model", "this is the frame" | (tenfoldmarc: frame break) | [frame-break.md](frame-break.md) | repaired 2026-10-19 (phone bezel, whole head out, solid matte, 0.9 s return); needs a mid-shot take, on a tight close-up the card is a strip |
| `stage-split` | stage | The full frame dissolves into a wide card anchored to the bottom (87% wide, top edge y 1407) playing the landscape source of his take; only his crown breaks over the edge; a dark dot-grid stage above with a title and items that build; one caption word above his head; dissolves back out | Whole explainer stretches, "here is how it works" | (Kallaway: split stage) | [stage-split.md](stage-split.md) | built 2026-10-20, matched against Kallaway's Reel (`creator-studies/2026-10-kallaway/fidelity/`); dissolve in and out approved by the creator 2026-10-21 |
| `green-screen` | depth | The creator small in a phone at the bottom on ink, a clip or still playing in a card above him; captions step out | Reacting to a launch demo, a post, the long video | (tenfoldmarc: green screen) | [green-screen.md](green-screen.md) | rebuilt 2026-10-19 in a phone (no matte); in review |
| `orbit` | depth | Covers or app logos circle his crown; the far ones pass behind his hair | "All of these", a set of tools, volume | (tenfoldmarc: orbit) | [orbit.md](orbit.md) | built |
| `cover` | depth | A magazine cover: masthead behind the head, hairline frame, kickers | The thesis word, a named idea | (tenfoldmarc: cover story) | [cover.md](cover.md) | built |
| `wall` | walls | The room behind him fills with a wall of his own covers, fading out at the shoulders | Volume, "I've made 40 of these" | (tenfoldmarc: couch wall) | [wall.md](wall.md) | built; only when the line is about his body of work |
| `headline-wall` | walls | Real headlines and posts pin up on the wall around his head; a search bar types the question | "Everyone is saying", proof | (tenfoldmarc: headline wall) | [headline-wall.md](headline-wall.md) | built; only with real headlines about the line's claim |
| `ui-world` | walls | The room above his shoulders becomes a paper app canvas and a prompt types into it | Asking an AI, "you just type" | (tenfoldmarc: ui world) | [ui-world.md](ui-world.md) | seen; app skins (chatgpt, claude, grok, gemini, telegram) built |
| `checklist` | panels | An ink card: title, "N of M" counter, rows that type in and tick | Steps, "three things" | (tenfoldmarc: checklist) | [checklist.md](checklist.md) | built |
| `window-reveal` | panels | The take pulls back into an app window; a task panel ticks and a waveform "rendering" bar fills | What the agent did, process | (tenfoldmarc: pull-back reveal) | [window-reveal.md](window-reveal.md) | seen; kept on rough v2. Only on a line about what an agent did (not "you don't need an app") |
| `shell` | panels | The creator small in a phone at the bottom on paper; above him an "AI model" chip appears, an app window draws itself round it and a tag lands | "The app around the model", wrappers, harnesses | (the creator's ask, sampler v02 N007) | [shell.md](shell.md) | rebuilt 2026-10-19 in a phone; in review |
| `zoom-through` | motion | A fast blurred push to black, then a burst back out (no speed lines) | A beat change between two thoughts | (tenfoldmarc: zoom-through cut) | [zoom-through.md](zoom-through.md) | seen; speed lines removed ("I do not like that line zooming effect"); the push waits on a watch |
| `chart-line` | motion | A full-width line chart behind his hair: grid, ringed nodes drawn by a travelling glowing dot, the last segment climbing in the accent over a filled wedge, a pulsing peak | A real number that jumped | (tenfoldmarc: chart grow) | [chart-line.md](chart-line.md) | rebuilt 2026-10-19 against the reference; in review |
| `swarm` | swarm | A flock of small birds (or paper planes, sparks) circles in depth (behind the head, across the chest), parts round hands and follows cues: gather on a palm, ring the crown, scatter | Many small things moving as one: agents, messages, tokens | (flocking reel) | [swarm.md](../../../make-reactive-effects/references/reactors/swarm.md) (optional Wave 2 `make-reactive-effects`, if installed) | optional Wave 2 (`python3 -m tools.motion.reactive.reactive probe`, if installed) |
| `film-look` | — | Warm, grain, halation | Mood | Film look | — | not planned (grade-video owns grading) |

Builder-level options (not kinds): `caption_style: "small"` with face-aware placement (under the chin), `auto_punch`,
per-effect `sfx` / `land` / `sfx_gain` landing hits (written to `build/sfx-cues.json` for `tools.editing.editorial.mix_composition`).

A kind becomes `seen` once the creator has watched it in a test; record his verdict here with his words.

## Verdicts

- 2026-10-18: the library started from the Justyn study. The first five kinds are built and were proven on a 28 s
  test (`<banks>/research/talking-head-test/renders/talking-head-test-v5.mp4`,
  a passage of the memory video). `strike` and `giant` gained a slab fallback: when the head fills the top of the
  frame, the word sits in a paper slab over the hair instead of behind the head. Waiting on the creator's watch.
- 2026-10-18, v5 watch. The creator: "The subtitles are overpowering it, but for the most part I think it's decent. I like it
  actually a lot. It's much better." He asked for "a little more effects". In response, talking-head scenes now use
  `caption_style: "small"` (4 words or fewer, lighter pill), and the test has 8 effects in 28 s with three new kinds
  (`prompt-bar`, `flap`, `tree`): about one per spoken line. v7 waits on his watch.
- 2026-10-19: effects split into modules; four parallel sessions built 16 more kinds (ui_apps, frames, compare,
  objects), each previewed at normal and lean-in headroom. Builder gained face-aware small captions (the creator on v7: the
  captions "come over my face"), landing hits, auto punch and the storyboard. v8 (a 46 s passage) waits on his watch.
- 2026-10-19: 11 compositing kinds from the tenfoldmarc study (`creator-studies/2026-10-tenfoldmarc/`): frame-break,
  green-screen, orbit, cover (module `depth`), wall, headline-wall, ui-world (`walls`), checklist, window-reveal
  (`panels`), zoom-through, chart-line (`motion`). They are what rule 0 asks for: reframes, background swaps behind
  the cut-out, an orbiting carousel, big type behind the head. Builder hooks: `NEEDS_CUT`, `BACKDROP`, effect-owned
  clips, and a head-shaped hole in every fill so the matte's dropped skin shows his face, never the fill. All 11 are
  on one 46 s sampler, `talking-head-test/sampler-2026-10-19/renders/sampler--phone.mp4`, waiting on his watch.
- 2026-10-19, claude-edits rough v2 (cut-player notes N001-N005). Kept: cover masthead, window-reveal pull-back,
  orbit, ui-world, checklist, zoom-through, wall. `frame-break` needs repair (hair crop, the square, the return), not
  removal: the creator after v3, "I didn't mean to like just completely automatically remove it". Fix: restaging returns ease back over 0.8 s or more (the 0.45 s
  power3 return was "very snappy, rough"); `ui-world` marks use the logo kit (the dot-and-word Claude mark was "wrong");
  `strike` in a top slab "not looking that great" (ROUGH): that beat gets a stronger treatment.
- 2026-10-19, effects sampler v01 (cut-player notes N001-N005). `frame-break` drew his dislike again on a close-up
  and needs its repair (hair crop, card shape, return; per his fix-don't-remove rule it is not dropped). The
  speed lines came out of `zoom-through` ("I do not like that line zooming effect"). `chart-line` reads "extremely
  weak... horrendous" and needs a stronger build. Content must match the line (rule 0b): the window-reveal
  on "you don't need an app" and a wall of covers behind "most people get it wrong" "made no sense". `ui-world` got
  real app skins ("it should look like Telegram"). `green-screen`: captions leave while the creator is low ("they're on my
  face"), the fill stops at the shoulders so dropped hands and shirt edges show the take, and the hair edge is
  choked 2 px. Bug fixed: an auto punch-in inside a restaging effect snapped the take out of its window ("my photo
  is also not aligned"); auto punches now skip `RESTAGE` kinds.
- 2026-10-19, claude-edits v3 (the creator, next to v2): v2 was better; our effects are well below the reference creator's
  ("he was doing them so much better than how you are doing each of these"). Next: a side-by-side fidelity pass, each
  effect against his frames, before more edits.
- 2026-10-19, after sampler v03 ("you probably did not use Skill Creator... they are not created properly at all"):
  foundations first, then repairs, each measured. check_take.py (the v8 take had another video's frames at both ends,
  and its cut-out ran a frame late), clean_matte.py --head (face holes from a median 10% of the head to 0), auto punches
  off every effect line, check_motion.py (jolts and take jumps at full frame rate) in --check, a class-collision
  self-test, and effects_eval.py (every kind through every check at normal and lean-in headroom). Repairs: shell and
  green-screen moved into a phone (the creator's idea), jiggle-delete's jolts, frame-break's bezel and break line, chart-line
  rebuilt to the reference. Before/after reel: talking-head-test/effects-review-2026-10-19 (cut player).
- 2026-10-19, effects review v01 (six repairs from the sampler notes: shell, green-screen, ui-world Telegram, jiggle-delete,
  chart-line, frame-break; before left, after right). The creator: "The right side is definitely way better than the left side, so I
  like the right side." The review was rendered with a silent audio track (-91 dB), so he heard nothing; review renders should carry the take's voice. The repairs pass the effects eval.
- 2026-10-19, size / zone / travel pass (fidelity gallery against the reference's 18). Chest zone for app UI
  (timeline, jiggle-delete, swatch, deck; `_head.chest_y`, captions step down to their lowest while it is up); deck
  deals real thumbnails; swatch re-grades the frame; prompt-bar restyles into the second voice after send;
  logo-strike tumbles right after the strike and a second-voice word lands; new kinds giant-caption, gravity-drop,
  kinetic-hook (kinetic.py) and film-look (looks.py). Second voice `theme.voice2`: Inter italic by default, "serif" =
  Source Serif 4 Italic (approved for vlog subtitles 2026-10-18), opt-in until the creator picks it for editorial. Waiting on
  his watch of the gallery.
- 2026-10-19, his "real feed" section (the creator picked it from the gallery: "that's something that would be nice"):
  index-panel `style: "list"` is his tall numbered list down the right third (white pill on the current item,
  upcoming items dimmed, `start`, `footer`); video-card is his big card with the clip itself playing, a serif title
  band and chapters. Both put our tight close-up into a mid-shot (`_head.reframe`, soft edges over a lighter blurred
  backdrop) because his layouts depend on his mid-shot framing. Punch-ins are dropped while the list holds the
  mid-shot. Not yet checked beside the restaging kinds (phone push, frame-break, zoom-through). Waiting on the creator.
- 2026-10-19, grid rebuilt again: the creator, on his screenshot of the reference's playing grid, "I want all of those little
  reels around my head as well, hovering and going away... that's the main one. I think you focused on the wrong one."
  grid now takes `reels` (the creator's own published Shorts, playing), 4 x 2 on its own (take in a mid-shot) or 3 x 2 left of
  a list panel, behind the cut-out, hovering, then up and out. The count chip is gone (the reference has none).
- 2026-10-19, mid-shot backdrop: the creator liked the rebuilt grid ("much, much better") but the dark border around the
  shrunk take "looks off... not centered and shaded correctly". The mid-shot's backdrop is now the take's own frame,
  lightly blurred and aligned (`th-bd-soft`), and the take shifts left only 30 px beside the list panel.
- 2026-10-19, full frame by default: after watching the reference reel, the creator: "he's doing none of that... the screen
  stays as is... blurring makes it worse... just keep it as is." grid, index-panel (list) and video-card keep the take
  full frame; the mid-shot with its blurred backdrop is opt-in (`reframe: true`). The list panel is 300 px wide at
  x 744, past a close-up's cheek; the video card shrinks to end above the eyes.
- 2026-10-19, card into phone: approved by the creator ("the card into the phone works. Keep it."). A video-card that ends
  where a phone-frame starts cuts straight into the phone; beside a list panel the phone sits in the room left of
  it (scale fits the column) and the pill moves to the phone's item. Preview: talking-head-test-twin/previews/vc-handoff/.
- 2026-10-20, the Justyn rebuild approved: the creator on the gallery, "No, it looks fine... Whatever you're deciding right now
  is good." All rebuilt rows (kinetic hook, gravity drop, giant captions, prompt bar, deck, icon strike, timeline,
  jiggle delete, swatch, film look, title card, phone push, playing grid, reel feed, video card, comment CTA and
  drop, list panel) are approved. Still open: file drop (07). The serif italic second voice is now the default.
- 2026-10-20, file drop (clip mode) approved: the creator, "this looks good as well." The file lands in a dark drop zone and
  becomes the raw clip playing, with a length label. All of the reference's 18 effects are now rebuilt and approved.
- 2026-10-20: `stage-split` catalogued from Kallaway's "storytelling addictive" Reel (`creator-studies/2026-10-kallaway/layout-study.md`). The creator sent it as the version of the head-out-of-the-frame look he means ("this one bruh"): a wide bottom card where only the crown crosses the edge, unlike `frame-break`'s small card with the whole head out. Not built; not used in the posted claude-edits Short (the creator: no re-make of that video).
- 2026-10-20, stage-split preview 1, the creator: "The transition feels very off... the quality just feels a little off... there is this white thing right next to my hair, so the masking is not done properly." Fixed in place: the hard cuts became a 0.6 s glide from full frame into the card and back; the crown now comes from a matte made on the landscape source and cleaned by `tools.editing.editorial.crown_matte` (the window chunk is gone). Waiting on his watch of preview 2.
- 2026-10-21, stage-split preview 3: the 0.6 s glide still read as "very snappy" and as steps ("you make me smaller... in the box, then my head comes out... cut, cut, cut"). Between A (dissolve, 0.5 s) and B (slow glide, 1.1 s) the creator picked A: "I think the first one is better than the second one. The split dissolve." The dissolve is the default.
- 2026-10-21, memory-video passage v12 (`talking-head-test/v8/scenes.v12.json`, render `v8/renders/talking-head-test-v12.mp4`): the v11 test (46 s, 2026-10-19) rebuilt with everything approved since: blue accent, serif second voice, full frame, cover masthead, phone push, logo deck without per-card pops, Telegram skin, jiggle-delete, gravity drop, stage-split (dissolve, the landscape master as its card, x 656 at +31.933 s), title card, giant caption, glitch-word strike, flap; four hits and the music bed 5 dB under. The take and cut-out were re-cleaned (check_take --fix: stray frames, cut-out 18 frames long; clean_matte --head). Verify PASS (-13.8 LUFS, every line 0.91+). Waiting on the creator's watch.
- 2026-10-21, memory passage v13: the creator on v12, "The last slide needs to get fixed... it's from the old image. We have an ending one where we say 'Follow us'... That should come in the end as well. The rest is pretty decent." The flap board (old look) became the kinetic hook (REAL TIME); the last 1.5 s are the playing grid of his Shorts with a "Follow for more like this" pill. Talking-head scenes now take the closing `cta` pill (builder), like the presenter form.
- 2026-10-21, memory passage v14: v13's last frame was the long video's next shot (the creator: "Is my face not there? This is a weird snapshot."); the passage now ends at 45.85 s, before that cut, and verify checks the last half second for a shot change.
- 2026-10-21, memory passage v14 approved by the creator: "Awesome, I like it." The full talking-head toolset (cover, phone push, logo deck, Telegram skin, jiggle-delete, gravity drop, stage-split dissolve, title card, giant caption, glitch-word, kinetic hook, playing grid with the follow pill) works on his real footage as well as the twin.
- 2026-11-11: `swarm` added on the creator's go ("go ahead and build the pixi version") after he shared a reel of a flock steered by the presenter's hands. Built and looked at on a synthetic stand-in take only (a cloud session has no footage); `tools.motion.reactive.hand_track` is new and its Vision call is untested. Next: a 20 to 30 s scratch take of the creator with his hands moving, `python3 -m tools.editing.editorial.effects_eval --kinds swarm`, then his watch. *(optional Wave 2, if installed)*
- 2026-11-11, `swarm` first look (contact sheet of the synthetic test). The creator: "they don't look like lil birds like there is no detail to them". The default shape is now `bird` (head, beak, body, forked tail, two swept wings that beat and bank); `plane` and `spark` stay as options.
- 2026-11-11: `swarm` moved to its own skill, `make-reactive-effects` (reactor in `tools/motion/runtime/reactive/`, spec and probe there), on the creator's go to make reactive graphics a skill he can extend. The `swarm` kind here stays a thin placement module.
