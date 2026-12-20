# Grading guide

> **Superseded for new grades (2026-10-20).** Grading now runs on the creator's labelled node tree (idt > bal > adj > look >
> tex > odt, DaVinci Wide Gamut / Intermediate) through the `grade-video` skill: `../../grade-video/SKILL.md` owns the
> method, the steps and the checks. The "node 1" convention below is retired: no script assumes a node index any more;
> nodes are found by label. This file keeps the 2026-10-13 history, the v1 route for grades the creator has already seen, and
> the lessons that still hold.

How a video gets its colour grade. Agreed with the creator on 2026-10-13 ("don't just go out there and do it") and proven on the
a travel/family vlog (VID-YYYY-MM-example-vlog, grade v1, timeline "GRADE v1d"). The creator's standing preference: a natural
grade with skin at its own hue (edit profile). The memory-video failure this guards against: a look that made the creator "so
bright and yellow" (skin R:G 1.27 to 1.4, chroma +30%) that nobody measured before he watched.

## When

After the cut passes review and before the master. The grade is its own version (vNN = previous cut + grade, same plan),
so cut QA, the gate and the independent reviewer run on it like any other version.

## Steps

1. **Look from stills, the creator picks.** Take 6 frames, one per lighting problem in the footage (night interior, bright
   exterior, a face close-up, mixed light, each camera). Grade them three distinct ways (natural / warm / film are the
   starting set in `tools/editing/longform/grade_looks.py`) and show one board: ungraded plus each look, skin numbers under every face.
   Looks must be visibly different at board size; if two read the same, push them apart before showing. The creator may mix
   ("cb" = C's fade with B's warmth): build the mix as its own look and show it next to its parents.
2. **Build in Resolve, editable (v1 route, retired for new grades; v2 writes `bal` and `look` by label, see
   grade-video).** Per shot, node 1: CDL slope = half-strength white balance x gentle exposure, measured
   on the shot's middle frame (`balance()`); a shot that needs recovery gets a per-shot LUT on node 1 instead (e.g. `lift(0.6)`
   for an underexposed phone clip). Shared look: one colour group, its post-clip node 1 holds the look LUT (`write_cube`).
   Transitions rendered as separate clips (V2) must be re-rendered from graded pictures (`python3 -m tools.editing.longform.render_transition --a-vf/--b-vf`
   with `grade_vf()` per side; burst sides ungraded) and kept out of the Resolve grade: one CDL on a whole transition flips
   the outgoing half's colour on its first frame (v17). Photo bursts, titles, subtitles and cards stay ungraded.
   Per shot, a skin guard eases the white balance toward neutral if the predicted face gets >3% redder or >10% more saturated.
3. **Measure before the creator sees anything.** `tools/editing/longform/check_grade.py` (v2, 2026-10-20; the old positional call still works).
   Checks and levels are listed in `../../grade-video/SKILL.md` step 8. Changed from v1: skin against the ungraded shot
   (R:G +5%, hue +6 deg, saturation +15%) and face brightness are now reviews, not blocks, because balance is meant to
   move skin; skin is judged against the skin line for the complexion and face exposure is a warning only. Ungraded
   items unchanged (< 2/255) and transition pops stay blocks. A hue flag that comes with a big R:G drop is a cast being
   removed, not warming: show that shot to the creator rather than waiving it silently.
4. **60-second sample first.** One stretch per lighting problem, graded full-screen plus a before/after split. Full video
   only after the creator's OK.
5. **Version and review.** Copy the plan to the new version, run cut_qa (audio should differ only by encoder noise) and the
   cut-reviewer with a grade focus (skin, clipping, banding, jumps at cuts, transitions, recovery shots, and the alcohol or
   other sweeps again: lifted shadows can reveal things).

## Resolve gotchas (each cost a wrong render)

- **Colour route (2026-10-20):** project DaVinci YRGB, not colour managed; timeline DaVinci Wide Gamut / DaVinci
  Intermediate; output Rec.709 Gamma 2.4; tetrahedral LUTs. The transforms live in the tree as CST nodes (idt in, odt
  out), so a LUT or CDL acts in the space its node works in: the `look` LUTs are built DI in / DI out, the `bal` CDL is
  a gain on a Linear-gamma node. A Rec.709 LUT on a node inside the DWG sandwich is wrong (brighter, warmer, clipped);
  so was a Rec.709 LUT on the creator's old colour-managed projects, which is how this was first found (2026-10-13).
  `session.check_color_setup(project)` reports any difference.
- **Resolve 21.1.1:** setting `colorScienceMode` on a timeline hangs Resolve (3 of 3, probe 2026-10-17). Set colour
  science on the project before creating any timeline (a separate grade/vlog project); never `useCustomSettings` by
  script.
- `Graph.SetLUT` only loads LUTs from `/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT/` (put them in
  `creator-YouTube/<project>/`, then `project.RefreshLUTList()`); any other path returns False.
- There is no API to add, wire or label nodes. The structure comes from the tree's DRX (`ApplyGradeFromDRX`), built
  once by hand with the creator; scripts then write only to labelled nodes (`GetNodeLabel`), never to an assumed node 1.
- Calibrate on a still image placed four times (none / CDL / group LUT / clip LUT) and compare each to the expected math
  (should be under 1/255). Camera clips are not all 29.97 fps, so frame-indexed tests on video misalign.

## Look-building lessons

- Contrast must act on brightness only (`scurve` on luma). A per-channel S-curve raises saturation and pushed a speaker's skin +18%.
- Skin protection keeps the ungraded pixel's colour ratios scaled to the new brightness, not fixed chroma (fixed chroma
  shifts R:G whenever exposure changes).
- The skin band must be wide (hue 75-190 in YCbCr) and judged by saturation relative to brightness, so skin in bluish light
  and in shadow is protected too.
- Exposure lifts clip bright windows before the look's highlight roll-off can save them; check clipping on the render.
  v1 capped the exposure nudge at 1.10 on display values (`grade_looks.EXPOSURE_CAP`, about +0.33 stop linear); v2
  sets exposure in linear light with the whites held at or under +2.4 stops (`tools.editing.shared.balance_targets`).
- Near-black pixels (blurred phone side panels) carry colour noise: keep them out of skin protection and lift them neutrally
  past 2x, or the noise turns into red contours.
- A middle-frame check misses transition pops and edge artefacts: check_grade.py also checks each transition's first and
  last frame, face brightness and the side panels; the reviewer still checks frame by frame.

- Set an explicit render bitrate (`VideoQuality: 40000`); a graded timeline rendered at 14 Mb/s by default.
- Tag every render Rec.709 / Rec.709-A (1-1-1). A Gamma 2.4 tag (1-2-1) is lifted by macOS, iPhone, QuickTime and
  Instagram and looks washed out. `tools.editing.longform.check_tags` checks it; `tools.editing.longform.cut_qa` and `tools.editing.longform.qa_gate` block an untagged master.
