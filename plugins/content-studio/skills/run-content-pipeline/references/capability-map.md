# Content capability map

## Owned workflow skills

| Capability | Skill |
|---|---|
| Channel identity and reusable Core Video Kit | `build-channel-brand` |
| Recent comparable-creator pulse, retained transcripts, insight cards, hook bank, organized ideas, and approval handoff | `research-creator-content` |
| Owned-channel 24-hour, 7-day, and 28-day performance checkpoints and proposed editorial learnings | `measure-video-performance` |
| Script-decision evidence and freshness/Sheet verification for the creator ledger | `research-creator-content` |
| Project scaffold and approved editorial-handoff intake | `new-video-project` |
| Short topic ideas: ranked angle cards from launches, creator Shorts, the creator's saves and his own work; the creator picks | `research-short-topics` |
| Angle and evidence (long-form; a Short only when the creator asks for deeper angle research) | `research-video-angle` |
| Category-aware creator-voice script packet, preview, draft, and lock (long-form only) | `write-video-script` |
| Short, Reel or TikTok script: `short-script.json`, claim ledger, validator, lock, launch fast track, cut-down from his own lines | `write-short-script` |
| Script review page: the creator's highlights and comments to closed notes; `script.md` changes only on his yes | `review-video-script` |
| Scratch narration timing authority, the representative integration pass, and dependency lineage | `narrate-and-integrate` |
| Thumbnail | `design-video-thumbnail` |
| Visual and diagram plan (long-form 16:9) | `plan-video-visuals` |
| Short visual plan: lane, `visual_style` (sketchnote or editorial), 9:16 layout per beat, coverage | `plan-short-visuals` |
| Creative motion concept, styleframes, animatic, and independent motion proof | `design-explainer-motion` |
| Approved asset production and rendering | `produce-video-assets` |
| Real footage, screenshots and screen recordings with provenance and rights | `gather-broll` |
| Footage bank: indexing every shoot, review pages | `index-footage` |
| Finding the creator's own footage by description (pictures, speech, sound, words), "more like this" | `search-footage` |
| Creative direction: treatments with 2–3 directions, re-direction after a watch, narration mode and language, footage asks (mainly footage-led vlogs) | `direct-video` |
| Footage-led vlog edit (family or travel film, `video_format: footage-vlog`) | `edit-vlog` |
| Colour look and grade | `grade-video` |
| People registry and face matching from the creator's names ("Who is this?") | `recognize-people` |
| Who is speaking and what was said in raw footage ("Who is speaking?") | `analyze-footage-speech` |
| Blind likeness ratings and the ledger that gates every image of the creator | `evaluate-presenter-likeness` |
| Presenter identity, the avatar and voice registry (`presenter-profile.yaml` tiers), consent, and new looks or voices | `manage-presenter-avatar` |
| Rendering the creator's twin or AI voice from approved lines: per-line clips, hard cuts, word check, receipt | `make-avatar-video` |
| Character animation, localization, enhancement, and other specialist media tools | `produce-video-assets` (no adapter or script exists yet; treat as unavailable) |
| Audit and selectively import a missing donor capability into an existing owner | Private donor-audit skill *(if installed separately; never a runtime dependency)* |
| Footage ingest, synchronization, transcript edit, assembly, overlays, and mechanical verification | `edit-youtube-video` |
| Editorial-style Short: one HyperFrames composition from `scenes.json`, mix, verify report | `compose-editorial-short` |
| Sketchnote-style Short: assembly, captions from the locked script, Short cut QA | `edit-vertical-short` |
| Rough-cut and caption review; the cut player for the creator's timed notes (long-form and Shorts) | `review-video-cut` |
| Ranking Short moments and reusable material in a finished long-form video | `find-short-moments` |
| Packaging: long-form title-thumbnail pairs and description; the Short package (Title, Cover, Captions, Approval) | `package-video` |
| Thumbnail checks, the options board, the creator's picks and finals | `review-video-thumbnails` |
| Social package: platform copy, carousels, quote cards, captioned vertical clips (drafts only) | `social-derivatives` |
| Immutable YouTube Release after explicit `send it` | `publish-video` (preflight and fixture recording only; no live upload adapter) |
| Content calendar page: month grid, posts, previews | `track-content-calendar` |

## Companion engines and providers

Claude Code is the primary host. Availability was last checked on 2026-10-17; `python3 -m tools.workspace.studio_status` reports local tools. Codex support was removed on 2026-10-26, so there is one column of tools.

| Need | Claude Code | Boundary |
|---|---|---|
| Direct image generation or editing from the creator's sample | The generation layer (`python3 -m tools.generation.generate run --job image --image <ref>`); a picture of the creator goes through `make_presenter_edit` | Use attached or local references; preserve identity and obtain approval |
| Additional image or generative-video models | The generation layer: `generate menu --job image|video`, `generate compare` for a side-by-side | The layer refuses a model without a price on file and a passing live test; cost approval before paid use |
| Spoken scratch narration or voiceover in the creator's voice | The creator's ElevenLabs professional voice clone (the HeyGen PVC is rejected, the creator 2026-11-17: "terrible") via `python3 -m tools.presenter.voice.presenter_voice --preset <name>` (presets in `voice-presets.yaml`) | ElevenLabs characters from the Creator plan; disclose before long reads |
| Deterministic React video, captions, diagrams | retired for new work (HyperFrames renders motion); `legacy kit (optional / retired for new work)` stays for older brand-asset renders | Reusable logic lives under `tools/`. Episode artifacts stay in the VID project |
| All motion: sketchnote pages, editorial Short compositions, HTML/CSS/GSAP, audio-reactive | pinned `hyperframes` CLI (user-level skills); import the rendered mp4 as an edit-plan layer | New motion is native HyperFrames |
| Legacy source migration | unavailable | One-way migration only; never use as a runtime bridge |
| Local transcription | `whisper-cli` with the model in `~/.local/share/whisper-cpp/models/` | ElevenLabs `scribe_v2` is paid and requires `--approve-paid-api` |
| Broad source research | `anthropic-skills:deep-research` or web search | Primary sources remain authoritative |
| Current creator-topic discovery | `last30days` skill | Use as a scouting layer; coverage is not a durable ledger |
| YouTube outlier and packaging research | `research-creator-content` collectors (yt-dlp) | Competitor claims are not factual sources |
| Independent content scoring | an independent reviewer subagent | Preserve useful critique; do not optimize blindly for a number |
| Caption-file generation from an approved final transcript | `edit-youtube-video` caption scripts | Editing transcripts stay with `edit-youtube-video` |
| Long-form to vertical clips | `social-derivatives` (`tools.packaging.cutdowns.make_vertical_clip`: crop, local captions, loudness) | Run after the long-form cut is stable; no speed or pitch changes |
| Presenter avatar generation | HeyGen CLI (`~/.local/bin/heygen`, Creator OAuth) through `make-avatar-video` | About 1 Creator credit per 10 s on Avatar III; disclose and get the creator's go-ahead per batch |
| Google Sheet mirrors | unavailable until a Sheets connector is connected | Report the Sheet step as skipped; files and manifest remain authoritative |

YouTube Content Studio owns the user-facing workflow, routing, brand rules, approvals, and artifact contracts. A donor project may inform a plugin-native adapter, but it never becomes a parallel production system.

Presenter generation runs through the official HeyGen CLI and the creator's trained ElevenLabs voice (verified 2026-10-12). Every render needs a disclosed cost and the creator's go-ahead; a synthetic voice or avatar in a published cut is his decision per video.
