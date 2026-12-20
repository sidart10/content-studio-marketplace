---
name: run-content-pipeline
description: Inspect a governed YouTube video's manifest, identify the next safe lifecycle stage, and route work to the correct specialist skill or shared media engine. Use when the creator says continue the video, what is next, run the content pipeline, pick up this project, or coordinate production across research, script, timing, thumbnail, visuals, integration, editing, rough-cut review, packaging, and publishing gates. Never skip approvals, maintain separate agent memories, or publish automatically.
---

# Run Content Pipeline

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Treat `content-manifest.yaml` as shared state and this skill as the traffic controller.

## Workflow

For bounded editorial delegation, read `../../references/editorial-subagents.md`: the main agent keeps creative direction and decisions; `content-researcher`, `content-scriptwriter` and a fresh `editorial-reviewer` use the stage skills below. Delegate only when useful, not as three mandatory extra stages.

1. Locate the active `VID-` project; when the creator asks what to make next and no project is in play, answer from his slate (the ideas review page's "Your slate", or `python3 -m tools.research.ideas.ideas_run slate --out <file>`: his Next lane, then the suggested first picks per route) and stop at his pick. A long video or Short starts with `new-video-project`; a stand-alone post with `python3 -m tools.writing.posts.standalone_post new`. Read its `progress.md` first (tool-written by `python3 -m tools.pipeline.progress`: next items, in-flight Mac jobs, what waits on the creator, key media with hashes and whether they are on this machine, last session; if the session brief or `python3 -m tools.workspace.workspace_status --progress <VID>` says it is stale, run `python3 -m tools.pipeline.progress write <VID>` and read it again). In a cloud session media are not on disk: the progress file says which key files exist on the Mac and their hashes, so a missing-render gate error there is not a lost file. Then read its `AGENTS.md`, manifest, memory, linked `editorial-brief.json` when present, Content Creation Area rules, and per-video Visual Production System link when visual planning has begun.
2. Run `python3 -m tools.pipeline.validate_episode <VID-project> --stage auto`, then validate that files, manifest state, and the per-video sheet agree. Use validator errors to route to the earliest owning skill instead of patching a later stage around them. Read `../produce-video-assets/references/episode-asset-ontology.md` and `../produce-video-assets/references/media-library-contract.md`; run their gate-appropriate audits after visual planning begins. The manifest wins approval and episode-usage conflicts; the script wins wording conflicts; library records win reusable identity/version conflicts. Surface conflicts before routing.
3. Read `references/capability-map.md` and select one owned workflow skill plus only the shared engines it needs.
4. Route to the earliest incomplete stage whose prerequisites are satisfied.
5. Complete work only up to the next human approval gate. A rubric file is not approval: prepare an evidence-bearing receipt from `assets/human-review-receipt.template.json`, obtain the creator's explicit decision, and validate it with `python3 -m tools.pipeline.validate_human_review` against the current `evals/human-rubrics.json` digest.
6. Cross a human gate only when the validated receipt exits successfully and references the exact reviewed artifact hash. A model-only reviewer, missing criterion, failed criterion, or stale rubric hash blocks progression.
7. Update canonical files and append decisions only when the stage actually changes. Refresh the progress file after the work (`python3 -m tools.pipeline.progress write <VID>`; the Stop hook does it when it is wired). It is never a place to record state: it only reflects the manifest, memory and folders.
8. Return what changed, current phase, outstanding risks, the validated review receipt when one exists, and the exact next approval needed from the creator.

## Stage routing

Read the manifest's `format` first. A Short (`format: youtube-short`, or a Short the creator asks for before a project exists) follows only the Short rows; the long-form rows below them never apply to it, and a Short that carries long-form script files fails validation (`short_has_longform_file`). Every Shorts skill reads `<brand>/shorts-profile.md` first (what the creator wants in a Short, with his words). The Short path end to end: `research-short-topics` → `new-video-project` (`format: youtube-short`) → `write-short-script` → `plan-short-visuals` → `compose-editorial-short` (editorial) or `design-explainer-motion` pages plus `edit-vertical-short` (sketchnote) → Short review → `package-video` Short package plus `social-derivatives` cover → `publish-video` (masters, Muse prompt).

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

**Shorts, Reels and TikToks**

| Condition | Route |
|---|---|
| The creator wants a Short and has no topic | `research-short-topics`: ranked angle cards in `<inbox>/short-topics/`; the creator picks one. Never `research-creator-content` for this |
| The creator picked a Short card | Search existing projects first, then `new-video-project` with `format: youtube-short`; write the card with `python3 -m tools.research.ideas.score_topics --card <id> --card-out <VID>/angle-brief.md`; record his pick in his own words as `approvals.topic_and_angle` |
| Short at research, angle pending, no card picked | Ask the creator for the angle (a card or his own brief). Use `research-video-angle` only when he asks for deeper angle research |
| A board task labelled `kind=make`, `asked_by=creator` (a Start making tap in Studio) | The tap is the ask: create the project with the task's idea id and research the angle (`research-video-angle`, or the Short card). Leave `approvals.topic_and_angle` pending: the tap approves no angle, script, spend or post. Open `angle-brief.md`, under its title, with one line `**Recommended angle** — <the angle in one or two plain sentences>`: Studio shows that line on the video's Research page with Approve and Ask for changes. Stop there and say what waits on the creator |
| Short angle approved and script unlocked | `write-short-script` (launch fast track for a launch card; cut-down mode for his own recorded lines). `review-video-script` when he wants to comment in the review page. Never `write-video-script` |
| Short script locked and no approved `short-visual-plan.json` | `plan-short-visuals`; when the creator approves the plan, set manifest `visual_style` (`sketchnote`, `editorial`, `archive-story` or `collage`) from it |
| Short visual plan approved and manifest `visual_style: editorial` | `gather-broll` and `make-avatar-video` for the plan's footage and twin, then `compose-editorial-short` builds the one composition |
| Short visual plan approved and manifest `visual_style: sketchnote` | `design-explainer-motion` 9:16 pages, then `edit-vertical-short` assembles the Short |
| Short visual plan approved and manifest `visual_style: archive-story` | If the optional Wave 2 `compose-archive-story` skill is installed, hand off to it; otherwise route to `sketchnote` or `editorial` |
| Short visual plan approved and manifest `visual_style: collage` | `tools/motion/runtime/collage.py` from a per-video `scenes.json` (`styles/collage-v0-9x16/DESIGN.md`, Building a Short) |
| Short cut built and not approved | The builder's own QA must pass (`tools/editing/editorial/verify_short_render.py` for editorial and archive-story, or `tools/editing/vertical/qa_short_cut.py`); the creator watches the review copy (the cut player in `review-video-cut` for timed notes); record `approvals.rough_cut` in his words. `edit-youtube-video`, `tools.editing.longform.cut_qa` and the cut-reviewer agent are long-form only |
| Short cut approved and packaging pending | `package-video` writes `publish/publish-package.md` with Title, Cover, Captions and Approval sections; `tools.packaging.covers.make_short_covers` makes the 1080x1920 cover. No 16:9 thumbnail and no Test & Compare for a Short |
| Short package approved, not yet posted | `publish-video`: `tools.posting.promote_master` (clean master for Instagram and TikTok, music master for X, YouTube and LinkedIn), the Muse prompt in `publish/muse/`, then only on the creator's `send it`; verify each live post and `python3 -m tools.posting.releases record` it |
| A published long-form video should be cut into Shorts | `find-short-moments` ranks the moments, then `write-short-script` cut-down mode for each Short the creator picks |
| English master approved (a master in `exports/master/`) and a localization version is enabled in this workspace | If a private localization skill is installed in this checkout, hand off to it alongside the English post; it never blocks the English release and applies only to voice-clone styles |

**Long-form videos and the whole channel**

| Condition | Route |
|---|---|
| Channel-wide brand or reusable component request | `build-channel-brand` |
| Long-form: no committed topic and the creator wants fresh ideas or comparable-creator activity | `research-creator-content` |
| An evidence-ready idea is approved and no committed project exists | `new-video-project` with the approved editorial handoff |
| No committed project and no approved evidence handoff exists | `new-video-project`; record that creator-intelligence provenance is absent |
| Long-form at research phase or angle pending | `research-video-angle` |
| Long-form angle approved and script unlocked | `write-video-script`; require a category-aware `script-packet.json`, approved preview, completed table read, and validated human script-review receipt before lock |
| Script locked and `timing_authority` is missing, failed, or bound to a different script hash | `narrate-and-integrate` Part A: the creator records a scratch read of the locked script; verify word timing locally |
| Timing verified and visual direction pending | `plan-video-visuals` plus early `design-video-thumbnail` exploration |
| Macro visual direction approved and an explanatory motion beat needs concept, styleframes, or animatic | `design-explainer-motion` |
| Visual direction approved and planned assets are missing | `produce-video-assets`, which composes HyperFrames, image generation, screen recording, or A-roll per the visual plan and registers every new file under `episode-asset-v1` |
| First production assets exist and `integration_pass` is missing, not approved, or its lineage is stale | `narrate-and-integrate` Part B: one representative render reviewed by the creator before production scales or the full edit starts |
| Active folders contain superseded/rejected iterations, duplicate binaries, archived primaries, or conflicting current masters | `produce-video-assets` cleanup gate; preserve recoverability, reconcile receipts, then rerun production validation |
| Library search is missing, a shared asset version does not resolve, or a promotion candidate lacks disposition | Route to the earliest owner: `plan-video-visuals` for search; `produce-video-assets` for registration, promotion review, or reconciliation |
| Presenter identity, the avatar and voice registry, consent, or adding a new look or voice | `manage-presenter-avatar` |
| A presenter clip, avatar insert, or line in the creator's AI voice is needed from approved lines | `make-avatar-video` (disclose credits and characters with `--dry-run`, render only after the creator's go-ahead) |
| An approved character animation, localization, enhancement, or other specialist generated asset is needed | `produce-video-assets`; if a plugin-native adapter is missing, record the gap before production |
| Long-form: the production gate passes (including the approved integration pass) and no verified rough cut exists | `edit-youtube-video` |
| Long-form: story or direction undecided, creator asks for a creative director or a treatment, or a watch note changes what the film is | If the optional Wave 2 `direct-video` skill is installed, hand off to it (`direction/treatment.md`, `direction/footage-asks.md`); otherwise resolve the angle in `research-video-angle` |
| Long-form `video_format: footage-vlog` (personal or travel film, no script) | Handled by optional Wave 2 skills if installed (`index-footage`, `direct-video`, `search-footage`, `grade-video`, `edit-vlog`), then `review-video-cut` |
| Long-form: verified rough cut exists and review pending | `review-video-cut` |
| Long-form: script locked and packaging pending | `package-video` plus `design-video-thumbnail`; `social-derivatives` for the social package (copy, carousels, cards, vertical clips) once the cut it quotes is stable |
| Publish approval pending | `publish-video` prepares the exact request and stops until the creator says `send it`; never publish from this routing skill |
| Published video has no 24-hour, 7-day, or 28-day checkpoint due | Stop; do not manufacture analytics before the checkpoint window |
| Published video has a due analytics checkpoint and exact Release identity | `measure-video-performance`; collect read-only metrics, record the Release-bound checkpoint, rebuild the export, sync and verify the projection receipt |
| A performance or repeated-feedback pattern suggests a skill change | `measure-video-performance` records an evidence-linked proposed learning; never edit the hook bank, voice profile, category contract, rubric, or pipeline until the creator approves the learning |

Do not spawn independent agents that keep their own competing state. Parallel production is allowed only when each task writes to a distinct artifact and the manifest remains authoritative.

Do not route past packaging when the media-library packaging audit fails. Generated catalogs and usage views are rebuildable projections, never lifecycle state.

## Human review receipts

Use one receipt per exact artifact version and selected rubric. Copy every criterion ID from the current rubric once, attach a concrete observation, and preserve `pass` or `fail` independently; do not collapse the result into a numeric score. The receipt may name the creator as the human reviewer only after he explicitly accepts that decision. Run:

```bash
python3 -m tools.pipeline.validate_human_review \
  --rubrics ../../evals/human-rubrics.json \
  --review <review-receipt.json>
```

Exit `0` means every current criterion passed and the decision is approved. Exit `1` means a valid human review requested changes. Exit `2` means the receipt itself is invalid and cannot be used as approval evidence.

## Portable lifecycle validation

`python3 -m tools.pipeline.validate_episode` is the cross-client lifecycle gate for every `VID-` project. A `format: youtube-short` project takes the Short route (2026-10-13): the long-form gates (brand runtime receipt, scratch narration, integration pass, edit plan, visual production sheet) do not apply; instead it checks the locked `short-script.json` (validator plus the creator's lock hash), the approved `short-visual-plan.json` (checker plus matching `visual_style`), the verified review render with `approvals.rough_cut`, Short packaging (`publish/publish-package.md` with Title, Cover, Captions and Approval sections) and the pre-publish checklist. It reads the same manifest and project artifacts in Claude Code or a terminal; hooks may remind an operator to run it, but a hook is never the sole gate.

Stages record themselves: `python3 -m tools.pipeline.phase` is the only writer of a manifest's `phase:` line, and the `tools.workspace.hooks.thumbnail_guard` hook denies hand edits to it. `python3 -m tools.pipeline.phase advance <VID> --to <next phase> --by <skill>` moves one step forward, only when the phase's defining fact holds (angle, lock, rough-cut, packaging approval, or a live releases.yaml row) and `tools.pipeline.validate_episode` passes at that stage; it appends `phase_history` and a `memory.md` line. Shorts step over `timing_ready`, `integration_review` and `integration_approved`. `python3 -m tools.pipeline.phase reconcile <VID>` moves a video that is already live to `published` in one step and keeps the gate errors open at that moment as `gates_not_recorded`; the validator reports those as `gate_not_recorded_before_publish` warnings and fails on anything new. No approval is invented.

| Phase | Recorded by |
|---|---|
| `angle_approved` | `research-video-angle`; `research-short-topics` for a Short |
| `script_drafting`, `script_locked` | `write-video-script`, `write-short-script` |
| `timing_ready`, `integration_review`, `integration_approved` | `narrate-and-integrate` (long-form only) |
| `visual_planning`, `asset_production` | `plan-video-visuals`, `plan-short-visuals` |
| `editing`, `rough_cut_review` | `edit-youtube-video`, `edit-vertical-short`, `compose-editorial-short` |
| `rough_cut_approved` | `review-video-cut` |
| `packaging`, `publish_ready` | `package-video` |
| `published` | `publish-video` |
| `measurement` | `measure-video-performance` |

The older receipt-bound check stays available: pass an immutable JSON request with `--transition-request <path>`; the validator binds it to the exact manifest SHA-256, permits only adjacent forward movement, requires gate-receipt identities, and requires explicit downstream invalidation on backward movement. It reports authorization read-only and never mutates the manifest.

- Footage-led vlogs (family or travel footage, plain titles) may set `video_format: footage-vlog` in the manifest. Then `brand_runtime.status: not_applicable` is accepted with a written `reason`, and the channel-kit skip also needs `approvals.visual_direction` approved. All other gates still apply.
- Use `--stage auto` for normal routing; the validator derives the strictest applicable stage from the manifest.
- Use an explicit stage (`research`, `script`, `visuals`, `production`, `edit`, `packaging`, or `publish`) when verifying a handoff.
- Add `--deep` at edit handoff to compose the dedicated edit-plan validator.
- Validation is read-only unless `--report <path>` is explicitly supplied. It never grants human approval or publish permission.
- When a video was finished through another route (for example a Resolve final master) and pilot gates never ran, mark `brand_runtime`, `timing_authority`, `integration_pass` or `dependencies` as `status: superseded`, `superseded_by: editing.final_master`, with a `reconciliation_receipt` `{path, sha256}`. The receipt must name the project and the current final master SHA-256; otherwise the gate still fails. Never fill these blocks with records that did not happen. Pilot assets whose files are gone take `lifecycle_status: superseded`, `historical: true` and a `historical_note`; keep their original path and receipts as provenance.
- Use `python3 -m tools.pipeline.plan_reconciliation` to translate blocking evidence into an ordered, read-only repair plan. The planner never edits a Content Project.
- Use `python3 -m tools.pipeline.export_creative_work` only for a versioned Schema.org JSON-LD projection and receipt; it is never a write model.
- Retention and restore tooling produces proposals and verification receipts only. It never deletes media or turns a backup into a competing working authority.
