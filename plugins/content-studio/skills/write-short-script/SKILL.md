---
name: write-short-script
description: Write, check and lock a vertical Short, Reel or TikTok script in the creator's voice, result first, with a claim ledger, beats tagged by visual intent and a deterministic validator. Use when the creator asks for a Short or Reels script, a short-form or TikTok script, a same-day launch Short about something just announced, a hook for a Short, or a Short cut down from his own recorded lines. Do not write long-form scripts (write-video-script), plan visuals or layouts (plan-short-visuals), render the avatar or voice (make-avatar-video), or publish anything.
---

# Write Short Script

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

One Short, one idea, in the creator's words. The packet `short-script.json` owns beats, claims and approvals; `script.md` is rendered from it and is what the creator reads and locks.

## Read first

1. The VID project's `AGENTS.md`, `content-manifest.yaml` and angle card (`angle-brief.md` written from a `research-short-topics` shortlist card, or the creator's brief in chat for a launch). No project yet: `new-video-project` with `format: youtube-short`.
2. `<brand>/VOICE.md`, especially the Shorts row and the Never list.
3. `references/short-form-rules.md`: the binding rules, their evidence and the skeletons.
4. `studio-plugin/references/hook-principles.md`: the five hook themes, the curiosity and identification test, stage fit and the variant and adapt methods.
5. `<brand>/audience-profile.md`: who the Short is for, the four pillars and the funnel stages. While its `status` is `draft`, say so when a choice leans on it.
6. For background only: `<banks>/research/youtube-channels/shorts-pattern-analysis.md`. It is structure evidence; never reuse a creator's line or story order.

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

## Workflow

Read `../../references/editorial-request-contract.md` before intake or revision: reuse the take the creator already supplied, preserve agreed scope and series order, and test his claims before treating them as facts.

Read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, with his words as evidence, and a rule there wins over this skill's defaults.

1. **Angle card in.** Confirm one idea, the result, the proof, the stakes and who tried what. Check recent projects: no third Short on the same topic inside a week.
1b. **The creator's take, before anything else is written.** Reuse the take already supplied in this conversation; ask only unanswered material questions from these prompts in one message ("What do you think this means?", "What would you tell a friend about it?", "Have you tried it, and what happened?", "What annoys you about how others cover it?", "What should the viewer do or think afterwards?"); a voice note or a two-minute ramble works as well as typed answers. Keep every answer word for word in `sid_take.answers`, write his point in one line in `sid_take.take` (his words where possible), then research his take: back it, and write in `sid_take.evidence_check` where the evidence supports it and where it stops. The argument (rule 30) builds to this take; the launch facts and the claim ledger serve it. Skip only when the creator says so, and quote him in `sid_take.skipped_reason`. Repo-series episodes (`series.id: trending-repos`, "Open Source You Should Know") always skip it: the creator, 2026-11-23, "why do u need my take just my take isnt always needed"; use that quote as the reason and never hold the draft for a take (Repo-episode mode below). For other explainer Shorts where he has offered no take, draft first and let him add one at review. Rule 36; the validator fails a schema 2 packet without it. (creator 2026-10-13, Haiku: "i dont care just about haiku's release", "say something that is actually useful and meaningful".)
2. **Lane, format, pillar and stage.** Set `pillar` (1-4) and `stage` (tofu, mofu, bofu) from the audience profile and the idea bank's `classify` record, or propose them for the creator. The stage decides the close (step 5). Declare `lane` (demo: at least 70% screen, graphic or B-roll; story: mostly face) and `format` (launch, demo, opinion, story, cutdown). Suggest `visual_style` from what the Short does: editorial when it reports a launch or news, demos a product, compares X vs Y or takes an industry view (launch and demo formats almost always); sketchnote when it explains how something works; either for a personal story or pure opinion. The creator confirms it at visual-plan approval. Copy `assets/short-script.template.json` to the project as `short-script.json` and set `target_seconds`. When the narration is a voice clone read, set `narration_wps` to that voice's natural rate (story-lively: about 2.9) so the word budget matches a read played as recorded; never plan on speeding the read up or trimming its pauses (shorts-profile, "a natural read, never squeezed", 2026-11-24).
3. **Claim ledger.** One row per factual claim with its source URL. Set `tested_by_sid` only when the creator said he ran it, and record where in `test_evidence`. Every untested claim must be credited in the spoken line.
4. **Three result-first hooks.** First read what worked: `python3 -m tools.writing.scripts.hook_bank patterns --format short` (our picks and results beside the corpus multiples), `python3 -m tools.packaging.title_bank patterns` and `python3 -m tools.analytics.learnings applicable --skill write-short-script`. Record what you leaned on in the packet's `hook_sources` (pattern keys or hook ids) and `learnings_used`; the validator warns when `hook_sources` is empty. Then write different hook types from his phrasing first (rule 38: his `sid_take` answers are the raw material, and at least one option stays close to his words), each 12 words or fewer, each landing the result in the first 3 s. Give each option a `theme` (problem, belief, question, result, trend; use at least two different themes) and one line each for `curiosity` (what keeps them past 3 s) and `identification` (why the avatar sees it's for them). Read `python3 -m tools.writing.scripts.hook_bank patterns` by theme as well as by type. Show the creator; he picks one or writes his own. Record `approvals.hook`, log every option with `python3 -m tools.writing.scripts.hook_bank add <VID> --option Hn --text ... --type ... --theme ... --stage ... --pillar ... --format short --source <VID>/short-script.json` and his pick with `python3 -m tools.writing.scripts.hook_bank decide <VID>:Hn --verdict pick --sid-said "his words"`, then `python3 -m tools.writing.scripts.hook_bank catalog`.
5. **Beat sheet.** Fill the matching skeleton from the rules file: each beat gets `intent`, `visual_intent`, `est_seconds` and its claim IDs. Mechanism by about 25%, one turn at 35 to 55%, caveat beside the claim it qualifies, close on a thesis or a long-video pointer, then by default one short spoken ask as the last sentence (a comment question tied to the thesis, or follow for more like this; offer both and let the creator pick or turn it off with `cta.no_ask_reason`). Fit the close to the stage: tofu asks a comment question or a follow, mofu points to the long video, bofu offers a real resource (comment-resource, rule 20) and nothing else. **Loop Short** (rule 39, the loop-shorts experiment, only on a Short picked for it): the last sentence leads straight into the first on replay; set `loop: {"bridge": "<last sentence> <first sentence>", "experiment": "loop-shorts"}` and read the bridge to the creator as it will be heard; move the ask before the final line (`cta.placement: before-final-line`) or on screen and in the caption (`on-screen`, `cta.on_screen_text`); no end card. Propose bridge wording, never rewrite his lines to fit it.
6. **Draft.** Write the beat text in the creator's voice (VOICE fingerprint, his own week as the example). Jokes, analogies and metaphors go in `offered_options`, never into beats. **No production jargon in spoken lines:** words from how we make the video (pop, beat, effect, cut, card, overlay, phase, script, B-roll) never go in what the creator says; write what the viewer sees and gets ("we want to not just say pop, like people don't know what that means... we are being too literal", claude-edits rough v2, 2026-10-19). This is different from VOICE.md's rule to keep the real technical term of the topic (agent, harness, MCP): name that term and explain it in plain words. Render `script.md` from the beats: frontmatter, one `## B1 · intent · visual · N s` heading per beat, spoken words under it, visual notes in square brackets.
7. **Validate.** `python3 -m tools.writing.scripts.validate_short_script --packet <VID>/short-script.json --script <VID>/script.md`. Fix every failure before showing the creator. Show warnings with the exact line (number consequence checks need his call).
7b. **Plain read before the creator sees it.** The validator checks structure, not sense. Read every sentence as a viewer who hasn't seen the research: each one is a complete, plain thought (no clause wedged in or trailing at the end, no "it" or "one" without a clear noun), every number says what it means in the same sentence ("sitting there for 27 years, and nobody caught it", not "sat in OpenBSD for 27 years"), and anything the viewer needs to follow (why a fix becomes an attack map) is said, not assumed. Fix `number_consequence_check` warnings in the line; don't pass them through. Explain a mechanism to a super non-technical viewer through a tiny worked example they can do in their head (3 × 7 = 21, then 21 backwards), and name the concept only after; no definition lists and no teacher signposts ("Here's the question", "Here's one example") (the creator, 2026-11-29, P vs NP: "this isn't helping me understand i want to explain to super non technical general audience"). If clearer lines run long, raise `target_seconds` (60-100 s is fine) rather than compress back into shorthand. (the creator, 2026-10-22, ai-security-race: "Why are your lines so weird? Like for 27 years, like why is that line just cutting off there? Like what does that 27 years mean?")
7c. **Read-along audio, every time the creator gets the script.** Before showing any draft or revised `script.md`, make its free read-along: `python3 -m tools.presenter.voice.read_along <VID>/script.md` (local VoiceStudio clone, on-device, no credits; it opens the app if needed and re-reads only changed paragraphs). Send the creator the `scratch/read-along/read-along-<sha8>.mp3` with the script (SendUserFile) so he can listen while he reads, and mention any paragraph the word check flags. Redo it after every accepted edit batch. It's a scratch read for his ears, never narration for a cut. (the creator, 2026-11-14: "whenever we generate any script get the full audio of that as well with the script... this way i can hear it as well while reading it but dont wanna spend on that".)
8. **Voice read in his professional voice (optional).** The read-along covers listening. A read in his trained voice bills ElevenLabs characters on his ElevenLabs PVC (the HeyGen voice is rejected, the creator 2026-11-17), so state the count and wait for his go: `python3 -m tools.presenter.voice.presenter_voice --preset <preset> --text-file <lines.txt> --out-dir <VID>/scratch/voice-read/`. Record the preset, measured seconds and stumbles in `voice_read`. Presets are still being auditioned; don't fix one.
9. **The creator's edits, one line at a time.** Propose before and after for a single line or beat; change the packet and `script.md` only for wording he agrees to. Snapshot `script.md` to `_snapshots/YYYY-MM-DD-<reason>-script.md` before each accepted batch and log each change in `sid_edits`. His ad-libs and joke lines beat model lines. Re-run the validator after every batch.
10. **Lock.** Only on the creator's explicit approval of the exact script. Set `status: locked`, `approvals.script_lock` (approved_by the creator, date, SHA-256 of `script.md`), run the validator once more, then update the manifest `script` block (path, packet_path, sha256, status, locked, locked_at, locked_by) and add a `memory.md` entry. Hand off to `plan-short-visuals` (it reads the locked packet), then `make-avatar-video`.

## Launch fast track

For a same-day launch Short. Target: under 3 hours of agent time, the creator's approvals the only waits.

1. Source sweep: the official post, docs and demo video. Ledger every claim with its URL. Ask the creator the take questions (step 1b) in the same message, with "have you tried it?" first; set `launch.sid_has_tried` and `sid_take`. A launch Short leads with the launch, then his take on what it means (rule 31).
2. Combine steps 4 to 6 into one message: three hooks, the beat sheet and the draft, all from the launch/news skeleton. Report what was shown; credit the source in the line ("Anthropic says"); add a first-person line only for what the creator ran.
3. Validate, then one round of line edits, then lock on his go. Include the free scratch read-along from step 7c unless the creator explicitly declines it for this delivery. Skip only the optional paid professional voice read unless he asks.
4. Hand the source URLs to `gather-broll` for official footage and screenshots with provenance.

## Adapt mode

When the Short starts from an outlier (one of ours, a hook-bank swipe or another creator's video that beat its channel's usual): put the source in `adapted_from` with the path to its transcript and one or two lines on why it worked (topic, hook, structure). Then write an original script in the creator's voice for his audience and his own proof. Keep the idea and the structure, never the wording or story order; the validator fails any 6-word run shared with the transcript (`adapted_copies_phrasing`).

## Repo-episode mode (Open Source You Should Know)

For the daily repo series (`series.id: trending-repos`): the agent drafts the whole script in the creator's voice from the repo's research brief, with no take step (the agreed exception; the creator, 2026-11-23: "why do u need my take just my take isnt always needed"). Read `references/repo-episode.md` and the approved pilot `<projects>/VID-YYYY-MM-example/script.md` first, copy `assets/repo-episode.template.json` to the project as `short-script.json`, and keep `script_mode: "repo-episode"`: that field is how a routine calls the mode and what turns on the validator's `repo_*` checks.

- Cover the nine-part checklist (`repo_checklist`) as one connected story; write `argument` first.
- One honest limit, said once (one caveat beat); other caveats on screen. No stack of hedges, no defining "repo" or "stars", no kill-shot hook, no spoken series name.
- Close: who should get it, the link, the keyword inside the DM promise (`cta.resource_ask`), then end on "follow for more open-source repos like this" (`cta.type: follow`). The keyword is a common, sayable word of 3+ letters that fits the pitch, not the repo's name by default; `cta.resource` is the repo's github.com page.
- Length follows the explanation, about 70 to 100 s; never a word cap.
- Validate with `--mode repo-episode`, then the plain read, the read-along and an independent `editorial-reviewer` pass before the creator sees it. Steps 4 (hooks), 9 and 10 (the creator's edits and lock) are unchanged: the mode drafts, it never approves or locks.

## Hook variants (hook tests on Trial Reels)

On by default for series Shorts (creator 2026-11-17: hooks are tested as trial reels, and it must run "auotmayiclaly"), except the repo series, which has none; for any other Short, only when the creator turns them on (2026-10-18: "Yes, opt-in per Short").
- After the body is locked, set `variants.enabled: true` and write one or two alternative texts for the hook beat B1 (`V1`, `V2`; three at most), so the test has two or three hooks counting the picked one.
- Each variant gets a different theme from the picked hook, stays close in length to B1, and at least one hook stays close to the creator's own words (rule 38). The body and close stay identical.
- Log each with `python3 -m tools.writing.scripts.hook_bank add <VID> --option V1 ... --theme ...`.
- The creator approves them with the script (`variants.approved: true`); that is his only step. Without his yes, there is one hook.

What happens after (no manual steps): the edit renders one master per hook; `publish-video` posts each as an auto Trial Reel a day apart and holds the other platforms; `tools.analytics.checkpoints.trial_hooks` compares the hooks at the same age (72 h), sends the winner's master to the held posts, and writes every hook's numbers to the hook bank (`result --at trial`). Read `hook_bank patterns` before drafting, so new hooks start from what won.

## Cut-down mode

When the Short comes from the creator's own recording (VOICE prefers his real words): set `source_mode: cutdown`, `format: cutdown`, and give every beat `source: {recording, start, end, verbatim: true}`. Moment finding and ranking belong to `find-short-moments`: take the source times from the project's `publish/derivatives/moments.json` for the moment the creator picked. Never change a word. When a rule fails, the validator reports it as a warning: pick another moment or trim at a sentence boundary instead of rewriting.

## What this piece can feed

After the Short locks, propose (never make) what it can feed, one line each, in your reply to the creator. Name each by its plan type (`tools.planning.calendar.month_plan` OWNERS), so a pick becomes a slot as it is:
- `quote-card`: a strong line on a card (`post-formats/quote-card.md`; never the caption repeated);
- `ig-story` or `yt-community-post`: a poll or pointer planned for the day the Short goes out (`social-story` builds the frames from what actually went out);
- `x-post`, `x-long-post` or `linkedin-post`: the Short's point as a written post (`write-social-posts`);
- `trial-reel`: a hook-variant set, only if the creator turns hook variants on for this Short.

Record the proposals in the project's `content-manifest.yaml` (`spin_offs: [{type, line_or_angle, why}]`), not in the locked packet. The creator's picks become plan slots through `plan-content-month`. Drop the ones he passes on; never post a proposal.

## Storage contract

- In the VID project root: `short-script.json` (packet) and `script.md` (rendered, the locked artifact). One of each per Short project; Git history and `_snapshots/` own versions, never `script-v2.md`.
- Voice reads: the project's gitignored `scratch/voice-read/`.
- Production state, hashes and lock: `content-manifest.yaml`. Decisions: `memory.md`, append-only.

## Boundaries

- Never rewrite a script unilaterally, even when asked for a new version; a full alternative goes in a separate proposal file, close to his lines. When the creator hands over sources or direction and asks for the update, apply targeted edits in place, then show him every change (VOICE.md, "Edits to his script").
- Never invent a test, a result, a quote or a number. Mark unresolved claims instead of smoothing them over.
- No separately billed voice read, avatar render or generation without the creator's go on the stated cost. Keys come from your workspace secret wrapper (or `cs keys`).
- Never lock without the creator's explicit approval. Never publish, post or schedule.

## Resources

- `references/short-form-rules.md`: the numbered rules with evidence, validator codes and the four skeletons plus cut-down.
- `studio-plugin/references/hook-principles.md`: hook themes, curiosity and identification, stage fit, variants and adapt mode.
- `assets/short-script.template.json`: the packet schema with field notes.
- `tools.writing.scripts.validate_short_script`: deterministic checks; `--self-test` runs the fixtures in `assets/fixtures/`. Its `abstract_run` warning flags 3+ beats in a row with no number, name or product.
- `references/repo-episode.md` and `assets/repo-episode.template.json`: the repo-series mode, its checklist, close and `repo_*` codes; practice proof in `studio-plugin/evals/repo-episode-script/`.
- `references/hook-formulas.md`: 26 named hook shapes as an idea list for widening the three options (not rules; the clashing ones are marked).

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `script_drafting` when drafting starts: `python3 -m tools.pipeline.phase advance <VID-project> --to script_drafting --by write-short-script`
- `script_locked` right after the lock (`--sid-said` with his lock words): `python3 -m tools.pipeline.phase advance <VID-project> --to script_locked --by write-short-script`
