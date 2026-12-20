---
name: write-video-script
description: Write, revise, score, and lock an evidence-led, high-retention YouTube script in the creator's natural voice. Use after a video angle is approved, when asked to outline or draft a long-form video, improve a hook or retention structure, assess spoken pacing, or revise an existing script. Do not write Shorts, Reels or TikTok scripts (write-short-script), invent research, overwrite a locked script without approval, or publish content.
---

# Write Video Script

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Produce one canonical `script.md`. Git history and `_snapshots/` own versions; never create `script-v2.md`.

## Preconditions

Read `DIRECTOR.md` at the repo root first: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

Read the project `AGENTS.md`, manifest, `editorial-brief.json` when present, content brief, approved `angle-brief.md`, source notes, and the creator's voice guide at `<brand>/VOICE.md`. Read `references/voice-and-category-contract.md` and `assets/script-category-profiles.json`. Require `approvals.topic_and_angle: approved` before drafting the full script.

## Workflow

Read `../../references/editorial-request-contract.md` before intake or revision: reuse the take the creator already supplied, preserve agreed scope and series order, and test his claims before treating them as facts.

1. Confirm the approved idea and angle, then select one video category from `assets/script-category-profiles.json`. Keep `voice_profile: sid-core`; adapt proof, pacing, and beat grammar through the category.
1b. Establish the creator's take before any hook, preview or outline: reuse his answers already in the conversation and ask only unanswered material questions from these prompts in one message ("What do you think this means?", "What would you tell a friend about it?", "Have you tried it, and what happened?", "What annoys you about how others cover it?", "What should the viewer do or think afterwards?"); a voice note or a ramble works. Keep his answers word for word in the packet's `sid_take.answers`, his point in one line in `sid_take.take`, and in `sid_take.evidence_check` where the research supports it and where it stops. The promise, beats and ending build to his take; the research backs it rather than replacing it. When he already said what the video is, keep that as the spine (`research-video-angle` step 5). Skip only when he says so (quote him in `sid_take.skipped_reason`). The validator fails a schema 3 packet without it. (creator 2026-10-13 on the Haiku Short, and 2026-10-18 on the content-system explainer: "I thought we were explaining our content system".)
2. Copy `assets/script-packet.template.json` to the project as `script-packet.json`. Cite the creator's voice evidence in `voice_evidence_ids` with the VOICE.md evidence IDs (E1-E6) the draft leans on. Editorial Intelligence was retired on 2026-10-15, so `idea_id`, `selected_hook_id` and `transcript_insight_ids` stay empty unless an old editorial export exists for this idea; then connect them to it as before (accepted voice-signal script decisions also count as voice evidence). Treat competitor transcripts as audience and treatment evidence, never factual authority.
3. Build the claim ledger, category proof plan, promise contract, and beat outline using `assets/script-outline.md`. Each verified claim needs a primary source URL and `source_quality: primary`; every beat needs an example or demo and must name its evidence keys. The proof plan must satisfy every `required_proof` item in the selected category profile.
4. Before writing hooks, read `studio-plugin/references/hook-principles.md` (themes, curiosity and identification, stage fit) and `<brand>/audience-profile.md` (avatar, pillars; approved by the creator 2026-10-18). Set the packet's optional `pillar` (1-4) and `stage` (long-form is usually mofu) and give each hook variant a `theme`. When the video was promoted from a Short that beat its usual (the measurement loop's proposal), cite that Short and its multiple as evidence in the packet's research notes. Then read `python3 -m tools.writing.scripts.hook_bank patterns --format long`, `python3 -m tools.packaging.title_bank patterns` and `python3 -m tools.analytics.learnings applicable --skill write-video-script`, and note in the packet which patterns and learnings the hooks lean on. Create `script-preview.md` with three original hook variants (at least one built from the creator's own phrasing in `sid_take`; `hook-principles.md` section 1), one selected variant, one recommended cold open, and one representative body beat. Use hook patterns only as inspiration. Log each variant in the hook bank (`python3 -m tools.writing.scripts.hook_bank add <VID> --option A --format long --theme ... --stage ... ...`) and the creator's pick with his words (`python3 -m tools.writing.scripts.hook_bank decide`). Stop for direction approval before writing the full script, then record the creator's choice and his words in `preview.direction_status`, `preview.approved_at` and the project `memory.md` instead of inferring approval from the file.
5. Run `.venv/bin/python -m tools.writing.scripts.validate_script_packet --packet script-packet.json --category-profiles assets/script-category-profiles.json --stage draft` (add `--editorial-export FILE` only when an old export exists). An unknown category, missing proof obligation, unsupported verified claim, missing or unknown voice evidence, fewer than three hook variants, unapproved preview, missing promise contract or ending, or evidence-disconnected beat blocks the draft. Without an export, the idea, transcript-insight and script-decision checks are reported as `not_linked` notes, not errors; with one, a missing idea, unreviewed insight or unrelated hook still blocks.
6. Draft the first 30 seconds first: tension, promise, credibility, and forward motion without greeting or throat-clearing.
7. Structure the body as claim, evidence, interpretation, example, and payoff. Re-open curiosity only when a later beat genuinely resolves it.
8. Write for speech: short clauses, concrete nouns, varied sentence length, and transitions a human would actually say. Follow VOICE.md and the category adjustment; use `assets/annotated-script-sample.md` only as a format demonstration. Before showing a draft, run the edit passes (including the viewer pass) and the read-aloud check in `references/edit-passes.md`.
9. Mark visuals sparingly in brackets. Exclude stage directions from spoken word count.
10. Verify every factual claim against the project's primary sources. Mark unresolved claims instead of smoothing over them. Re-run the packet validator after revisions.
11. Run a creator table-read before script approval. Record stumbles, spontaneous rewrites, and accepted phrasing in the packet's `table_read` and the project `memory.md` (the retired Editorial Intelligence `record-script-decision` is gone); a correction that changes how the creator's voice works goes to VOICE.md and `python3 -m tools.analytics.learnings fold`. Do not treat model preference as voice evidence.
12. Score with `references/retention-rubric.md`. When the Growth Engine `expert-panel` skill is available, use it as a second quality gate and preserve its useful critique, not its performative scoring trail.
13. Revise up to three rounds. Stop if the script becomes less natural while chasing a numeric score.
14. Run `python3 -m tools.writing.scripts.validate_script_packet --stage approval`. A missing completed table-read blocks approval even when the draft otherwise validates.
15. Write or update `script.md`; record the decision in `memory.md`. Keep manifest script approval pending until the creator approves.
15b. Read-along audio, every time the creator gets the script (an outline, a draft act, a revision): `python3 -m tools.presenter.voice.read_along <project>/script.md` makes a free on-device read in his local VoiceStudio clone (no credits; it re-reads only changed paragraphs, so a long script costs minutes once and seconds after). Send him `scratch/read-along/read-along-<sha8>.mp3` with the script (SendUserFile) so he can listen while he reads, and name any paragraph the word check flags. A long-form read takes a while the first time: run it in the background and send the script first. It's for his ears only, never narration for the cut. (the creator, 2026-11-14: "whenever we generate any script get the full audio of that as well with the script... this way i can hear it as well while reading it but dont wanna spend on that".)
16. Prepare the `script` human-review receipt using every current criterion from `evals/human-rubrics.json`, concrete evidence from the exact script and table read, and the script SHA-256. The creator must explicitly accept the receipt decision; a model critique cannot name itself as the human reviewer. Validate it through `python3 -m tools.pipeline.validate_human_review`.
17. Lock only after the creator explicitly approves and the exact-artifact human-review receipt passes. Then record a `script_lock` decision and set the manifest script path, status, hash, review-receipt reference, and lock state. The final spoken transcript may later add `final_spoken_comparison` voice evidence without rewriting the locked script retroactively. After lock, hand off to `narrate-and-integrate` for the creator's scratch-narration timing before visual planning.

## What this video can feed

At script lock, the video's spin-offs (Shorts, posts and carousels per act) come from its content tree: `python3 -m tools.planning.calendar.month_plan tree <VID>` writes `publish/content-tree.json` and `content-tree.md` as provisional slots, named by plan type (`tools.planning.calendar.month_plan` OWNERS). Show it to the creator with the locked script; his picks are recorded through `plan-content-month`, and nothing is made or posted from a proposal.

## Hard rules

- Never fabricate personal experience, product behavior, statistics, or quotations.
- Never copy competitor phrasing, story order, title logic, or distinctive treatment from the hook bank or transcripts.
- Do not repeat the title and thumbnail promise verbatim in the opening.
- Do not use fake open loops, constant pattern interrupts, or generic creator clichés.
- Preserve the creator's actual point of view, including uncertainty and caveats that matter.

## Resources

- `assets/script-outline.md` provides the working structure.
- `assets/script-category-profiles.json` defines the creator's core voice and category proof obligations.
- `assets/script-packet.template.json` defines the evidence-to-beat contract.
- `assets/annotated-script-sample.md` demonstrates the format with original copy.
- `references/voice-and-category-contract.md` defines selection and preview gates.
- `references/retention-rubric.md` provides the quality gate.
- `references/edit-passes.md` provides the four-pass edit and read-aloud check.
- `<brand>/VOICE.md` is the canonical voice source.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `script_drafting` when drafting starts: `python3 -m tools.pipeline.phase advance <VID-project> --to script_drafting --by write-video-script`
- `script_locked` right after the lock (`--sid-said` with his lock words): `python3 -m tools.pipeline.phase advance <VID-project> --to script_locked --by write-video-script`
