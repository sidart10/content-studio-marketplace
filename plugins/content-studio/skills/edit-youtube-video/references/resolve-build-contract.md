---
type: reference
description: Rules for building an edit timeline in DaVinci Resolve 21.1 by script (frame rate, rounding, AppendToTimeline, LUTs, tracks, 4K Super Scale), learned on the AI memory video. Read before writing or changing a timeline build.
---

# Resolve build contract

`tools/editing/longform/episode_pipeline.py` (`timeline` and `master` steps) already follows every rule here. Read this when a build does something the pipeline does not cover, or when Resolve behaves unexpectedly. Connect with `tools/editing/longform/resolve_session.py`. Resolve Studio must be running with external scripting enabled; the API changes per patch release, so probe a method with `name in dir(obj)` before relying on it.

## Frame rate and rounding
- Timelines are 29.97 (30000/1001). Sony footage is 29.97; OBS recordings are 30.
- Resolve drops frames from 30 fps clips placed on a 29.97 timeline. On the memory video this made 1-3 frame A-roll flashes before every page-to-page dissolve. Re-encode every page, pop and graphic to 29.97 with identical frame counts before import: `ffmpeg -i in.mp4 -vf setpts=N*1001/30000/TB -fps_mode cfr -r 30000/1001 ...`. Camera footage at 30 stays as is; place it by source frame at 30 (below).
- Resolve rounds each segment separately: timeline start = `round(a * 30) / 30` in source seconds for 30 fps media, duration = `round(d * 29.97) / 29.97`. Build the dialogue and the graphics plan with the same rounding (`cut_qa.tl_segments`), or audio and picture drift apart over a long cut.
- 30 fps media: `startFrame = round((source_s + offset) * 30)` and `endFrame = startFrame + round(duration * 30) + 1`. Resolve can land one frame off on 30 to 29.97 (EDIT v23 needed `startFrame` 2986 to land on 2983); check `GetLeftOffset()` after the append and correct.

## AppendToTimeline
- `endFrame` is exclusive for audio and video: an `endFrame` one short leaves a 1-frame dropout at every join.
- Append clip infos in one call per track where possible; check afterwards that `GetStart()` of each item equals `GetEnd()` of the one before (the pipeline reports gaps as `V1 ... gaps N`).
- `recordFrame` is absolute: add `timeline.GetStartFrame()` (usually 108000).
- The OBS mic records on the left channel only: map it to both channels on the media pool clip.

## Tracks and properties
- Video: V1 A-roll, V2 grain (overlay composite, opacity 35, 300-frame tile), V3 pages, V4 pops. Audio: A1 dialogue, A2 music, A3 SFX.
- Punch-in: alternate zoom 1.0 / 1.18 on V1 cuts at least 30 frames long with at least 12 frames visible outside pages. Check headroom first: the recording check flags a face too close to the top.
- Flip and LUT per camera (`SetProperty("FlipX", True)`, `GetNodeGraph().SetLUT(1, path)` after `project.RefreshLUTList()`). LUT paths are relative to Resolve's LUT folder.
- `SetTrackEnable(..., False)` reports success but the track still renders (seen on the memory video's vignette track): delete the items instead.
- Never overwrite a timeline: build a new one per version (`EDIT vNN - what changed`) and delete only scratch timelines the creator has not seen.

## Look
- Grade from frames, not labels (`grading-guide.md`). Colour-managed projects break API LUTs and CDLs, so set DaVinci YRGB on the *project* before any timeline exists (never `colorScienceMode` or `useCustomSettings` on a timeline: it hangs Resolve 21.1.1 and `tools/editing/resolve/session.py` `timeline_settings` refuses it; the grade itself follows `grade-video`); LUTs load only from Resolve's LUT folder; calibrate on a still. On the memory video the first LUT made the creator "bright and yellow": the camera had blown half of each frame to white (windows) and the LUT pushed skin chroma up about 30%. The natural LUTs (`aroll-sony-natural-v02.cube`, `aroll-obs-natural-v03.cube`) are the approved look. *(optional Wave 2, if installed)*
- Do not use an 8-bit multiply vignette: it bands. Use a Resolve power window vignette or none.

## 4K with Super Scale
- Custom output on the timeline: `useCustomSettings 1`, `timelineOutputResMatchTimelineRes 0`, width 3840, height 2160, then `SetSetting("superScale", 2)`. The value must be the integer 2: the string "2" is refused.
- Measured on the memory video: about 3x the fine detail of a lanczos upscale, no halos. The render takes about 8.5 min for 12.5 min of video (H.265).

## Before handing over
- Run `tools.editing.longform.cut_qa` on the build, then the master (`tools.editing.longform.qa_gate` refuses the master while block flags are open).
- Scan the render for flashes and frozen frames, and compare video and audio length.
