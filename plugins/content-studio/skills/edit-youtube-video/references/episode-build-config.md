# Episode build config (episode_pipeline.py)

One JSON file per episode (`<VID>/edit/episode-build.json`) holds every build choice. `python3 -m tools.editing.longform.episode_pipeline CONFIG STEP...` builds from it. A new edit version is a new config (new `version`, new `edit_plan`), never a copied script. Worked example: `<projects>/VID-YYYY-MM-example/edit/episode-build.json` (reproduces EDIT v21 byte for byte).

```sh
uv run -q --with numpy --with soundfile python -m tools.editing.longform.episode_pipeline <VID>/edit/episode-build.json dialogue graphics audio captions chapters
python3 -m tools.editing.longform.episode_pipeline <VID>/edit/episode-build.json timeline           # Resolve running
python3 -m tools.editing.longform.episode_pipeline <VID>/edit/episode-build.json master             # renders, masters to -14 LUFS, phone copy
.venv/bin/python -m tools.editing.longform.episode_pipeline <VID>/edit/episode-build.json qa         # cut_qa.py on this build
```
`--out-root DIR` writes every output under DIR instead of the project (use it to prove a config reproduces an existing version before trusting it). `--dry-run` reports without writing media. `timeline` refuses to overwrite an existing timeline name.

## Keys
| Key | What it sets |
|---|---|
| `version`, `edit_plan` | Version label (fills `{v}` in output paths) and the edit plan to build |
| `sources` | Each source id suffix (last 8 characters) -> its mic audio (48 kHz) |
| `phrase_starts`, `split_sources` | Long segments (over 12 s) from these sources split at phrase starts into separate A-roll pieces (punch-in changes) |
| `voice` | The creator's chosen chain: two afftdn settings blended by measured room hiss (`blend_db` low/high), `pre` EQ/de-ess on the continuous source, `post` compression on the cut, `lufs`, `delay_samples` (afftdn's fixed 1200-sample delay), `out` |
| `graphics.reference_plan` / `reference_edit_plan` | The last version where the pages were in sync. Every page frame is mapped through source time to the new cut: removed source drops page frames, added source holds the frame |
| `graphics.overrides` | Per page: `{"hold_start": N, "render": path}` restarts the page from its render's frame 0, held N frames, at the mapped placement |
| `graphics.add` | New pages anchored to a spoken source moment (`anchor.source_id`, `anchor.source_s`, `words`), optional `lead_frames`, `extend_total` for an end screen |
| `graphics.drop` | Pages to leave out |
| `audio.music` | One approved track (the `verdicts` file must say approved, or the step stops), looped with crossfades, `base_db`, fades |
| `audio.duck` | Speech gate, pause hold, look-ahead, attack/release, depth |
| `audio.sfx` | Kit (file, envelope-peak target dBFS) and rules: page-in rotation, page-to-page sound and offset into the dissolve, pop sound and offset. Peaks land on the picture change |
| `timeline` | Cameras (media name, offset, fps 30 for OBS, flip, LUT), source -> camera, segment-regex camera rules, punch-in, grain, pop clip pattern, bins, `super_scale_4k` |
| `captions` | Cut word times, locked script, mis-heard words, name words, fixes, output |
| `chapters` | Titles with the first words of each section |
| `master` | Render preset, 4K size, output name |
| `qa` | `tools.editing.longform.cut_qa` inputs (verdicts, script, words, skip). Its report goes to `edit/verification/cut-qa-{v}/`; `master` refuses while that report has open block flags (`tools.editing.longform.qa_gate`) |
| `recording_check` | Optional path of the shoot's `tools.editing.longform.check_recording` report (default `a-roll/recording-check/report.md`); `dialogue` warns when it is missing |

## Verification record (memory video, 2026-10-12)
- From the v21 config: dialogue, music bed, all six SFX files, captions and chapters byte-identical to the committed v21 files; graphics plan and all 19 page clips identical; Resolve timeline identical clip for clip (166 A-roll pieces, zoom, flip, grain, pages, pops, dialogue, music, 30 SFX, markers, Super Scale settings).
- Re-sync: rebuilding v20's pages from v19 (two inner cuts in the fetching page, the V39 hold override) is frame- and byte-identical to v20.
