# Vertical layouts (9:16, 1080x1920)

The layout vocabulary for Shorts, Reels and TikToks. Every beat in a short visual plan uses exactly one of these layout IDs. `tools.planning.visuals.check_visual_plan` reads the same IDs, face weights and default text boxes, so change both together.

Coordinates are pixels on the 1080x1920 master, origin top-left, boxes written as `[x0, y0, x1, y1]`.

## Sources and confidence

| Value | Source | Status |
|---|---|---|
| Master size 1080x1920 for Reels, TikTok, Shorts | `../social-derivatives/references/platforms.md` (recorded 2026-10-10) | Recorded; platforms.md says re-check before relying on a number |
| Critical content inside x=96-984, y=220-1580 | `<brand>/DESIGN.md`, "Portrait video" | Brand rule, profile-owned |
| Per-platform UI bands and right-rail width | Not recorded anywhere in the workspace yet | **Needs verification**: screenshot one posted Short, Reel and TikTok at phone size and record the measured bands here |
| Cut cadence 2-4 s | Not measured in the corpus (transcripts only) | **Hypothesis**; see the cadence section |
| Full-page caption band y 1380-1580, art centred in y 220-1360; seam captions at y 880 on splits; split face = native 1080x960 crop at x 420, y 120 of the landscape twin; full face = 608x1080 crop; no captions on a page that carries its own labels | Voice-clone Short pilot, `VID-YYYY-MM-example` rough cut v4 (`scripts-build/assemble_v4.py`, `captions_v3.py`), which the creator approved ("I absolutely love it") | **Confirmed by the pilot (2026-10-12)** for full graphic pages and 50/50 splits; not yet tried on full-face, screen or B-roll beats |

## Safe zones

Use one shared safe box for all three platforms, taken from DESIGN.md:

- **Safe box:** `[96, 220, 984, 1580]`. All required text, faces' eyes and mouths, logos that carry meaning, and the active UI region of a screen recording stay inside it.
- **Top unsafe band:** y=0-220 (status bar, platform tabs, search, Shorts title chip). Background, footage and decoration only.
- **Bottom unsafe band:** y=1580-1920 (caption text, handle, music ticker, progress bar, YouTube's subscribe row). Footage may run under it; no text, no faces' key features.
- **Right rail:** x=984-1080 per DESIGN.md. The like/comment/share/remix column on Reels and TikTok is likely wider than 96 px and sits roughly in the lower two thirds. **Needs verification.** Until measured, keep text and active UI off x>930 between y=900 and y=1580 as a cautious margin. The default text boxes below already do; the checker warns when an explicit `text_box` enters it.
- **Left margin:** x=0-96, decoration only.

Per-platform notes (all **needs verification**, do not treat as measured):

| Platform | Expected difference from the shared box |
|---|---|
| YouTube Shorts | Bottom band carries title, channel row and subscribe; probably the tallest bottom band of the three |
| Instagram Reels | Right rail icons plus caption text over the bottom; caption expands when tapped |
| TikTok | Right rail with avatar, like, comment, share, sound disc; caption and sound line bottom-left |

Because the creator posts the same master to all three, plan against the shared box and confirm with one posted test per platform before tightening or loosening it.

## Caption band

Burned word captions follow DESIGN.md: Inter Semi Bold, at most two lines, opaque or near-opaque backing over variable footage.

- **Default caption band (face beats):** `[150, 1180, 930, 1440]`. Lower middle, narrowed to stay off the right-rail caution margin, above the bottom unsafe band, below most faces' mouths in `full-face`. Not yet tested in a posted Short.
- **Full graphic page:** captions in `[150, 1380, 930, 1580]` (the caption box sits with its bottom edge at y 1580, at most two lines, Inter Semi Bold on an opaque paper backing with the spoken word on the lime highlighter). The page keeps y 1380-1580 empty and centres its art in y 220-1360. **Confirmed by the pilot (2026-10-12).**
- **Split layouts:** captions on the seam, top edge at y 880 (see `split-graphic-face`). **Confirmed by the pilot.**
- **No captions on a page that carries its own labels** (the pilot's hook page): set the beat's `captions` to `none`. Doubling the page's lettering with burned captions reads as clutter. **Confirmed by the pilot.**
- Caption from the locked script words with whisper only for timing; raw whisper text produced wrong words in the pilot.
- Each beat may set `captions`: `band` (default for non-split layouts), `seam` (default for splits) or `none`. The checker warns when a full graphic page has its own `on_screen_text` and captions are not `none`, and when an explicit `text_box` overlaps the caption band while captions are on.
- Never put captions in y<220 or y>1580, and never over the active UI region of a screen recording or under a face-PIP.

## Layout vocabulary

Face weight is how the checker counts the beat toward face time: 1.0 is all face, 0.0 is all non-face (screen, graphics, footage).

| Layout ID | Face weight | Use it for |
|---|---|---|
| `full-face` | 1.0 | Hook (default), "but" turn, opinion, caveat, thesis close |
| `full-screen` | 0.0 | Live demo, UI result, an action happening |
| `split-graphic-face` | 0.5 | A graphic that needs the creator's reaction beside it; evidence stays primary |
| `face-pip-screen` | 0.0 | Demo with the creator present, when the screen is the evidence |
| `full-graphic-page` | 0.0 | Mechanism, process, numbers: the creator's sketchnote pages |
| `broll-full-bleed` | 0.0 | Official launch footage, product shots, context |
| `text-punch-card` | 0.0 | One number or one short claim that must land |

`split-graphic-face` counts half face, half non-face, matching `visual_intent: split` in the `write-short-script` packet. `face-pip-screen` counts as non-face because the screen carries the beat and the face is a small PIP. The checker also reports the seconds in both layouts as `mixed_s`, so the creator can see how much of the plan still shows his face. (Open question for the creator: should a PIP count as part face?)

### `full-face`

- Avatar or camera fills 1080x1920. Head top at or below y=260; eyes on about y=700-760 (upper third); chin above y=1150 so the caption band stays clear of the mouth.
- Source: HeyGen landscape twin via `make-avatar-video`, cropped to 9:16 (the creator rejected the portrait twin, 2026-10-12). From the landscape twin (1920x1080), use the 608x1080 crop scaled to 1080x1920 (**confirmed by the pilot, 2026-10-12**). Since 2026-10-21 `edit-vertical-short` places the crop on the measured face per shot by default (`--fixed-crop` keeps the centred x 656); elsewhere use `face_x: "auto"` in `social-derivatives` or `python3 -m tools.editing.shared.reframe track <clip>` (eyes on this section's eye line; never blur; a sketch page or graphic is never cropped: it gets its own vertical version and plays as `full-graphic-page`, the creator 2026-10-21).
- Default text box: caption band `[150, 1180, 930, 1440]`.
- Hold limit: a face shot still needs a visual change every 4 s. A crop change counts (punch-in from 1.0 to about 1.12, or a cut to a second framing). A caption change alone does not.

### `full-screen`

A 16:9 screen recording (1920x1080 source) has to be adapted. Pick one mode per beat and record it in the beat description:

- **fit:** whole source scaled to 1080x608, centered at y=656-1264, on a brand background. Only for a beat whose point is "the whole window". UI text shrinks to 56% of source size and is often unreadable on a phone. Use for 2 s or less.
- **zoom (default):** crop a source region and scale to fill. A 608x1080 source crop scales 1.78x to fill 1080x1920. For legibility the crop should be no wider than 960 source px (scale at least 1.125x to the 1080 width). Keep the active UI inside the safe box after scaling.
- **pan:** a zoom crop that moves with the cursor or the action, eased, no faster than about 300 source px per second. Counts as a visual change at each new resting position. For a recording with a click log (`tools/assets/broll/screen_record.py`), `tools/editing/vertical/cursor_zoom.py` computes it (about 1.8x toward each click cluster, within these limits and the craft-canon camera budget) as `tools.editing.vertical.punch_in` keys.
- Prefer recording vertical (a 1080x1920 browser window) when `gather-broll` can capture it fresh.
- Default text box: none. Text over live UI needs an explicit `text_box` with backing in the plan.

### `split-graphic-face`

- **Default 50/50:** graphic panel `[0, 0, 1080, 960]`, face panel `[0, 960, 1080, 1920]`.
- **60/40 (graphic-heavy):** graphic `[0, 0, 1080, 1152]`, face `[0, 1152, 1080, 1920]`. Use when the graphic has fine detail.
- The graphic's critical content stays below y=220. The face is framed so eyes sit near y=1240 (50/50) or y=1330 (60/40), above the bottom unsafe band.
- Face panel source: a native 1080x960 crop at x 420, y 120 of the 1920x1080 landscape twin (`crop=1080:960:420:120`, no upscale). **Confirmed by the pilot (2026-10-12).** Face tracking is the default since 2026-10-21: the 1080x960 window moves onto the measured face, eyes toward y 1240 (`tools/editing/shared/reframe.py`); `--fixed-crop` keeps the fixed x 420.
- Graphic panel: a 1080x960 top panel from `design-explainer-motion` (`python3 -m tools.motion.explainer.new_short_page --kind top-panel`), critical content in y 220-860 so the seam caption at y 880 never touches art.
- Captions on the seam: top edge at y 880, box `[150, 880, 930, 1040]` for 50/50 (**confirmed by the pilot**), `[150, 1092, 930, 1212]` for 60/40 (untested), with backing.
- The creator's rule still applies: the graphic panel is a full composition built for this panel, not a small card beside his face.

### `face-pip-screen`

- Screen full frame (zoom or pan mode as in `full-screen`).
- Face PIP: 360x360 rounded square or circle at `[96, 1180, 456, 1540]` (bottom left, above the bottom band, away from the right rail).
- The PIP must not cover the active UI. If the action is bottom-left, move the PIP to top-left `[96, 240, 456, 600]`.
- Captions: `[150, 1000, 930, 1160]` above the PIP, with backing.

### `full-graphic-page`

- A full 1080x1920 page built for 9:16, never a cropped 16:9 frame (DESIGN.md: recompose from the content model).
- For the creator: sketchnote look (dot-grid paper, hand-drawn specific objects, all-caps lettering, sparse marker color), one object or step added per beat, camera following the build, ending on a zoom-out. Draw what is said and show the process happening. No side-card overlays, no repeated stock icons.
- Stack top to bottom: claim, evidence, consequence. Critical content inside the safe box.
- Art centred in `[96, 220, 984, 1360]`; y 1380-1580 stays empty for captions (**confirmed by the pilot, 2026-10-12**). Default text box: `[96, 220, 984, 1360]`. The page composer keeps lettering off the right-rail caution margin (x>930, y=900-1580).
- Look and grammar: sketchnote 9:16 v1 (`../design-explainer-motion/references/sketchnote-9x16-v1.md`): full frame at 0 s, one big hero object, a recurring object across the Short, a scale-contrast payoff, labels at least 64 px, soft sound hits only where something lands (none on strokes).
- Built by `design-explainer-motion` with `python3 -m tools.motion.explainer.new_short_page --kind full`; its `tools.motion.explainer.check_short_page` scans the render for the caption band, right rail and blank first frame, which this plan checker cannot see. Stills by `produce-video-assets`.

### `broll-full-bleed`

- Vertical footage plays native. 16:9 footage gets a center (or subject-tracked) crop: a 608x1080 region of 1920x1080 scaled 1.78x, which is visibly soft. Prefer 4K sources (a 1215x2160 crop scales 0.89x and stays sharp) or official vertical cuts.
- Keep the source's meaningful content (product, logo, the action) inside the safe box after cropping.
- Default text box: none. Credit lines for official footage need an explicit `text_box` with backing.
- Owner: `gather-broll`, with provenance and usage rights recorded.

### `text-punch-card`

- One number or one claim, at most about 6 words, set large (at least 96 px cap height) inside `[150, 700, 930, 1220]`.
- Background from the active profile or the sketchnote paper. One card per idea; hold 1.0-2.5 s.
- Default text box: `[150, 700, 930, 1220]`.

## Editorial scene jobs on these layouts

An editorial plan (`visual_style: editorial`, grammar in `../design-explainer-motion/references/editorial-9x16-v1.md`) uses the same layout IDs, so coverage and hold checks work unchanged. Each non-face beat also names its `scene_job`; the job picks the layout. All of it is built inside one HyperFrames composition by `compose-editorial-short`, centred, with the camera moving.

| Scene job | Layout | Captions |
|---|---|---|
| `source` (zoom into the real page, post or doc, measured highlight) | `full-graphic-page` | `none` when the page's own words carry the line, else `band` |
| `compare` (numbers side by side: bars, ranked rows) | `full-graphic-page` | `band`, or `none` when the numbers are labelled |
| `change` (was X, now Y: strike-through) | `full-graphic-page` | `band`, or `none` when the scene carries the words |
| `show` (official footage, screen recording, generated B-roll) | `broll-full-bleed` (screen recordings may use `full-screen`) | `band` |
| `presenter` (twin full frame, or split top with cards) | `full-face` or `split-graphic-face` | `band` on full frame, `seam` on splits |
| `structure` (cards, timeline) | `split-graphic-face` with cards in the top panel, or `full-graphic-page` | `seam` on splits, `band` on full pages |

Editorial captions on full frames are a dark pill with its bottom at y 1580 (x 90-990, up to two lines), inside the caption band above; splits keep the seam at y 880. Generated B-roll on a `show` beat carries an on-screen label when it could pass for real; give that label an explicit `text_box` clear of the caption band.

## Cut cadence

**Hypothesis, not measured.** The corpus in `4-Resources/research/youtube-channels/shorts/` is transcripts with word timings; nobody has counted shot changes in it. The working rule:

- A visible change every 2-4 s: a cut, a layout change, a new object drawn on a page, a zoom or pan landing, or a new screen state.
- Default maximum hold without a change: 4 s (`python3 -m tools.planning.visuals.check_visual_plan --max-static`).
- Demo footage that shows continuous action (typing, a result appearing) can run longer if the action itself is the change; record that as `visual_changes_s` entries at each new screen state.
- To promote this from hypothesis: sample 10-20 corpus Shorts (top and bottom), run scene-change detection, and record median shot length by group here.

What the corpus does support (section 7 of `shorts-pattern-analysis.md`):

- Deictic lines ("look at this", "here", "like this") need the screen in frame; the line fails without it.
- Numbers with a consequence get a number card or comparison graphic.
- Named mechanisms get a diagram beat.
- Show-this, I-built and reaction hooks need the visual in frame by the first word. News-break and bold-claim hooks can open on the face.
- Face-only beats: the "but" turn, the opinion, the caveat, the thesis.
