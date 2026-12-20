# Repo-episode mode (Open Source You Should Know)

The script mode for the daily repo series (`series.id: trending-repos`, hub
`<ledgers>/series/trending-repos.md`, issue #69). One open-source GitHub repo per Short, drafted
by the agent in the creator's voice from the research brief, with no take step. The approved shape is the Yogurt pilot, locked v4
(`<projects>/VID-YYYY-MM-example/script.md`; the creator: "Yes, this is much better. I like this better.", then
"yes allroved" to the flow rework, then the follow close on 2026-11-24). Read that script before drafting; never copy its
lines.

The packet carries `script_mode: "repo-episode"`. That one field is how a routine or another agent calls the mode, and it
is what turns on the validator's `repo_*` checks. Every other Short is unaffected. Start from
`assets/repo-episode.template.json`.

## What this mode changes

- **No take step.** The agreed exception (hub, "the creator's corrections"): the creator, 2026-11-23, "why do u need my take just my take
  isnt always needed". Put that quote in `sid_take.skipped_reason` and fill `sid_take.evidence_check` (where the brief
  backs the spine and where it stops). Never hold the draft for a take. If the creator volunteers one, use it.
- **Input is the research brief**, not an angle card from the creator: `repo.brief` names it (the series research step, #68). Only
  what the brief tags as read in code, stated by docs, said by others or from the API goes in a line. "Could not run"
  means nothing said about speed, quality or behaviour beyond the docs. Never write a first-person test ("I tried it")
  unless the creator ran it.
- **No hook trial reels** in this series (hub, "The day"): `variants.enabled` stays false.
- **Three hook options still**, as in step 4, recommended one first. Approvals stay as on any Short until the series
  graduates (hub, "Approvals"); the mode drafts, it never approves or locks.

## The nine-part checklist (cover all of it, as one story)

From "The script shape the creator liked" in the hub. A checklist of what to cover, not the order of nine blocks. Map each part to
its beat ids in `repo_checklist` (a beat can serve two parts; a part can span beats):

| Key | Part |
|---|---|
| `hook` | A plain, true claim that sets the paid or usual way against this repo. No kill-shot ("X is dead"). |
| `problem` | What the usual tools do, naming products only where their own pages source it. |
| `who_for` | Two or three concrete situations. |
| `what_you_get` | What it is, free or not, platforms, which apps it works with, what comes out. |
| `what_you_need` | What you need to run it. |
| `how_it_works` | In plain words, as proof of the hook's claim; "the code is public, so anyone can check"; other caveats on screen. |
| `what_people_say` | Where it took off and one or two real people who used it (claims with `evidence: said_by_others` from the research ledger, or `said_by_others: true`). Not launch promo waves. |
| `honest_limit` | One honest limit, said once: exactly one `caveat` beat. Every other caveat goes on screen. |
| `close` | Who should get it, the keyword line inside the DM promise, then the follow ask. |

Write `argument` first: the whole story as one plain paragraph where each sentence answers "so what?" for the one before
(rule 30). Then cut it into beats. Each line hands into the next; no beat starts cold (the pilot's cold "It launched on
Hacker News" and stand-alone requirements line were the "lines don't connect" note, 2026-11-23). Answer "why would I use
this?" (problem, who it's for, what they get) before how it works.

## Pitch what the repo is for, not its name

Before the hook, write one line: what a person uses this for, from the README's stated goal and its usage examples. The
hook, the problem beat, the worked example, the keyword and the close all sell that use. A name or a GitHub description
can point at the wrong half: `ste80-humanizer` was scripted as "AI writing gives itself away", while its README says "The
goal is text that people read easily" (the creator, 2026-12-15: "i dont think the purspose of this skill is for humanizing the
wriitng i think this skill is used to have AI be able to eplin thinsg more clearly"). The editorial reviewer checks this
line against the README first.

## The close (exact shape)

From the pilot after Yogurt v04 (the creator, 2026-11-24: "just comment the word private and i will send it straight to your dms
i think we should end it that way, not have the word as the ending, and some context and how they should follow for more
such repos"):

1. Who should get it ("But if you want ..., it's worth a try.").
2. What they get: the link ("Want the link?").
3. The keyword inside the DM promise, in `cta.resource_ask`: "Just comment the word PRIVATE, and I'll send it straight to
   your DMs."
4. The last sentence is the follow ask for more repos, in `cta.text` with `cta.type: follow`: "And follow for more
   open-source repos like this."

**Worn out (the creator, 2026-12-14, on three episodes in a row: "the ending is very weak", "the ending again is weak like the last
sentence and the frame, we look awkward"; Yogurt got the same note).** The four parts stay, but not these stock sentences.
Open the close on what the viewer does next, tied back to the hook, instead of "it's worth a try". Replacement wording for
the follow line waits on the creator's pick; don't reuse "And follow for more open-source repos like this." without his OK. The last
frame is never the twin with raised hands beside a half-empty screen.

The keyword is performed, not read: its own beat of space before it, said with energy, and the on-screen ask lands on it
(`cta.on_screen_text`, e.g. "Comment PRIVATE → repo link in your DMs"). `cta.resource` is the repo's own page,
`https://github.com/<owner>/<repo>`, nothing else (the DM template sends only that link).

## Keyword

A common English word the cloned voice says correctly, three or more letters, that fits the repo's pitch (Yogurt:
PRIVATE). Not the repo's name by default (the creator, 2026-11-24: "selecting a unique word poses the problem that that word may
not be in the training data... we don't say it correctly"); his OK for a name goes in `cta.keyword_name_ok`. One line on
why it fits in `cta.keyword_why`. Check the word in the read before building on it, and check it against live offers with
`python3 -m tools.posting.shared.dm_offer check <dm-offer.md> --existing-offers <offers.json>` at the DM step (never
reused while an older offer is live).

## Never

- A spoken series ad: no series name, "part N of", "this series" or "follow for the rest" (`series.spoken: false`; the
  name sits on the cover, title and caption).
- Defining "repo" or "stars".
- A stack of hedges ("to be fair", "that said") outside the one limit beat, or a close that walks back the hook.
- A kill-shot hook at a named product (hook correction, 2026-11-23).
- A word cap. Length follows the explanation: about 70 to 100 s (the pilot ran about 107 s). Set `narration_wps` to the
  voice's natural rate (story-lively about 2.9) and `target_seconds` to the script.

## Validator codes (mode on)

Fail: `repo_series_id`, `repo_series_spoken`, `repo_take_reason_missing`, `repo_hook_variants_on`,
`repo_argument_missing`, `repo_link_not_github`, `repo_link_mismatch`, `repo_brief_missing`, `repo_keyword_missing`,
`repo_keyword_not_word`, `repo_keyword_is_repo_name`, `repo_close_not_follow`, `repo_follow_not_repos`,
`repo_resource_ask_missing`, `repo_resource_ask_not_in_close`, `repo_ends_on_keyword`, `repo_keyword_not_in_dm_promise`,
`repo_close_link_unsaid`, `repo_on_screen_ask`, `repo_kill_shot_hook`, `repo_defines_term`, `repo_invented_test`,
`repo_checklist_incomplete`, `repo_limit_count`, `repo_people_say_unsourced`.
Warn: `repo_keyword_why_missing`, `repo_kill_shot_option`, `repo_beat_off_checklist`, `repo_hedge_stack`,
`repo_short_on_explanation`, `repo_long`; `repo_mode_unset` on an unlocked `trending-repos` packet without the mode.
In this mode `close_stage_mismatch` is not raised (the close is fixed by the creator).

`--mode repo-episode` makes the CLI fail (`mode_mismatch`) on a packet without the mode, so a routine can't validate the
wrong thing. The validator checks shape, not sense: the plain read (step 7b), the read-along (7c) and an independent
`editorial-reviewer` pass on flow still happen before the creator sees the script.

## Proof

Practice brief, packet and script: `studio-plugin/evals/repo-episode-script/` (chidiwilliams/buzz; never a live video).
`python3 -m tools.writing.scripts.validate_short_script --self-test` runs the pass and fail cases on it;
`python3 -m tools.testing.repo_episode_script.run_fixture` also checks that the approved Yogurt packet passes the mode and
that the drafts the creator rejected fail it (read-only).
