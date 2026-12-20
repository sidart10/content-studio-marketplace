---
type: reference
description: What happens, in order, when the creator hands over raw footage for a long-form video, from intake to the master, with the gate at the end of every stage and the tool that enforces it. Read first on any new edit.
---

# Raw footage to final master

Built 2026-10-13 from the AI memory video, which took ~22 versions because problems reached the creator that a check or a second reviewer should have caught. The creator's edit profile (`<brand>/edit-profile.md`) is the default for every choice below. ⛔ = enforced in code (qa_gate.py, the `tools.workspace.hooks.edit_guard` hook, episode_pipeline.py, validate_episode.py); the rest is the editor's job, checked by the cut reviewer.

| # | Stage | What I do | Tools | Gate |
|---|---|---|---|---|
| 0 | Intake | Copy the camera, OBS and mic files into `a-roll/`, hash them, name them per the naming standard. Never touch the originals. | inventory_media.py | — |
| 1 | Recording check (same day) | Noise steps (fan/AC), clipping, levels, hum, dropouts, exposure, blown background, framing drift, focus, white balance, fps, camera offsets. Show the creator the block flags and contact sheets while a re-record is still cheap. | check_recording.py → `a-roll/recording-check/` | ⛔ validator: report exists |
| 2 | Sync + transcript | Camera offsets from the recording check; local whisper.cpp transcript; short-slice transcripts at every doubtful spot (long windows hide repeats). | validate_sync_map.py, slice_transcribe.py | sync proof |
| 3 | Plain A-roll cut | Pick takes by sound and look (read the takes side by side as timed phrase lines with `tools.editing.longform.pack_takes` to choose each RETAKE, then confirm by ear), cut restarts/doubles/fillers, keep ad-libs, tighten pauses to the profile (~0.3 s), cut on silence with word endings protected, alternate punch-ins. Build with the episode config. | build_speech_tightened_edit_plan.mjs, refine_speech_boundaries.py, episode_pipeline.py dialogue | — |
| 4 | QA | `tools.editing.longform.cut_qa` (joins, speech, endings, sync, close, audio) → fix every block → hear the listen reel → run the **cut-reviewer subagent** (`.claude/agents/cut-reviewer.md`) on the render → fix its blocks. | cut_qa.py, cut-reviewer | ⛔ qa_gate: no open blocks, `cut-review-vNN.md` present |
| 5 | **Creator watch 1: plain cut** | He watches the A-roll only. Record the watch and every note with his words and the timestamp. | notes_ledger.py `watch --kind plain`, `add` | ⛔ graphics refused until recorded |
| 6 | Fix notes | Fix, then `python3 -m tools.editing.longform.notes_ledger verify vNN`: each note is mapped to the new version and re-checked (words gone or present, pause length); look-only notes get a contact sheet and an `accept` with what was checked. Re-run cut_qa with `--prev-plan`: a pause at a join that is new since the last version is a block (regressions). | notes_ledger.py, cut_qa.py | ⛔ every note verified |
| 6b | Graphics gap scan (ideas only) | Read the cut's lines against the graphics library and pitch at most five moments where a new graphic would explain it better than any template; the creator approves or passes each on the library page. Nothing is built from a pitch he hasn't approved. | make-motion-graphics `gap_scan.py prep/record`, `python3 -m tools.motion.library_page serve` | — |
| 7 | Visual plan + graphics | Library templates first (`python3 -m tools.motion.explainer.graphics_bank find --library`), then approved pitches (`python3 -m tools.motion.gap_scan brief`), then new pages and pops from the sketchnote kit, designed and reviewed by the motion subagents; facts in `facts.json`; each page's anchor word in `edit/page-anchors.json`. | plan-video-visuals, design-explainer-motion, new_page.py | anchors check |
| 8 | Assembly | Graphics placed through source time, music and SFX (approved only, peak-placed, look-ahead duck), Resolve timeline, grade. `tools.editing.longform.grade_check` runs on every master render (episode_pipeline master) and on the first review render. | episode_pipeline.py graphics/audio/timeline, grade_check.py | ⛔ a grade block stops the master |
| 9 | Full QA | cut_qa with `--render --graphics --audio-cues --sources`, then the cut reviewer again (kind: final). | cut_qa.py, cut-reviewer | ⛔ qa_gate |
| 10 | **Creator watch 2: finished video** | Record the watch and his notes; fix; verify in the ledger. | notes_ledger.py `watch --kind final` | ⛔ master refused until recorded and all notes verified |
| 11 | Finishing | Ending, captions, chapters, 4K, loudness, phone copy, facts re-checked on upload day. | finishing-contract.md, episode_pipeline.py master | ⛔ master gate |

## What each check exists for (the miss it came from)
- Selects shown as "the cut" ("teleprompter"): the hook refuses any versioned video in `exports/review/` before the gates, unless it is labelled `proof-`, `selects-`, `proxy-` or `test-`.
- Graphics timed before the creator's full watch (7 review cycles moved): watch 1 gate.
- About 15 cut faults he caught by hand: cut_qa + cut reviewer.
- Clipped "s" endings (32 of 118 joins in A-roll v2): word-ending check; a cut inside a word ("histories" kept as "history", found by the cut reviewer on the published cut): clipped-word check against the raw source.
- v19 fix created "harness just [0.56 s] is": notes ledger verify + changed-join regression block.
- Voice 25 ms late for two versions: A/V sync check against the raw recording.
- Music up on the first words after cuts: duck check (v19 flagged, v20 clean).
- V39 graphic 0.45 s before "which are": page anchors.
- "So bright and yellow": grade_check.py (v15c blocked, v15d and v21 pass).
- Wrong bottle number: facts.json, re-checked on upload day.
- Close missing from the plan: close check.
- Raw voice files lost in a cleanup: episode_pipeline rebuilds them from the recordings (`sources.*.media`).

## What stays human
Taste calls the checks rank but cannot decide: whether a pause is natural, whether a graphic tells or shows, the hook. The listen reel and the cut reviewer's "review" items go to the editor; the creator's two watches decide.
