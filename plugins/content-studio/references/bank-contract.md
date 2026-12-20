---
type: reference
description: The contract every content bank follows (thumbnails, titles, graphics, and later ones), so they all record work the same way, keep the creator's decisions in his words, and feed results into the next video.
---

# Bank contract

A bank is the channel's long-term memory for one kind of creative output. Every bank answers the same four questions: what did we make, what did the creator decide, how did it do, and what is winning elsewhere. They are built the same way so a skill that knows one bank knows them all.

## Required parts
| Part | Rule |
|---|---|
| Home | `<banks>/<bank>/`, with a `README.md` (layout, events, commands, guardrails). |
| `history.jsonl` | Append-only, the source of truth. One JSON event per line with `at` and `event`, plus `video` where it applies. Never hand-edited. |
| Records | Anything too big for an event (specs, renders, masters) lives in files that events point to, with a checksum where it matters. |
| Generated views | `catalog.md` and `catalog.json`, plus a SQLite file (`<bank>.db`, gitignored) with an `events` table and typed tables or views. One command rebuilds all three from history. |
| One script | A single command-line tool owns every write: add, decide, result, catalog, status. Gates live in the script, not in prose. |
| The creator's decisions | A decision event carries the creator's exact words (`creator_said` (or legacy `sid_said`)). Agent-side drops are a different event and carry their evidence. |
| Outcomes | Results flow back as events: Test & Compare winners with share, and 24h, 7d and 28d checkpoints from `measure-video-performance`. |
| Outside evidence | A swipe or research section of other channels' work, each item with its source and a measured multiple (views against that channel's usual). |
| Shared vocabulary | Tags or patterns computed from content the same way for our items and outside items, so "what wins elsewhere" and "what won for us" line up. |
| Guard | `tools/workspace/hooks/thumbnail_guard.py` blocks hand edits to each bank's history, generated views and gated folders. |
| Privacy | Images of the creator, raw media and databases are gitignored; specs, decisions and history are tracked. |

## Search
- Keyword search is the default and stays stdlib-only.
- `--semantic` ranks by meaning with EmbeddingGemma 2 (text-only) via optional Wave 2 `tools.shared.semantic` (if installed), falling back to keywords with a note when missing. Today: `python3 -m tools.assets.broll.broll_bank find`, `python3 -m tools.assets.manage_media_library search`, `python3 -m tools.motion.explainer.graphics_bank find` and `python3 -m tools.research.ideas.idea_bank find` (and `add` lists the 3 closest ideas).
- Vector caches live in `~/.cache/content-agent/embeddings/<bank>/`, never in a bank folder, so they need no guard entry and never reach git.
- Meaning scores sit close together (about 0.6-0.9): rank by them, never use them as a cut-off.

## Banks today
| Bank | Home | Script | Status |
|---|---|---|---|
| Thumbnails | `thumbnail-studio/` | `tools/thumbnails/thumbnail_studio.py` (+ `tools/thumbnails/composition/make_thumbnail.py`, `tools/thumbnails/review_board.py`) | Meets the contract. Also gates likeness and finals. |
| Titles | `title-bank/` | `tools.packaging.title_bank` | Meets the contract (built 2026-10-12). |
| Graphics | `graphics-bank/` | `tools/motion/explainer/graphics_bank.py` | Meets the contract (built 2026-10-12). Logs every page, pop and capture per video, including iterations and cuts. |
| Shared media library (promoted masters) | `media-library/` | produce-video-assets `tools/assets/manage_media_library.py` | Holds immutable masters of graphics, B-roll and audio that the creator approved for reuse. Decisions and outcomes live in the graphics bank; a promotion is logged there with the creator's words. |
| Content calendar | `content-calendar/` | `tools.planning.calendar.content_calendar` | Meets the contract (built 2026-10-15). Its view is the content calendar review page (an artifact); items carry pillar and stage (from a planned slot, the idea bank or the manifest's `strategy:` block) and the catalog shows the funnel mix by month; a planned slot and the project item that fills it (`fills`, linked by `sync`) are one row; content-tree slots are `provisional` until `firm` records the creator's call; monthly plans from `plan-content-month` live in `plans/`; notes follow `review-note-contract.md`. |
| Published content | `<ledgers>/` (`releases.yaml`) | `tools.posting.releases` (record, verify, metrics, catalog) | `releases.yaml` holds rows and `history.jsonl` beside it is the append-only log. `catalog.md`, `catalog.json` and `releases.db` group every post by video and platform. Checked on the creator's scheduled post-check routine (if enabled). |
| Ideas | `idea-bank/` | `tools.research.ideas.idea_bank` | Meets the contract (built 2026-10-17). Every video idea with its source (audience comment, research, Short shortlist, launch, the creator), asks in the audience's words, evidence, the creator's decisions, the project it became and its outcomes. Replaces the retired AI Content Radar as the place ideas live. Since 2026-10-18 ideas carry an audience pillar and funnel stage (agent-side `classify` event, from `design-systems/<brand>/audience-profile.md`) and the catalog shows the up-next mix. |
| B-roll | `broll-bank/` | `tools/assets/broll/broll_bank.py` | Meets the contract (built 2026-10-17). Indexes every episode's `broll-manifest.json` (files stay in the episode), carries rights for reuse, logs reuse into other videos. |
| Footage *(optional Wave 2)* | `<banks>/footage-bank/` | `tools/footage/footage_bank.py` (if Wave 2 is installed) | Tracks `README.md` and `schemas/` only; media records and databases stay private and gitignored. |
| Hooks | `hook-bank/` | `tools.writing.scripts.hook_bank` | Meets the contract (built 2026-10-18). Every Shorts hook option and long-form cold open, the creator's picks in his words, 3 s hold and 30 s retention from `measure-video-performance`, and outside hooks with their multiples (59 from the Shorts corpus, 55 paraphrased from Mateo Jiménez's reels). Since 2026-10-18 hooks carry a theme (problem, belief, question, result, trend), funnel stage and pillar, set on add or by the agent-side `tag` event; the catalog groups them by theme (`studio-plugin/references/hook-principles.md`). Read by `write-short-script` and `write-video-script` before drafting. |
| Sounds | `sound-bank/` | `tools/audio/catalog/sound_bank.py` | Meets the contract (built 2026-10-17). Trending and evergreen audio for TikTok, Reels and Shorts: chart and roundup sightings with ranks and use counts, rights (in-app-only, original, cleared) that decide where a sound may go, the creator's keep or reject, uses and results. `pull-tiktok` refreshes the TikTok Top 50 and Viral 50. |
| Learnings | `learnings/` | `tools.analytics.learnings` | Meets the contract (built 2026-10-18). Learnings proposed from results, the creator's decisions, the file each one changed, and every correction folded from a memory note into its owning file. Read by the script writers (`applicable --skill`) and by `tools.workspace.workspace_status` `memory_drift`. |

## Next banks
- None queued. Proposed banks follow "When building a new bank" below.

## When building a new bank
1. Copy the shape of `tools.packaging.title_bank`: `load`, `append`, a `state()` fold, one subcommand per event, `catalog` writing md, json and db.
2. Add the bank's paths to the guard's protected list and test a denied write and an allowed README edit.
3. Wire the owning skill (read before creating, write every decision) and `measure-video-performance` (write outcomes).
4. Seed it from existing project files, and record anything inferred as an agent-side event, never as the creator's decision.
