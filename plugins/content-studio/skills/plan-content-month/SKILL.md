---
name: plan-content-month
description: >-
  Plan content for a month (or the next 4 weeks) as one balanced campaign: every slot gets a date, platform,
  format, audience pillar, funnel stage (TOFU reach, MOFU trust, BOFU convert), hook theme and closing ask, drawn from
  the idea bank and balanced to the target mix, then checked, shown to the creator and recorded in the content calendar
  only after approval. Also runs the weekly rebalance, and at script lock drafts a long video's content tree (Shorts,
  posts and carousels per act, as provisional slots). Use when asked for a content plan, monthly or weekly plan,
  TOFU/MOFU/BOFU balance, post-review rebalance, or spin-offs from a long video. Do not use for topic research
  (research-short-topics, research-creator-content), scripts (write-short-script, write-video-script), social copy
  (social-derivatives), calendar metric refreshes (track-content-calendar), or posting (publish-video).
---

# Plan Content Month

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

A month plan is a draft until the creator approves it. It turns the ideas the creator already marked "make" into a month where every piece has a job: reach strangers (TOFU), build trust (MOFU), or convert with a real resource (BOFU). The method comes from the Mateo Jiménez study (`<banks>/research/creator-studies/2026-10-mate-jimenez/analysis.md`); the target mix and pillars come from the creator's audience profile.

## Read first

1. `<brand>/audience-profile.md`: avatar, the four pillars, the funnel stages and the target mix. While `status: draft`, tell the creator the plan leans on a draft profile.
2. `studio-plugin/references/hook-principles.md`: hook themes and stage fit, so each slot's hook theme suits its stage.
3. `<brand>/shorts-profile.md` and `VOICE.md`: what the creator wants in Shorts and posts.
4. The latest weekly review in `<banks>/performance-reviews/` (from `tools.analytics.weekly_review`): what beat its usual, leads per post, and any Short proposed for long-form.

## Workflow

1. **Brief.** `python3 -m tools.planning.calendar.month_plan brief --month YYYY-MM [--slots N] [--limit 40]` (`--limit`: how many open ideas it lists, default 40). It returns the open ideas (the creator's picks first) with their pillar and stage, what is already in the calendar that month, the hook themes that beat their usual elsewhere, the latest review and the stage targets for N pieces. N defaults to last month's piece count (at least 8). Ask the creator for N only if he has said he wants more or less volume.
2. **Classify what's missing.** An idea with no pillar or stage gets one, agent-side, with the reason: `python3 -m tools.research.ideas.idea_bank classify <idea> --pillar N --stage tofu|mofu|bofu --evidence "why"`. This is never the creator's decision; he can change it. `brief` and `check` read the idea bank's history directly, so a newly added or classified idea counts at once.
3. **Draft the plan** as `plan.json` in the scratchpad (schema in the script's docstring), one slot per platform post:
   - Fill to the target mix, counting each piece once even when it posts on several platforms. Launch and broad "does it matter" pieces are usually TOFU. The creator's setup walkthroughs, tested opinions and long videos are MOFU. BOFU needs a real resource or offer, and there is none until the creator decides one, so plan that share as MOFU and say so.
   - Use every pillar at least once. Prefer the creator's "make" ideas by demand. Put any Short the weekly review proposed for long-form (3x or more its usual) into a MOFU long-form slot as a candidate, never as made.
   - Give each slot a hook theme that suits its stage (hook-principles.md) and vary themes across the month.
   - Give each slot an ask that fits its stage: TOFU a comment question or follow, MOFU the long video, BOFU the resource.
   - Mark `variants: true` only on Shorts the creator has turned hook variants on for.
   - Respect the house rules: no third Short on one topic inside a week (`write-short-script/references/short-form-rules.md` rule 29; cut-downs and trial reels count as Shorts), Shorts sized to the material, one master with music for every platform.
   - Write one line of `why` per slot.
   - Leave room for same-day launch Shorts: keep about one TOFU slot a week flexible ("launch slot") rather than inventing a launch.
4. **Check.** `python3 -m tools.planning.calendar.month_plan check plan.json`. Fix every failure. Show warnings to the creator with the slot.
5. **Show the creator.** `python3 -m tools.planning.calendar.month_plan render plan.json` writes `<banks>/content-calendar/plans/YYYY-MM-plan.md`. Summarise in chat: pieces per stage and pillar, the long videos, the launch slots, and anything leaning on the draft profile. Changes he asks for go back to step 3.
6. **Record on his yes.** First set the plan's `status: approved` and `approved: {sid_said: "his exact words", at: <iso time>}`, and re-render (the idea bank and `python3 -m tools.writing.posts.standalone_post new --slot` accept only a slot in an approved plan). Then `python3 -m tools.planning.calendar.month_plan record plan.json --sid-said "his exact words" [--only S1 S4]` and `python3 -m tools.planning.calendar.content_calendar catalog`. `record` skips and lists slots already in the calendar, so re-running it is safe; it passes each slot's piece, idea, plan slot, points_to, resource and why, so `sync` fills the slot when its post is made. Each piece then goes through its own skill: `write-short-script` or `write-video-script`, `social-derivatives`, and `publish-video`, which posts only on his send it.

## Content types and weekly targets

Every slot is one of these types, the shared vocabulary in `tools.planning.calendar.content_types` (`tools.planning.calendar.month_plan` OWNERS names the skill that makes it; a carousel or quote card with a `video` is cut from that video, so `social-derivatives` makes it): `long-form`, `short`, `cutdown-short`, `x-post`, `x-long-post`, `x-thread`, `x-article` (creator has X Premium), `linkedin-post`, `carousel`, `quote-card`, `ig-story`, `yt-community-post`, `trial-reel`. Old plans' `post`, `thread` and `clip` are read as the nearest type, by platform; history is never rewritten.

- **Weekly targets** per type live in `<banks>/content-calendar/targets.json` (`per_week`). Until the creator confirms them they are `status: proposed`; set `status: set` and his words in `creator_said` (or legacy `sid_said`) when he does. `check` warns where a plan is short or over a target, and the calendar catalog shows "Content types by week" against them.
- **Stories and Posts-tab posts are planned by day**, not written ahead: an `ig-story` or `yt-community-post` slot names its day and `points_to` (that day's Short or post). `social-story` builds the frames from what actually went out.
- **Two levels:** the plan sets the mix and counts per type; the writing skill can upgrade a piece's form when the idea fits better (a LinkedIn idea that is really a saveable carousel) and proposes spin-offs ("What this piece can feed"), which the creator picks in the weekly batch and this skill turns into slots.

## Content tree (a long video's spin-offs)

A long video's Shorts, posts and carousels are planned when its script locks, not after the cut, so the calendar shows
them early. One video usually yields 20 to 30 pieces.

1. **At script lock** (or earlier for a review draft): set the manifest's `strategy: {pillar, stage, reason}` if it is
   missing (agent-side, with the reason; the creator can change it), then
   `python3 -m tools.planning.calendar.month_plan tree VID-... [--launch YYYY-MM-DD] [--carousel-act SLUG=N|all]`.
   - It reads the `##` acts of `script.md` (or `script-working-draft.md` before lock; credits and notes sections are not acts).
   - Per act it drafts one Short on every Short platform (one master), one X post and one LinkedIn post (TOFU).
   - It adds a carousel per built carousel in `publish/social/carousels/` (matched to an act by its words, or set with
     `--carousel-act`), else one per act (MOFU), plus an X Article and the long video (MOFU). Tree carousels target
     Instagram and LinkedIn via the configured transport (as `write-social-posts`); X and TikTok copies go via direct client or manual upload.
   - Every slot is `provisional`, with the video's pillar, its stage, a hook theme fitted to the stage, an ask and a
     `piece` key. Without `--launch` the dates are days after launch (L+n).
   - It writes `<project>/publish/content-tree.json` and `content-tree.md`, including what is already drafted in
     `social-package.md`. Show the creator the `.md`.
2. **On his yes**, rebuild with `--launch` and `python3 -m tools.planning.calendar.month_plan record <project>/publish/content-tree.json --sid-said "..."
   [--only <piece> ...]`. The slots enter the calendar as provisional, and `sync` links each one to its project item
   as the drafts appear (`fills`).
3. **After the cut**, `find-short-moments` ranks the real moments and the creator picks. Then run
   `python3 -m tools.planning.calendar.month_plan slate VID-... --ranks 1 3 5 --sid-said "his picks" [--title 3="..."] [--master exports/master/<file>.mp4] [--firm]`.
   - `--master` names the final 16:9 master the moment spans are on; without it the newest
     `exports/master/*publish-master--16x9*.mp4` is used.
   - It writes his picks into `moments.json` (`picks`) and builds `publish/derivatives/shorts/slate.json` for
     `tools.packaging.cutdowns.build_short_slate`. It refuses to replace an existing slate without `--force`.
   - Hooks hold only the moment's opening line; `write-short-script` adds the other two.
   - `--firm` firms the video's provisional Short-family slots (short, cutdown-short, trial-reel; read from the calendar's own state) piece by piece in date order with his words, and lists any left over for him
     to keep or drop (`python3 -m tools.planning.calendar.content_calendar firm <slot> --drop`).
   - The pre-lock social drafts become `packaging.social` draft entries only after the script locks and each line is
     re-checked. A keep decision ("keep all of them") is not posting approval.

## Sunday rebalance

Each Sunday after `tools.analytics.weekly_review`:
- Compare the month so far with the target mix in the calendar catalog's "Funnel mix by month" table.
- Short on traffic (views or follows below usual): move one or two of next week's MOFU slots to TOFU.
- Getting views but few comments, follows or saves: move toward MOFU, and toward BOFU once a resource exists.
- Propose the swap to the creator with the numbers; change recorded slots only with his words (`python3 -m tools.planning.calendar.content_calendar plan` for a new slot; tell him which old slot to drop).

## Boundaries

- A plan is a proposal. Nothing enters the calendar without the creator's exact words, and nothing is posted or scheduled on a platform here.
- Never invent a launch, a result or a resource to fill a slot.
- `classify` events are agent-side and carry their evidence. Never record them as his decision.
- Don't change the Studio page's layout; its data refresh is `track-content-calendar`'s job.

## Resources

- `tools.planning.calendar.month_plan`: `brief`, `check`, `render`, `record`, `tree`, `slate`, `--self-test`.
- `python3 -m tools.planning.calendar.content_calendar firm`: the creator's call on a provisional slot.
- `python3 -m tools.planning.calendar.content_calendar plan --pillar --stage --piece --idea --points-to --resource --why --plan-slot`: the calendar write it calls.
- `python3 -m tools.research.ideas.idea_bank classify`: pillar and stage on an idea.
