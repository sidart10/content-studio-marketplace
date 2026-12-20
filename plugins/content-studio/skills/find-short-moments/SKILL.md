---
name: find-short-moments
description: Analyze a finished long-form video for derivatives. Ranks the best Short, Reel and TikTok moments (stand-alone, hook first, complete thought, visuals, length, and retention once the 7-day check has run), picks a Story clip, and inventories everything reusable (sketch pages and pops for 9:16 re-renders, quotable lines, stories told). Use after a video is locked or published when the creator asks what Shorts or Stories to make, which sections work as clips, what can be reused, or to re-rank clips with retention. Writes publish/derivatives/moments.md and moments.json. Do not lock a Short's words (write-short-script), plan its layout (plan-short-visuals), render anything, or post.
---

# Find Short Moments

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Turn one finished video into a ranked list of moments and an inventory of what it can reuse. This is step 1 of the derivatives stage (`../social-derivatives` owns the rest). The score is a first-guess aid; the agent's read and the creator's pick decide.

## Inputs (from the project manifest)

- Word timings. Prefer the captions SRT that was reconciled with `script.md` (it has the names spelled right), then the raw whisper words JSON. Timings must match the final master.
- The graphics plan or a `[{name, kind, start, end}]` list of what is on screen when. Its sketch pages and the camera A-roll (`pieces`, or list entries of kind `a-roll`/`face`) also set each candidate's first-1.5 s flag.
- Chapters (`publish/chapters*.md`).
- The audience-retention curve as CSV (`time,retention`, time in seconds or as a 0-1 share), once `measure-video-performance` has run the 7-day check.

## Workflow

For a Short, Reel or TikTok, read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, and a rule there wins over this skill's defaults.

1. Run the finder from the project root, using the absolute checkout path in place of `<checkout>`:
   `PYTHONPATH="<checkout>" python3 -m tools.packaging.cutdowns.find_moments --words publish/captions/<file>.srt --visuals <graphics plan> --chapters publish/chapters--<v>.md --duration <master seconds> --out-dir publish/derivatives --top 10`
2. Name each candidate's point and drop repeats. For every candidate in `moments.json` (`ranked` and `reserve`), write one plain line saying the point a viewer walks away with, in `publish/derivatives/points.json` as `{"<id>": "<line>"}`. When two candidates make the same point, tell the same story or land the same joke, give them the exact same line (or write `{"point": "...", "same_point_as": "<id>"}`). This is a yes/no call, not a score. Then run
   `PYTHONPATH="<checkout>" python3 -m tools.packaging.cutdowns.find_moments dedup-points --out-dir publish/derivatives --labels publish/derivatives/points.json`
   It keeps the higher-scored candidate of each point, records `same_point_as` on the dropped ones and refills the slate from the reserve. Two Shorts on the same broad topic are fine when each lands its own moment.
3. Read `publish/derivatives/moments.md`. For each top candidate, write a short rationale under **Agent notes**. Cover:
   - Does it make sense to someone who never saw the video? A span that opens on a back-reference ("that", "it", "this one") or mid-thought ("And...", "So...", "First, ..." straight on from the line before) is not ranked; its earlier-start variant is (`variant_of`, `start_moved_s`). Check the new start really begins the idea.
   - Does the hook land in the first 2 seconds, and what is on screen in the first 1.5 s (`first_1_5s`: `face`, `visible_event` or `unknown`)?
   - Does it end on a whole thought? Spans never end on a question the next sentence answers; check the payoff is inside.
   - Which lane is it, demo or story? The 40-60% graphics middle fails; see `../plan-short-visuals`.
   - What would you trim at a sentence boundary? Trim the start, never the payoff.

   Say where you disagree with the score.
4. Propose a slate: one Short per distinct idea (usually 6 to 8), each with its opening line, a cover title, its span (`cut_in` to `cut_out`) and lane, plus one Stories set (the Story clip, two or three quotable lines and a "new video" frame). Present them to the creator with times, opening lines and lanes. The creator picks.
5. Record the picks in the manifest's `derivatives` block. Each picked Short then goes to `write-short-script` in cutdown mode, using the creator's exact words with source times from `moments.json`.
6. After the 7-day check, re-run with `--retention` and note which moments moved.

## Shorts craft (from `<banks>/research/youtube-channels/shorts-pattern-analysis.md`)

- **Volume and cadence.** Propose one Short per distinct idea, usually 6 to 8 from a 10 to 15 minute video. Schedule about two a week, and never three on the same topic in one week (topic fatigue: 1.15x, then 0.22x, then 0.30x).
- **Length.** Spans run 20 to 100 s; 45 to 90 s is preferred. Under 50 s performed worst (0.71x); 65 to 100 s performed better when each extra 20 s adds a new reveal. Pick spans that build to a second reveal; don't pad.
- **Hook.** The surprising noun lands in the first 3 s, and the hook sentence ends by about 6 s. Open on the section's strongest line, not where the section starts, as long as it stands alone: when it needs the line before, move the start back to where the idea begins, never cut the payoff. Cut-downs have no opening title or hook text card; the title goes on the cover (`shorts-profile.md`, "Cut-downs from a long video"; this replaces the 2 s hook card). The creator's face or a visible event (a page drawing, a demo) should be on screen by 1.5 s; `first_1_5s` flags it and the agent says so when it is neither.
- **Flash-forward open (only with the creator's OK per Short).** 1 to 3 s of the Short's own payoff line or visual first, then the build. This reorders his words, so it needs his explicit approval for that Short.
- **Ending.** End on a thesis line plus a pointer to the long video (thesis or long-form plug: 1.34x and 1.86x). Don't repeat the hook as a slogan (loop-backs: 0.51x, n=4). A seamless loop, where the last sentence flows into the first, runs as the loop-shorts experiment (creator 2026-10-22, `write-short-script` rule 39): pick moments whose last sentence leads back into the first and whose first and last shots share a layout (`tools.packaging.cutdowns.build_short_slate` refuses a loop that ends on a page and opens on his face), alternate loop and normal Shorts in a slate, and mark them `"loop": true`.
- **Lane.** Demo (at least 70% graphics) or story (mostly face). The middle fails (0 of 22 reached 2x).

## The creator's guard rails (they win over the borrowed rules in `references/scoring.md`)

- Length 20 to 100 s, 45 to 90 s preferred. The sources' 15 to 60 s band is not used.
- A slate of 6 to 8 Shorts per long video.
- One Short that explains a whole section beats a narrow clip.
- No opening title or hook text card in a cut-down; the title is on the cover.
- No emoji hooks and no "POV:" hooks.
- Flash-forward opens only with the creator's OK for that Short.

## Rules

- Never change a word. Trim only at sentence boundaries.
- Handles (`cut_in`, `cut_out`) only add silence before the first word and after the last; they never reach a neighbouring word.
- A candidate is a source range on the final master, not a rewrite.
- Quotable lines are exact quotes. Paraphrases lose the quote marks.
- No billed calls. Everything here is local.

## Resources

- `tools.packaging.cutdowns.find_moments`: finder, ranker and inventory; `dedup-points` applies the point labels. `--self-test` checks the scoring and the clip rules (25% overlap, earlier-start variants, mid-thought openers, chapter-opener ends, setup-line ends, trailing questions, handles, first-1.5 s flag, dedup) on synthetic captions.
- `references/scoring.md`: the factors, weights, clip rules, `moments.json` fields and their sources.
