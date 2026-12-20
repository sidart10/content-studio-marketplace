---
name: research-video-angle
description: Research and select an evidence-backed angle for a personal YouTube long-form video or Short. Use when a committed video project is in the research phase, when the creator asks whether an idea is worth making, or when a topic needs audience, competitive, source, and differentiation analysis before script writing. Do not use for finding what to make a Short about this week (research-short-topics) or for the recurring creator-content pulse and 30-day ledger (research-creator-content). Do not write the full script or approve the angle on the creator's behalf.
---

# Research Video Angle

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Turn a committed topic into one defensible promise and angle.

## Workflow

Read `../../references/editorial-request-contract.md` before intake or revision: reuse the take the creator already supplied, preserve agreed scope and series order, and test his claims before treating them as facts.

1. Read the video project's `AGENTS.md`, `content-brief.md`, `content-manifest.yaml`, `editorial-brief.json` when linked, and Area rules. Stop if this is only an uncommitted idea: log it in the idea bank (`python3 -m tools.research.ideas.idea_bank add`) instead. Read the project's originating idea with `python3 -m tools.research.ideas.idea_bank show <idea>`: its audience asks are evidence of the tension.
1b. Establish the creator's take before researching angles, reusing his words already in the conversation and asking only what is materially missing: the take questions in `../write-video-script/SKILL.md` step 1b (what he thinks it means, what he'd tell a friend, whether he tried it, what annoys him about others' coverage, what the viewer should do afterwards). Keep his answers word for word in `angle-brief.md` under "the creator's take"; the script packet copies them into `sid_take`. Research then tests his take: back it, and say plainly where the evidence stops. (creator 2026-10-13 and 2026-10-18: generic angles got good only once his view came in.)
2. Gather current evidence from primary sources. Compose `content-research` when available. For software claims, prefer official documentation and direct product evidence.
3. Study current YouTube packaging, creator patterns, reviewed transcript insights, hook archetypes, and outliers. Compose `research-creator-content` when the linked handoff needs a refresh; otherwise use its exact evidence references and compose `yt-competitive-analysis` only for a missing packaging view. Do not treat competitor claims as factual sources or copy their creative treatment.
4. Separate audience tension, fresh mechanism, proof, stakes, and practical payoff.
5. Generate three meaningfully different angles. Score them with `references/angle-scorecard.md`. When the creator has said what the video is ("explain how my system works"), option 1 is that request done well and stays the default recommendation; competitor data shapes its packaging and hook, and any reframe of the topic is an alternative, explained in plain words (the creator, 2026-10-18: "I thought we were explaining our content system and how everything works, right?"). When his take is positive (the thing works, it is safer, it is worth it), research backs it and its limits become one short honesty beat late in the video, never the hook or the frame (creator 2026-10-23, Tesla Robotaxi: "NO NEED TO MENTION 32 LIKE ITS OWN FILE SAYS 32, THATS WEIRD TO START").
6. Log new demand evidence you found (search volume, comment counts, outliers) on the idea with `python3 -m tools.research.ideas.idea_bank evidence`. Write `angle-brief.md` with the originating idea ID (idea bank id), category hypothesis, transcript insight IDs, independent evidence table, rejected alternatives, recommended angle, promise, likely title territory, and unresolved risks.
7. Leave `approvals.topic_and_angle` pending until the creator explicitly approves. After approval, update only the manifest and append the decision to `memory.md`.

## Quality bar

- The angle can be expressed as one sentence.
- The promise is useful even if the viewer never buys anything.
- The mechanism is specific enough to demonstrate.
- Every material factual claim has a source.
- For a news topic, sweep the last few days wider than the post the creator shared: roundups, the most-viewed posts on the topic and the named incidents in them, then check each claim. Lead with the real-world case (people attacked, sites taken offline, money spent) over a lab test, and say which viral claims don't hold up. (creator 2026-10-22, ai-security-race: "has more security vulnerabilities than what you just uncovered... you are not pointing us to the latest")
- The angle is differentiated by substance, not louder wording.

Do not create a script, thumbnail, visual plan, or publish package.
How the story is told (structure, narrator, tone, footage asks) belongs to optional Wave 2 `direct-video` if installed; this skill owns the promise and claim checks.

## Repo-series episodes

For an Open Source You Should Know episode (`series.id: trending-repos`), run the repo research step before anything else: `python3 -m tools.research.repos.repo_research run --repo owner/name --project <VID-project>`. It reads the repo, tries it in a throwaway sandbox (20-minute cap), collects Hacker News, Reddit and issue reactions with promo waves kept apart, and writes `research/evidence-brief.md` and `research/claim-ledger.json` (each claim `seen_running`, `stated_by_docs` or `said_by_others`). Then read the source and fill in the mechanism and supported wording. If it could not run, script from the docs and state nothing unconfirmed as fact. Method, outcomes and the sandbox's limits: `references/repo-research.md`.

## Reference

Read `references/angle-scorecard.md` when comparing candidate angles. Read `references/repo-research.md` for a repo-series episode.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `angle_approved` when the creator approves the angle (add `--sid-said` with his words): `python3 -m tools.pipeline.phase advance <VID-project> --to angle_approved --by research-video-angle`
