# Short topic scoring

`tools.research.ideas.score_topics` ranks candidates. The weights are a **first guess** from the corpus analysis (`<banks>/research/youtube-channels/shorts-pattern-analysis.md`, sections 6, 9 and 10). They are not fitted to any outcome. When the creator's own Shorts have 7-day results, compare rank against performance and revise the `WEIGHTS` table in the script and this page together, with the date and reason below.

## Factors (max 100 before penalties)

| Factor | Points | Evidence |
|---|---|---|
| First-person proof | tried 30, can try within an hour 22, needs longer setup 8, none 0 | Biggest top vs bottom gap: 3.15 vs 0.25 first-person words per 100 (section 6.4, rule 10) |
| Result showable in the first 3 s | shown 20, told 10, none 0 | Six of eight tops open on a finished result (6.1, rules 2 and 3) |
| Viewer stakes | free, open-source or price fact 15; time, money or risk 10; none 0 | Meaningful numbers beat benchmark recitals (6.2, rule 11); free or price in the first 15 s in 28% of saves (rule 16) |
| Footage for the demo lane | demo possible 10 (official footage, or the creator's own screen because he tried it); story lane only 5 | Six of eight tops are high-visual; half-and-half never reached 2x (6.5, rule 12) |
| The creator's taste | tool reveal 15, build log 15, tutorial 12, concept explainer 9, opinion or story 7, news only 4, other 5 | 32 of 50 saves are things he can use later; plain news is rare (section 10) |
| Freshness | 24 h 10, 72 h 7, 7 days 4, older 2, unknown 3 | Same-day launch Shorts are a core format (design doc) |

## Penalties and exclusions

- The creator already has 2 Shorts on the topic this week: minus 10. Three: excluded (rule 15, a hypothesis from Varun's emulation run).
- Three or more watched creators posted it this week: minus 5.
- Sponsored or course-promo topic: excluded (0 of 14 reached 2x).

## Suggestions, not scores

- Lane: `demo` when official footage exists or the creator can record his own screen; else `story`.
- Format: `launch` for a launch under 72 h old; `opinion` for an opinion taste fit; `story` in the story lane; else `demo`.
- Launch fast track: a launch under 24 h old.
- Flags: no official source on a launch (verify who shipped what), untested claims need spoken credit, ask the creator whether he will try it.

## Tie-break

Equal scores sort by candidate id, so the same input always gives the same order.

## Change log

- 2026-10-12: first guess, built with the skill. No outcome data yet.
