# Thumbnail naming convention

Applies the workspace naming standard (`<banks>/reference/workspace-naming-standard.md`, locked v1.4) to thumbnail work:
- Lowercase-kebab everywhere (C1).
- `VID-` prefix for video IDs (C9).
- `_underscore/` for non-primary folders (C8).
- Dates only where they are load-bearing (C3).
- Uppercase only for `README.md`; `index.md` is generated.

`python3 -m tools.thumbnails.thumbnail_studio names` checks the whole studio; `names --fix` renames and logs each rename in history. `tools/thumbnails/composition/make_thumbnail.py` rejects a spec whose concept or video ID breaks the rules. `catalog` warns about violations.

## Per-video files (`videos/<VID>/`)
| What | Pattern | Example |
|---|---|---|
| Video folder | `VID-YYYY-MM-<kebab>`, same as the project in `1-Projects/` | `VID-YYYY-MM-example` |
| Concept spec | `concepts/<concept>.yaml`; the concept ID is kebab, names the idea, and never changes | `concepts/youre-not-special.yaml` |
| Render | `renders/<concept>-v<N>.png` (+ `.html`, `.checks.json`, `.spec.yaml` snapshot of the exact spec) | `renders/youre-not-special-v2.png` |
| Helper layers | `renders/.layers/<concept>-v<N>.<layer>.png` (machine-managed) | `.layers/youre-not-special-v2.text.png` |
| Options sheet | `review/options-sheet.png` | |
| Final | `finals/<slot>-<concept>.png`, slot `a`, `b` or `c` | `finals/a-this-is-all-it-remembers.png` |
| Replaced final | `finals/_replaced/YYYY-MM-DD-<slot>-<concept>.png`; a replaced upload copy gets `YYYY-MM-DD-upload-…`; a second replacement the same day gets `-2` (nothing is overwritten) | `_replaced/2026-10-12-a-this-is-all-it-remembers.png` |
| Pre-system finals | `finals/_legacy/<lowercase name>` | `_legacy/b-youre-not-special-v2.png` |
| Upload set | `upload/<slot>-<concept>.png` (`.jpg` when the PNG would exceed YouTube's 2 MB) | `upload/c-sorry-who-are-you.png` |

**Why renders carry `-v<N>`:** the standard bans version suffixes on documents, because git keeps their history. Render PNGs are not in git, and every version is part of the decision record (the creator's verdicts point at exact versions). So the version number is the history, and nothing is overwritten. Specs, finals and uploads never carry versions.

## Studio ingredients
| What | Pattern | Example |
|---|---|---|
| Real photo | as shot, in a dated source folder | `refs/real/shoot-2026-10-retouched/02391.jpg` |
| Edited image of the creator | `<presenter-edits>/YYYY-MM-DD/<frame>-<outfit-or-pose>[-<background>][-<fix>].png` (`tools/thumbnails/generation/make_presenter_edit.py`; `-black`, `-4x` suffixes) | `02395-hands-black-eyes-subtle.png` |
| Approved copy | `likeness/approved/<source stem>--<ledger key 6>.png`, written by `sync` (`--` separates the parts; copies from before 2026-10-12 also carry `--<method>`) | `02103-oxford-black--gpt-edit--e3f632.png` |
| Compositing source | `likeness/compositing/<edited name>-4x.png` | `02391-cheeks-black-eyes-wide-4x.png` |
| Prop | `props/<thing>.png` (raw) and `props/<thing>-1280.png` (16:9 plate) | `props/clones-1280.png` |
| Logo | `logos/<slug>/<slug>-<variant>.png`; slug = brand, no spaces | `logos/openai/openai-white.png` |
| Outside thumbnail | `style-refs/<channel-handle-lowercase>/<youtube-video-id>.jpg`; the id keeps its case (YouTube ids are case-sensitive), so `names` skips these files | `style-refs/brendanautomation/mPiaap4zEVk.jpg` |
| Research | `research/<channel-handle-lowercase>-recent.tsv`, `research/top-outlier-thumbnails.jpg` | `research/mkbhd-recent.tsv` |

## Records (fixed names)
These are `history.jsonl`, `catalog.md`, `catalog.json`, `studio.db`, `workflow.md`, `props/props.yaml`, `likeness/ledger.json`, `likeness/compositing/sources.json` and `finals/finals.json`.

## Choosing a concept ID
Name the visual idea, not the title or the wording on the thumbnail: `robot-reads-note`, not `creator-question-mark-v2`. Titles and text change between versions; the concept ID stays the same so its history stays in one place. A genuinely different idea gets a new ID.
