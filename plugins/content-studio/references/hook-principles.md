---
type: reference
description: How the creator's hooks are chosen and written, for Shorts, Reels, long-form cold opens and written posts (section 10). Themes, the curiosity and identification test, stage fit, variants and adapting outliers, each with its evidence. Read by write-short-script, write-video-script, plan-content-month and the post-format guides.
updated: 2026-10-18
---

# Hook principles

A hook is the first spoken sentence (plus any on-screen text over it). Its job is to make the right person keep watching. This file holds the reasons and the evidence. The binding, checkable rules live in `skills/write-short-script/references/short-form-rules.md` (rules 1-6 and 33-35) and are enforced by `tools.writing.scripts.validate_short_script`. The live examples and numbers live in the hook bank: `python3 -m tools.writing.scripts.hook_bank patterns` and the "Hook catalog by theme" section of `<banks>/hook-bank/catalog.md`.

## Evidence

| Tag | Source | What it is |
|---|---|---|
| **PA** | `<banks>/research/youtube-channels/shorts-pattern-analysis.md` §2 | 59 YouTube Shorts from four AI creators, each scored against its channel's median |
| **SAVES** | the same file, §10 | 50 reels the creator saved on Instagram |
| **MJ** | `<banks>/research/creator-studies/2026-10-mate-jimenez/` (reel DdcupBeMxFL; 55 of his 186 reels, transcribed locally) | Mateo Jiménez's method and his reel hooks against his median of about 8,000 views. 40 of the 55 were picked for being his top reels, so these numbers describe his hits, not a fair sample |
| **CREATOR** | VOICE.md, shorts-profile.md, the creator's words in the rules file | The creator's own decisions. They win over everything above |
| **PW** | `<banks>/research/creator-studies/2026-10-post-writing/analysis.md` | Written posts (2026-10-18): about 2,200 X items (posts, long posts, threads, Articles) from 23 accounts, 1,660-1,865 LinkedIn posts from 10 writers (two passes), 266 Instagram carousels, plus the creator's own posts, each scored against its account's median. Used in section 10 |

## 1. Lead with the payoff that already exists

Open on the result, the thing that happened, or the outcome the viewer gets: a number, a working build, a command. Don't open on a promise or a process.
- **PA:** the two biggest outliers open on something that already works on screen. List hooks never reached 2x.
- **MJ:** 70% of his top hooks carry a number, against 47% of his weaker ones. His dependable tier opens on a concrete outcome, such as a volume of reels in a time or a month of content in minutes.
- **CREATOR:** result first, in the first 3 s.
- **CREATOR:** start from his phrasing. His own rewrite of the Haiku hook ("...now available at a fraction of the cost. What does this speak about, and why is this happening?") beat three model options and shipped almost word for word (2026-10-13). Build at least one option from his take answers (`sid_take`), then tighten it.

## 2. Pick a theme on purpose

Every hook is one of five themes (MJ, reel DdcupBeMxFL). Choose the theme from what the piece has to offer, not from habit.

| Theme | What the hook does | The creator example shape | Evidence |
|---|---|---|---|
| **result** | Opens on an outcome, number or proof | "I gave Claude my email for a week. Here's what it did." | MJ: most common (27 of 55), median 3.4x. PA: i-built 1.42x |
| **problem** | Names a pain the viewer has, in their words | "Your agent forgot everything again? It never saved it." | MJ: 9 hooks, 7 at 2x or more, median 5.8x |
| **belief** | Challenges a belief or myth head-on | "The model isn't learning about you. The app is." | MJ: 12, median 2.1x; his biggest reel was a "your problem isn't X, it's Y" reframe. VOICE fingerprint 3 |
| **trend** | Something just shipped or changed | "Anthropic just made Haiku cost a tenth of Opus." | PA: news-break is the workhorse (16, 1.29x) but only spikes when the news has stakes. MJ: 4, all at 2x or more |
| **question** | Voices the viewer's own practical question | "Should you give an agent your email?" | PA: weak in YouTube Shorts. SAVES: 4 of the 12 most-played saved reels open on a question. Use it only when it is the viewer's own question |

Vary themes across the three hook options and across a month. A month that is all trend is all reach and no trust.

## 3. The two tests every hook must pass

**Curiosity.** Something stays open after the first line: a number that needs explaining, a contradiction, stakes, a result whose "how" is the rest of the video. If the first line answers everything, viewers leave.

**Identification.** The right person sees within a second that this is for them, without being named. Name their situation or their problem, or use their words (audience-profile.md: problems, beliefs, desires, objections).
- Don't call the audience out ("If you're a developer..."). PA: callouts sit at about 0.4x, and the creator's rule 4 bans them.
- MJ: a specific hook brings fewer views but the right viewers. He trades reach for qualified followers on purpose.

For each hook option, write one line saying how it passes each test (packet fields `curiosity` and `identification`).

## 4. Fit the hook to the funnel stage

| Stage | Job | Best themes | Close it pairs with |
|---|---|---|---|
| **TOFU** (top of funnel, reach) | Strangers stop and follow | trend, result, belief | comment question or follow |
| **MOFU** (middle, trust) | Viewers learn how the creator thinks and works | problem, belief, result from his own setup | the long video |
| **BOFU** (bottom, convert) | Viewers take the step the creator offers | result (his proof), problem plus the fix | the real resource (comment-resource), nothing else |

Source: MJ (60-70% TOFU, 20-30% MOFU, 10-20% BOFU, rebalanced weekly) and `design-systems/<brand>/audience-profile.md` for the creator's version.

## 5. Short, clear, then stop

- 12 words or fewer, never over 15. The key noun lands by about 3 s (PA; rule 2).
- MJ: his winners aren't faster (about 7 s either way); they are clearer about the payoff. Clarity beats speed. Don't cram words to hit 3 s; cut words instead.
- No greeting, no "So", no throat-clearing (rule 4). No hype word unless the creator tested it and the proof is on screen (rule 5).

## 6. Opinion and personal hooks make the spikes; systems make the floor

MJ: his "here's the system" reels give a steady 2-20x, and the rare 40-80x spikes come from a blunt reframe, a personal confession or a direct command. For the creator, that means tested opinions and his own story are where breakouts come from. That is VOICE fingerprint 3 (correct a common belief) and fingerprint 4 (his own life as the example). His humor and joke lines stay his to add.

Interview and vlog cold opens with no promise did worst in MJ (6 such reels, none at 2x). Don't open a Short on a clip that doesn't state its payoff.

## 7. Hook variants: one body, three openings (opt-in)

MJ records 5-10 hooks for one body, cuts each in two edit styles, tests them as Instagram Trial Reels (shown to non-followers), and moves the winner to the main feed after a week. He posts variants a day apart because near-duplicate posts back to back get throttled.

For the creator this is opt-in per Short (CREATOR 2026-10-18), and on by default for series Shorts (CREATOR 2026-11-17), with the test run automatically: each hook an auto Trial Reel a day apart, compared at the same age by `tools.analytics.checkpoints.trial_hooks`, the winner sent to the other platforms. Our clone voice and twin make an extra opening a few seconds of render rather than a re-shoot.
- Write three variants with different themes.
- Change the opening line or two, not the body.
- Keep each close in length to the original so the cut holds.
- Log each variant in the hook bank, then record its 7-day result.

Rules 34 and `variant_*` checks.

## 8. Adapting an outlier

Start from a video that beat its channel's usual, ideally from a small account, since big accounts go viral on who they are (MJ). Write down why it worked: the topic, the hook theme and the structure. Then write an original script for the creator's audience with the creator's own proof.
- Never reuse the creator's line, bit or story order (PA preamble; short-form-rules).
- In adapt mode the validator fails any 6-word run shared with the source transcript.

## 9. Learn from our own results

After the 7-day and 28-day checks, `measure-video-performance` writes 3-second hold and retention back to the hook bank. Once our own hooks have results, they outrank every outside number here. Read `python3 -m tools.writing.scripts.hook_bank patterns` (by type, tag, theme and stage) before writing hooks, and record in `hook_sources` what you leaned on.

## 10. Written hooks

A written hook is the first line of a post plus whatever the platform shows before it folds. Sections 1-6 still hold; this section says how they change in text. Per-format rules and examples live in `studio-plugin/references/post-formats/` (one guide per format). Evidence tag **PW** with its section numbers.

**The visible preview, per platform.**

| Format | What the reader sees before tapping | The rule | Evidence |
|---|---|---|---|
| X post (280 or fewer) | the whole post | line 1 is the claim; there is nothing to fold | PW §1 |
| X long post | about 4 lines, then "Show more" | line 1 is its own paragraph (96-98% of all long posts), short (top median 77 characters), the result or event, not a definition | PW §2; the creator's definition opener 0.6x |
| X thread | post 1 | post 1 is a complete post; readers stop there (post 2 gets 15% of the head's views) | PW §3 |
| X Article | the title and about 170 characters | the title is a claim, a build report or a "how to"; the first paragraph names the reader's frustration | PW §4 |
| LinkedIn | about 140 characters, then "see more" | first line under 140, a line break inside the 140, a complete sentence | PW §5 (80% / 76-77% / 86-87% of top posts) |
| Instagram caption | about 125 characters, then "more" | a short first line (top median 52 characters) that fits the hook in 125 | PW §6 (94% of top carousels against 83%) |

**What carries a written hook is the content, not the format.** On X, length, line breaks, a number in line 1, emoji, links and media barely separate top posts from typical ones; stakes do (a result, a risk to the reader, a surprising number, a personal moment, a flat claim). Don't tune formatting to fix a weak line; change what the line says. *PW "Across all formats" 1.*

**The five themes in text.**

| Theme | In written posts | Evidence |
|---|---|---|
| **result** | the strongest theme overall; X posts, long posts, Article build reports | PW map: petergyang $800 a year 114x; the creator's Haiku post 1.8x |
| **problem** | wins when the risk lands on the reader; Article openings | PW map: karpathy supply-chain attack 47x; Allie Miller on layoffs 12x |
| **belief** | short X posts and Article titles | PW map: simonw 8.7x; the creator's harness reframe 1.5x |
| **trend** | the floor, not the spike, unless it has stakes or a number | PW map: deedydas Airtable 2.7x ARR 9.2x against 1.0x launch relays |
| **question** | weakest in text: 3% of top X first lines (7% typical), 2% on LinkedIn (4%), and no comment lift as a close | PW "Across all formats" 4 |

Personal and opinion posts make the spikes in text too (section 6): the outliers in every account are a first-hand result, a confession or a blunt take. *PW "Across all formats" 5.*

**The two tests in text.**
- **Curiosity:** state the "what" in line 1 and hold the "how" for the body or the list. The top long posts and threads do this. *PW map.*
- **Identification:** name the reader's situation in their words (laid off over AI, re-explaining yourself to every chat, a laptop a parent can't set up). Never call the audience out ("If you're a PM..."); no top post in either sample opens that way, and section 3 already bans it. *PW map, audience-profile.md.*

**Repeats lose.** A hook reposted with small rewording scores below the first: "isn't learning anything about you" went out at least 5 times across formats and the repeats scored 0.5-0.7x on X. Every post gets its own first line. *PW "Where the creator already wins".*

**Closes in text.** A written post ends on its point or on one comment question readers can answer from their own week; never a follow line ("follow for more" sits in 4 of the creator's 5 weakest LinkedIn posts). Shorts keep their one-line comment question or follow ask (`write-short-script`). *Post-formats README rule 9 and stage table.*

**For each written hook option**, write the same two lines as for a Short (how it passes curiosity, how it passes identification), plus the preview check for its platform.

