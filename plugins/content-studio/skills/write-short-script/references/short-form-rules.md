# Short-form rules for the creator's Shorts

Binding rules for `write-short-script`. Each rule names its evidence. Sources:

- **PA**: `<banks>/research/youtube-channels/shorts-pattern-analysis.md` (59 Shorts, four AI creators, analyzed 2026-10-12). Section and rule numbers refer to that file. Per-Short rows are in `shorts/corpus-index.csv`.
- **VOICE**: `<brand>/VOICE.md`, including the Shorts row updated 2026-10-12.
- **CREATOR**: the creator's decisions of 2026-10-12, recorded in `<projects>/PROJ-YYYY-MM-channel-system/shorts-system-design.md`.

Where the corpus and VOICE disagreed, the creator's decisions settled it; the resolution is noted on each rule. The corpus is structure evidence only. Never reuse a creator's line, story order or distinctive bit.

The `Check` column names the validator code in `tools.writing.scripts.validate_short_script`. "the creator" means a judgment only he can make.

## Opening

| # | Rule | Evidence | Check |
|---|---|---|---|
| 1 | Result first. The strongest line, or the thing that happened, lands in the first 3 s. Any relatable setup comes after it. | CREATOR; VOICE Shorts row; PA §9 r2-3 (hook ends median 5.1 s; 6 of 8 tops open on a result) | `hook_result_unclear` (warn) |
| 2 | Hook sentence 12 words or fewer, never over 15. | PA §2 (median 18 words, but the surprising noun must arrive by 3 s; at 3.4 words/s that is about 10 words) | `hook_long`, `hook_too_long` |
| 3 | Open on a result that exists, not a promise. A list or step count is never the whole hook. | PA §2 (list hooks never reached 2x), §9 r3 | `hook_list_promise` |
| 4 | No audience callouts ("If you're a...", "I don't know who needs to hear this"), no greetings, no "So" as the first word. "So" stays fine everywhere else. | PA §2 (callouts all <= 0.54x), §4 ("So" first: 0 tops, 2 bottoms); VOICE never list | `hook_banned_opener_*` |
| 5 | A hype word in the hook ("insane") only when the creator has tested the thing and the proof is on screen within 2 s. | PA anti-patterns; VOICE fingerprint 6 | `hook_hype_untested` (warn) |
| 6 | Write three hook options of different types; the creator picks or writes his own. | CREATOR (collaborate first); PA §2 taxonomy | `hook_options_not_three` |
| 33 | Give every hook option a theme (problem, belief, question, result, trend) and say in one line what makes it pass the curiosity test (why keep watching) and the identification test (why the avatar sees it's for them). Use at least two different themes across the three options. | Mateo Jiménez reel DdcupBeMxFL (5 themes, curiosity + identification); `studio-plugin/references/hook-principles.md` | `hook_theme_missing`, `hook_curiosity_missing`, `hook_identification_missing`, `hook_options_same_theme` (warn); `schema_bad_hook_theme` |
| 38 | Write hook options from the creator's own phrasing first: his `sid_take` answers and any line he has said about the topic are the raw material, then tighten for the first 3 s. At least one option stays close to his words. | CREATOR 2026-10-13: his rewrite "The intelligence from Anthropic's first flagship model from May is now available at a fraction of the cost... why is this happening?" became the final hook almost word for word | The creator |
| 34 | Hook variants when the creator turns them on for the Short, and by default on series Shorts (CREATOR 2026-11-17): one to three alternative hook-beat texts on one locked body (two to four hooks in the test), each different enough to test, close in length to the original. | CREATOR 2026-10-18 ("Yes, opt-in per Short"); Mateo Jiménez study (one body, many hooks, Trial Reels) | `variants_count`, `variant_too_similar`, `variant_hook_too_long`, `variant_banned_opener`, `variant_length_drift` |

## Length and pacing

| # | Rule | Evidence | Check |
|---|---|---|---|
| 7 | Words = 3.4 x target seconds, +/-10%, as a guide. Over budget: raise `target_seconds` to fit the explanation; never cut or split a line to meet it, and never speed up delivery (CREATOR 2026-11-13 "time never justifies cuts", 2026-11-14 "it can be longer"). | PA §4, §9 r5 (above 3.7 words/s median 0.71x) | `word_budget`, `beat_overpacked` (warn) |
| 8 | 60 to 100 s is fine when every 20 s past 60 adds a new reveal. Explainers take the length a full explanation needs: never cut a step or end abruptly to hit a time (the creator, 2026-11-13). Past 3:00 needs his OK recorded in the packet's `length_waiver` (it can't post as a YouTube Short; the creator, 2026-11-15: "the leangyh is fine"). | PA §4, §9 r6 | The creator |
| 9 | Average sentence 10 to 16 words; one over 25 is a warning to read aloud, never a reason to break it into fragments. Not punchy: sentences connect and explain, and a script runs as long as the explanation and the story need (2026-11-14). | PA §4 (top median 10), §9 r7 | `sentence_avg_high`, `sentence_too_long` (warn) |

## Body

| # | Rule | Evidence | Check |
|---|---|---|---|
| 10 | Name the mechanism by about 25%: the real term first, then plain words. Keep the term (the creator kept "harness"). | PA §3 (median 26%), §9 r9; VOICE fingerprint 2 | `mechanism_missing`, `mechanism_late` |
| 11 | Usually one turn between 35% and 55%: an objection or a "didn't we already have this". In a later series part, what earlier parts taught is the payoff, never a "here's the catch" (CREATOR 2026-11-13: "That's not a catch anymore"). | PA §3 (pivot median 43%), §9 r8; series-payoff-not-reveal | `turn_missing`, `turn_out_of_window`, `false_reveal` (warn) |
| 12 | At least one first-person proof line when the creator tried it ("I ran it on..."). Target 2+ first-person words per 100. Never invent a test. | PA §6 point 4 (top 3.15 vs bottom 0.25 per 100); VOICE stance | `first_person_proof_missing`, `first_person_low` |
| 13 | Every number carries a consequence for the viewer (time, money, a record, a risk). A benchmark alone is not a payoff. | PA §6 point 2, §9 r11 | `number_consequence_check` (warn, the creator confirms) |
| 14 | Caveat sits beside the claim it qualifies, said once, then move on. Corpus put one late caveat at about 74%; the creator chose adjacency. | CREATOR; VOICE never list (no "I need to be careful") | `caveat_not_beside_claim` |
| 15 | Escalate in demos: working result, then a harder ask, then a second reveal. | PA §3 notes, §6 point 7 | The creator |
| 30 | Tell one connected argument in the creator's order (where it's headed, why it makes sense, what it costs, what they say, his take). Write it as one plain paragraph before the beats and check each sentence answers "so why does that matter" for the one before. Don't build beats from the claim ledger or open line after line with "X says". | CREATOR 2026-10-17: "You're trying to go for the punchlines without really telling the story" (`shorts-profile.md`, Script) | The creator |
| 36 | Start from the creator's take. Before any hook, ask him the take questions (`SKILL.md` step 1b) and keep his answers word for word in `sid_take`; the one-line take is the spine the argument builds to. Research tests his take instead of replacing it: back it, and say plainly where the evidence stops. Never draft a Short from the launch facts or a model thesis alone. | CREATOR 2026-10-13 on the Haiku Short: "i dont care just about haiku's release", "say something that is actually useful and meaningful... poignant view"; every generic draft got good once his view came in (`VID-YYYY-MM-example/research/haiku-script-story.md`) | `sid_take_missing` (fails from schema_version 2), `sid_take_evidence_check_missing` (warn) |

## Claims and launches

| # | Rule | Evidence | Check |
|---|---|---|---|
| 16 | Report what was announced or shown. Every claim the creator hasn't tested is credited, on screen by default (`credited_on_screen: true`, `screen_credit: <file>`, rule 32); a spoken credit ("OpenAI says") only when the quote is the point (`quote: true`). `spoken_credit_on_fact` warns on "X says" in a line. Exception: first-party facts about the creator's own work proven by a workspace file (`verified_from`) need no spoken credit (pilot, 2026-10-12). An untested claim may instead be credited on screen by the company's own registered screenshot (`credited_on_screen: true`, `screen_credit: <file>`), which keeps sources off camera (rule 32; the creator 2026-10-18). | CREATOR; VOICE Shorts row and fingerprint 6 | `claim_unsourced`, `claim_unattributed`, `claim_attribution_not_in_text`, `claim_verified_from_missing`, `claim_screen_credit_missing` |
| 17 | `tested_by_sid` is true only when the creator said he ran it. Record where he said so. | VOICE "never fabricate"; write-video-script hard rules | `tested_claim_no_evidence` (warn) |
| 18 | When the creator has tried a launch, the Short says so in first person. | CREATOR | `launch_tried_but_no_tested_claim` |
| 19 | Never frame a product or person as a copy or a punchline. Credit what each did. | VOICE never list (E6) | The creator |
| 31 | A launch Short leads with the launch (what shipped, how good with independent proof, what you can use and what it costs, what changed), then the creator's take on what it means: a useful, meaningful view, never a recap alone. Fine print gets one caveat line at most. When the creator likes a proof, extend that proof instead of re-angling. Ask the creator for his take when the brief doesn't carry one; research to back it, and say plainly where the evidence stops. | CREATOR 2026-10-12 on the Meta Short: "What is this nonsensical contributor mode?"; the creator 2026-10-18: "launch Shorts lead with the launch, then my take on what it means" (from the Haiku Short: "i dont care just about haiku's release", "say something that is actually useful and meaningful") (`shorts-profile.md`, Script) | The creator |
| 32 | Keep sources off camera unless the quote itself is the point. How-it-works facts are said plainly with the source credited on screen (`credited_on_screen`), never "X says" each time (the creator 2026-11-13: "we dont have to mention them we can just say it as is"): credit an untested claim once, where it lands (rule 16), and keep other attribution in the claim ledger. | CREATOR 2026-10-18: "Stop mentioning this again and again" (VOICE.md Never list) | The creator |

## Close

| # | Rule | Evidence | Check |
|---|---|---|---|
| 20 | Land the thesis line (the takeaway as a claim) or a pointer to the creator's long video, then by default one short spoken ask as the very last sentence (the creator, 2026-10-13: "we should have something like that"; a loop Short, rule 39, moves the ask before the final line or on screen): a comment question tied to the thesis ("Is Meta too late? Tell me in the comments.") or follow for more like this. Offer both in `offered_options`; the creator picks one or turns it off for the video (`cta.no_ask_reason`). "Comment X for the resource" only when a real free resource exists (the creator, 2026-10-12); never as bait. No "link in bio"; the clone never says "YouTube" (put it on screen). The follow ask is for spoken Shorts only: written posts and their captions end on the point or a question, no follow line (post-formats README rule 9, hook-principles §10). | CREATOR; PA §5 (thesis 1.34x n=19; long-form plug 1.86x n=5; follow 1.44x n=4; comment a question 1.49x n=2; asks sit in the last 2 to 4 s) | `close_missing`, `cta_bad_type`, `cta_no_ask`, `cta_ask_not_last`, `cta_ask_long`, `cta_question_no_ask`, `cta_follow_not_said`, `cta_link_in_bio`, `cta_comment_no_resource` |
| 21 | Never repeat the hook as the last line. A loop Short (rule 39) is not a repeat: its last line leads into the hook on replay; one that echoes the hook only warns there. | PA §5 (loop-back 0.51x, n=4: a verbal repeat of the hook as a slogan, not a seamless loop) | `close_repeats_hook`; `loop_echoes_hook` (warn, loop Shorts) |
| 39 | **Loop Shorts (the loop-shorts experiment, the creator 2026-10-22).** On a Short picked for the experiment, the last sentence flows straight into the first on auto-replay and the last frame matches the first (same framing on the creator's face). `loop.bridge` holds the join exactly as heard (last sentence, then first) for the creator to read aloud before lock; his lines are never rewritten to make it fit. The ask is kept but never last: before the final line (`cta.placement: before-final-line`) or on screen and in the caption (`on-screen`, `cta.on_screen_text`, 8 words or fewer). No end card. Loops stay only if replays go up (`<ledgers>/experiments.json`). | CREATOR 2026-10-22 ("we want people to be stuck on our videos"); the s01-not-learning try of 2026-10-12 looped in words only, its end card broke it | `loop_bridge_missing`, `loop_bridge_mismatch`, `loop_bridge_closed` (warn), `loop_ask_last`, `loop_ask_missing`, `loop_ask_long`; the join itself: `tools/motion/runtime/seam.py` (verify_short_render.py --loop) |
| 37 | The close says plainly what it means for the viewer ("And for you, it means..."), not a prediction, a metric to watch or a slogan. Any action it suggests is one a viewer can picture doing and follows from the video's own evidence, said in everyday words; never insider shorthand for a task ("point an agent at your own site"). Read the close as someone who has never used an agent: if they can't say what they would do next, rewrite it. | CREATOR 2026-10-13: "that ending doesn't make sense to me. explain better" (the "number I'm watching is that one and a half" close); CREATOR 2026-11-11 on ai-agents-100-companies rough v1: "point an agent at your own site? thats such a dumb way to end? what does that even mean?... something that actually is clear and makes sense"; VOICE.md close rule | `close_no_viewer_takeaway` (warn) |
| 35 | The close fits the funnel stage: tofu ends on a comment question or follow, mofu points to the long video, bofu offers a real resource (rule 20) and nothing else. | `design-systems/<brand>/audience-profile.md` funnel stages; Mateo Jiménez study (activation per stage) | `close_stage_mismatch` (warn); `schema_bad_stage`, `schema_bad_pillar` |

## Lanes

| # | Rule | Evidence | Check |
|---|---|---|---|
| 22 | Declare a lane. Demo lane: at least 70% of estimated seconds on screen, graphic or B-roll (split counts half). Story lane: mostly face. Never half and half. | CREATOR; PA §6 point 5 (0 of 22 mid-visual Shorts reached 2x), §7 | `demo_lane_under_70`, `lane_half_and_half` |
| 23 | Face-only beats are the turn, the opinion, the caveat and the thesis. A deictic line ("look at this") must be on screen. | PA §7 planner rules | The creator, then `plan-short-visuals` |

## Voice

| # | Rule | Evidence | Check |
|---|---|---|---|
| 24 | No em dashes, en dashes or double hyphens in copy. | VOICE never list | `voice_dash` |
| 25 | No "stuff" when the thing has a name. No guru words (unlock, game-changer, leverage, fast-paced world), no greetings, no "100% automated" claims. | VOICE never list; PA anti-patterns | `voice_banned_term` |
| 26 | Talk to one person, connect every sentence ("so", "because", "but"), use the creator's own week as the example. A "here's the catch" only for something new to the viewer (rule 11). | VOICE fingerprint 1, 4, 5 | The creator read |
| 40 | A series close names the series and its arc: "This is part six of eight on how AI learns, from reading the internet to learning on the job. Follow for the rest." Never a bare "part N of 8". | CREATOR 2026-11-12: "part 6 of 8 of wahtt? this las line needs ot be udpated eveyrhwere" | `series_close_bare` |
| 41 | No analogy or example the creator didn't ask for or that doesn't fit; read each one cold before lock and set `analogy_ok` on the beat once he has it. Never the ones he rejected (the SAT, red ink, USB-C). | CREATOR 2026-11-12: "the SAT?? thats not a practide it doenst fit", "never the RED INK??? wat does that even mena?"; 7+ rejected analogies | `analogy_check` (warn), `rejected_example` |
| 42 | Repo episodes (`script_mode: repo-episode`, the Open Source You Should Know series) follow `repo-episode.md`: the agent drafts from the research brief with no take step, the nine-part checklist as one story, one honest limit, the keyword inside the DM promise, the follow ask last, no spoken series name, no defining "repo" or "stars", no kill-shot hook. This replaces rule 40's series close for that series. | CREATOR 2026-11-23 and 2026-11-24 (series hub `trending-repos.md`; the Yogurt pilot) | `repo_*` (see `repo-episode.md`) |
| 27 | No jokes, analogies or metaphors the creator didn't ask for. Offer them in `offered_options`; he picks. His humor is deadpan and his. | VOICE never list; memory `creator-humor-roast-style`, `script-edits-collaborate-first` | The creator |
| 28 | No sponsor or course pitch dressed as a Short. | PA §6 point 3 (0 of 14 reached 2x) | The creator |
| 29 | Don't make a third Short on the same topic inside a week (hypothesis). | PA §9 r15 | The creator |

## Skeletons

Structures with blanks, built from the corpus beat medians. Fill every blank with the creator's own material. Percentages are where the beat starts in the runtime.

### Launch / news (lane: demo when official footage exists, else story)

| Start | Intent | Visual | Blank |
|---|---|---|---|
| 0% | hook | screen | `[Company]` `[did / shipped]` `[the one concrete result a non-expert gets]`, or the creator's own result if he tried it |
| 8% | mechanism | graphic | It's called `[real term]`. `[Source]` says it `[how it works in plain words]` |
| 25% | proof | screen | `[What was shown in the demo, credited]`, then `[the creator's first-person line if tested]` |
| 40% | turn | face or split | But `[the catch, the objection, or what it doesn't do yet]` |
| 55% | stakes | screen | `[What changes for the viewer: time, money, risk]` with its number |
| 70% | caveat | split | `[What isn't verified or what the source didn't show]`, next to the claim it qualifies |
| 78% | take | face | `[the creator's take on what it means: the useful, meaningful view the recap alone doesn't give]` (rule 31) |
| 90% | close | face | `[Thesis as a claim]` or `[pointer to the creator's long video on it]`, then the ask |

### I built / demo (lane: demo)

| Start | Intent | Visual | Blank |
|---|---|---|---|
| 0% | hook | screen | I `[built / got]` `[thing]` `[doing the surprising behavior]`, shown working on frame one |
| 8% | mechanism | screen | `[Tool]` plus `[the one real term]`: `[what it does in plain words]` |
| 20% | proof | screen | `[The prompt or action]`, `[the wait]`, `[the payoff]` |
| 45% | turn | split | But `[what broke, or the harder ask]` |
| 55% | proof | screen | `[Escalation: second request and second reveal]` |
| 75% | caveat | split | `[Where the test stops]` |
| 88% | close | face | `[Thesis]` or `[long-video pointer]` |

### Opinion / contrarian (lane: story)

| Start | Intent | Visual | Blank |
|---|---|---|---|
| 0% | hook | face | `[Common belief]` isn't true anymore, or `[the less obvious risk]`, said as a result |
| 10% | mechanism | graphic | `[The term people misuse]` actually means `[plain words]` |
| 25% | proof | face or screen | `[the creator's own example from his week]` |
| 45% | turn | face | But `[the strongest fair objection, credited to who holds it]` |
| 60% | stakes | face | `[Why it matters to the viewer]` |
| 75% | caveat | face | `[What would change the creator's mind]` beside the claim it limits |
| 88% | close | face | `[Thesis]` |

### Story (lane: story)

| Start | Intent | Visual | Blank |
|---|---|---|---|
| 0% | hook | face or broll | `[Person or thing]` `[did the dramatic, specific thing]` |
| 10% | stakes | broll | `[Who, when, with names and dates]` |
| 25% | mechanism | graphic | `[How it actually happened]` |
| 45% | turn | face | And `[the part that surprises]` |
| 70% | caveat | face | `[What the story doesn't prove]` |
| 85% | close | face | `[The wider lesson as a claim]` |

### Narrative (Archive Story; lane: demo, format: story, visual_style: archive-story)

From the Hex Creatives formula (`<banks>/research/creator-studies/2026-10-hex-creatives/`), first used on the NVIDIA origin story (2026-10-22). One protagonist, one bet, a turn, a payoff, and the creator's take. Sentences flow into each other like someone telling the story to a friend: joined with so, because, but and and then, mostly 10 to 18 words, with a short sentence only where a moment should land; never a run of clipped fragments. Explain who each person is and why each step happened before moving on. About 3.2 words/s (the clone's pace), plain words, no adjectives doing the work. ("check the new scritps w are writing we dont mind expending and writing larger scritps wherrre ee expalin things proeprl and tell the story right now its all punchy ad so on but not a good script, it can be loinger and there is a flow to it", DeepMind series Part 1 v2, 2026-11-14) The table is the arc, not the beat count: each row can be several beats, and a full story usually needs 15 to 20 beats in acts, each with a scene and a concrete true detail (the corroded nut, the ashes on board, the plane), not one summary line per event. Don't compress a story to fit 60-90 s; size it to the story; past about 2:30, two parts of about two minutes each, split at the low point (the creator, 2026-10-22, Elon 2008: "too fast paced and we wouldn't be able to cover everything properly").

| Start | Intent | Visual | Blank |
|---|---|---|---|
| 0% | hook | broll | Cold open on the riskiest moment, past tense, subject unnamed: `[He/they]` `[did the dangerous, specific thing]` |
| 5% | mechanism | broll | `[What exactly they bet]`: the machine, the money, the stakes ("If it failed, `[X]` was finished.") |
| 20% | stakes | broll | A date card resets the story ("It's `[year]`."), then present tense: who, where, the problem |
| 30% | proof | graphic | The obstacle as a chain: `[problem]`, so `[consequence]`, and because `[consequence]`, `[a number]`; funny true details credited where they land ("by `[name]`'s telling") |
| 40% | turn | broll | The twist: the thing that should have ended it (`[the customer walks away, then pays anyway]`) |
| 50% | proof | broll | The climax in 4-6 short present-tense sentences, one action each, then the payoff with its number |
| 60% | stakes | graphic | A jump in time: what the bet led to, as a short list of real names or years |
| 80% | close | graphic | The creator's take as the answer to the obvious question ("So did `[X]` get lucky? A little. But...") and what it means for the viewer, then the ask; the last shot replays the opening so the video loops |

### Repo episode (lane: demo, format: launch, visual_style: editorial)

The nine-part checklist in `repo-episode.md`, as one connected story. The approved instance is the Yogurt pilot, locked v4: hook (4 s) · problem (12 s) · who it's for (10 s) · what you get (17 s) · how it works (24 s) · what people say (15 s) · what you need plus the one limit (18 s) · close with the keyword line and the follow ask (10 s).

### Cut-down (the creator's recorded words)

No new words. Pick verbatim moments that already follow one of the skeletons above: a result line for the hook, a mechanism, a turn, a close. When a rule fails on his words, pick a different moment or trim at a sentence boundary; never rewrite. Moment ranking belongs to `find-short-moments`.

## Evidence notes from the creator's saved reels (2026-10-12)

PA §10 adds 50 Instagram reels the creator saved (taste signal, not reach; plays not comparable across accounts). PA §9 rules marked "(saves)" changed as below. These notes do not change any rule above until the creator decides.

- **Rule 3 (PA §9 r3):** saves add an exception: a question hook is allowed when it voices the viewer's own practical question about a concrete thing. 6 of 48 spoken saves, 4 of the 12 with 500k+ plays.
- **Rule 7 (PA §9 r5):** for reels under 45 s built as a tip list or quick tool reveal, up to 4.0 words/s is acceptable. Saves median 3.5; 18 of 48 above 3.7.
- **Rule 8 (PA §9 r6):** default 45 to 75 s; past 90 s only for an escalating demo or build log. Saves median 60 s; 500k+ plays band median 49 s.
- **Rule 20 (PA §9 r14):** confirmed (22 of 50 saves end with no ask). Note: comment-keyword resource offers are in 9 of 50 saves, so they make reels save-worthy to the creator; the creator resolved this on 2026-10-12: allowed when a real resource exists (cta.type comment-resource).
- **New PA §9 r16:** when true, state the free, open-source or price-anchor fact in the first 15 s. 28% of saves vs 15% of the YouTube corpus.
