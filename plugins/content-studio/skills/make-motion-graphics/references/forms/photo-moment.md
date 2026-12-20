# Photo moment

Real photos shown as moments someone took: a camera burst that piles up prints, a single print with a slow push, or a
collage.

- **Status:** `snapshot` is `ready` (`tools/motion/explainer/snapshot_burst.py`, the approved "Snapshot" look,
  v2); `print` is `ready` (`tools/editing/vlog/graphics.py` kind `print_photo`); `collage` is `recipe-only`. *(optional Wave 2, if installed)*
- **Renderer:** HyperFrames (the recipe wraps `tools.motion.explainer.snapshot_burst` first and ports it later).
- **Default style:** `vlog-family-v1-16x9`: prints on warm paper `#ECE5D8` with 10 px white borders; the Snapshot look
  from the example vlog vlog.
- **Placement:** full-frame and opaque. `tools.motion.explainer.snapshot_burst` writes ProRes 422 HQ at 29.97 with its SFX as sync sound;
  `print_photo` writes an opaque MOV.
- Portrait video clips laid out as prints, pairs and triptychs are edit layouts in Resolve (`edit-vlog` `edit.json`
  layouts), not this form.

## Viewer jobs

- **Remember:** photos read as moments taken on the day, not as slides.
- **Pace:** a burst moves a montage on (vlog references: 0.5 to 1 s per photo in fast bursts; the approved Snapshot
  holds 1.6 s per print, 2.0 to 2.6 s for a slower ending).
- **People at a place:** portrait photos stay portrait prints, never stretched or cropped into 16:9.

## Variants

| Variant | Look |
|---|---|
| `snapshot` (default) | the first photo full frame under a viewfinder (corner brackets, a focus box that locks with a tick); each photo then gets a hard white flash (2 frames white plus a 4-frame fade) with a shutter sound, shrinks into a bordered print and lands on the pile with a small bump and a paper puff; older prints dim and lose their date stamp |
| `print` | one photo as a white-bordered print on paper, tilted about 1.2°, with a slow 4 to 5 % push over the whole duration |
| `collage` | several photos on paper at once (grid, hero plus two, scattered prints); researched, never built |

The white flash and the landing bump belong to the approved Snapshot look: the flash is a camera flash, and the bump
is a physical print landing (overshoot is allowed on physical objects, never on type). They are not licence for
flashing backgrounds or bouncy type elsewhere.

## Renderer and starting blocks

- Today: `python3 -m tools.motion.explainer.snapshot_burst <spec.json> <work-dir> <out.mov>` with `{"photos": [{"path", "stamp", "pos", "aspect"}],
  "first": 2.2, "each": 1.6, "sfx": {...}, "levels": {...}}`. Worked example: the example vlog vlog's
  `edit/photo-moments/make_bursts_v05.py` writing `bursts-v05.json` (11 bursts, 60 photos).
- Registry pieces (exact catalog names), as references for parts:
  - block `editorial-flash-overlay`: finite, seek-safe camera-flash light layers (the flash).
  - component `camera-scan-gate`: a viewfinder sweep and bracket lock (the viewfinder beat).
  - block `freeze-frame-dressing`: paper, tape and flash dressing for a freeze-frame (tape and paper details).
  - block `mk-placeholder-grid`: an N-up rounded media grid with a staggered entrance (`collage` layout).
  - component `paper-collage-reveal`: torn paper scraps flutter away to reveal the content (a scrapbook beat; route B,
    scrapbook prints, was shown and not picked).
- Avoid: blocks `carousel-*` (3D orbit and path carousels), block `hw-frame` (hand-drawn border, sketchnote only),
  block `yt-vertical-fill` (blurred side fills: the blurred echo is a last resort in the vlog pack).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Photos | The creator's picks (for example `analysis/photo-picks/creator-photo-picks.json`); originals read-only, downsized copies in the work folder | EXIF rotation applied; uniform scale only; no near duplicates in one burst |
| Date stamps | EXIF date | the orange film date style on prints, e.g. "'26 5 8" |
| Crop | per-photo `pos` (CSS object-position) or `aspect` | crop to hide what must not show (a glass edge, a bottle), never to fill 16:9 |
| SFX | focus tick `tools/motion/explainer/assets/sketchnote-9x16-kit/sfx/click-soft.mp3`; shutter and paper puff from `<local-path> Creation/Assets/sound effects/` (SlideProjectorAdvance_Light.wav, the short air puff) | levels relative to full scale; the edit's master pass sets loudness |
| Consent | `python3 -m tools.footage.footage_bank consent check --scope <shoot> --class agent_vision` *(optional Wave 2, if installed)* | frames of private shoots are looked at only with that consent; no cloud |

## Beats

`snapshot`: `first` (2.2 s, or 2.5 s for three photos or fewer) for the viewfinder photo, then `each` (1.6 s; 2.0 to
2.6 s for an ending) per later photo. Total T = first + each x (n - 1). `print`: the push runs the whole duration with
`sine.inOut`.

## Camera

`snapshot`: the viewfinder is the camera; no extra moves. `print`: one slow push of 3 to 8 %, eased, toward faces where
there are faces.

## Sound

`snapshot`: focus tick on the first lock, shutter on each flash, paper puff on each landing, mixed under the music
bed. `print` and `collage`: none.

## Default assertions (until `assets/forms/photo-moment/` exists)

- L2: uniform scale (`tools.editing.vlog.check_vlog_picture` `stretch`: ZoomX equals ZoomY); upscale at most 1.5 (review) and 2.0 *(optional Wave 2, if installed)*
  (block) from the pack's `limits.upscale_review` and `limits.upscale_block`; no blank print at any sampled time;
  full frame at 0 s (`appearsBy` on the first photo at 0).
- L3: prints land in order (`before`); `keepsMoving` with `maxStaticSec` 2.5; the white flash lasts at most 6 frames;
  the final hold breathes (`finalHoldBreathes`).

## Knobs the creator may tweak

Photo order and crops, `first` and `each`, the date stamp text, print shape, pile or replace, SFX levels.

## Approved examples

- example vlog vlog, 2026-10-12: the creator picked Snapshot (route C) over A (3D photo cutout) and B (scrapbook prints) and
  asked for better animation; Snapshot v2 (`<projects>/VID-YYYY-MM-example-vlog/edit/photo-moments/make_snapshot.py`)
  shipped as 11 bursts in the cut he approved on 2026-10-14 ("This is great"). Its "album" burst ends the film.
- Not yet in the graphics bank.

## Rejects (the creator's words)

- 2026-10-17, N001 on parents' trip v09: "the photos are completely broken and warped". Uniform scale is a measured check.
- 2026-10-12: routes A and B were shown and not picked (not rejected outright).
- 2026-10-11, memory video: "she doesnt just use the same image again and again". No repeated photos in one moment.
- 2026-10-18, v10s-e (agent review): staggered triptych panels left blank prints; a dissolve between prints of
  different sizes ghosted.

## Current tools

- `tools/motion/explainer/snapshot_burst.py` (still on HyperFrames 0.8.124 and GSAP from the memory-video
  folder until the Phase 2 migration).
- `tools/editing/vlog/graphics.py` `print_photo` and `plate` (paper plates under panels, built in PIL and FFmpeg). *(optional Wave 2, if installed)*
- `tools/editing/vlog/check_vlog_picture.py` (`stretch`, `upscale`, `empty-print`, `dissolve-mismatch`). *(optional Wave 2, if installed)*
