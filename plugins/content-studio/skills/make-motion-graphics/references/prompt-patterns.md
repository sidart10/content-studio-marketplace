# Prompt patterns from the Opus 5.5 video gallery

What the strongest of the 703 published Opus 5.5 code-animation prompts teach, by id, so intake can check for a proven
pattern before designing a new form. Read it at intake when a request matches a row below, and when a form has no
approved example yet. The prompts themselves are third-party text, kept for analysis only in the git-ignored
`<banks>/research/creator-studies/2026-10-opus55-videos/raw/` (`videos.json` by slug, and the per-prompt
readings with translations). The study and its verdict: `.../2026-10-opus55-videos/analysis.md`. Never paste a prompt
into a spec or a build; restate the method, the way the rest of this skill does.

What is already ours from the earlier Prompt Motion study (`../../design-explainer-motion/references/motion-brief-format.md`):
the six-part brief, the banned list, the beat grid, storyboard before code, frame probes. The rows below are what that
study did not have.

## Patterns and where they live now

| Pattern | Best examples (slug) | Where it lives in our skills |
|---|---|---|
| **Simulate the mechanism, don't draw it.** The proof or process runs on screen (a real random walk, real factors of a real number), so the motion is the explanation. Lock the copy and the worked example; say what the claim does *not* mean. | gdgtify-393073 (Euclid's proof as an inspection machine), astrothewizard-618782 (a photon's random walk out of the Sun, real numbers with honest uncertainty) | `../../design-explainer-motion/references/motion-design-principles.md` worked examples; craft-canon §1 Concept |
| **Named-style recipes for short explainers.** One 10 s piece per named grammar (3Blue1Brown, Kurzgesagt, exploded view, isometric flow, scale comparison, timeline), each with its own rules. | nft-chen-068069 | motion-design-principles.md worked examples |
| **Every paused frame works as a still.** A pass/fail bar next to "no constant-speed moves, moves overlap across scenes, a wind-up before big moments". | tanabe-fragm-706979 | craft-canon §3 |
| **Music as the clock for a chronicle.** Tempo rises era by era, every cut on a beat, a year counter and era name that stay on screen, a stamp plus a hit for each new era, beat grid and shot table before code, dates checked before delivery. | dotey-927166 | craft-canon §8 Sound (chronicle note) |
| **Speech is not forced onto a beat.** Voice-led pieces use a phrase cue sheet; the beat grid is for music-led pieces. | gdgtify-929495 | craft-canon §8 (same note) |
| **One shape that morphs through every UI state**, driven by a cursor and timed to music; every frame a function of time. | okapi-fukugyo-166351, twoclipping-402193 (and its Pokédex variant thegrootdev-966114) | `forms/ui-recreation.md` variant note |
| **Screens change on each narrated phrase.** The narration is split into phrases and each screen lands on its phrase. | tetsu-tetsu333-576886 (partial prompt), twoclipping-041659 (scenes hung on whisper word times) | `forms/ui-recreation.md`; craft-canon §4.1 Timing |
| **Motion blur from blended sub-frames.** Render faster than delivery and blend down, so fast moves don't strobe. | okapi-fukugyo-166351, twoclipping-000267 | `tools.motion.mmg` spec `export.motionBlur` (tools/motion/runtime/render.py) |
| **Episode-wide graphics pass.** Style bible and component kit written once; one full-screen graphic per uncut stretch of audio; separate find, build and judge roles; fix one piece at a time, never redo everything. | stokebuilder-356793 (partial prompt) | `../../design-explainer-motion/SKILL.md` long-form section; `workflows/sketchnote-roles/beat-planner.md` |
| **A measured pencil line.** Wobble from slow sine waves, a double stroke (full width, then half width with more wobble), paper tooth knocked out of the line, hatching for fills and big type. | heyiamnick-119558 | sketchnote kit A/B sample only (adopted only on the creator's pick) |
| **Kickoff brief in six lines.** Style frames, a sample and music auditions first; on-screen text only from a copy table; one agent per chapter; frames checked at every join. | thinkszyg-886066 | already ours: spec `copy[]`, styleframes gate, probes |
| **A brief with a measured quality bar and a fresh-critic loop.** Storyboard table, a critic that never saw the build, numbers instead of adjectives. | everestchris6-399895 | already ours: motion-critic (blind, pairwise), probe assertions |

## What the gallery shows overall

- About 3 in 4 entries carry no reusable structure (one-liners, about 26 variants of "show what an incredible motion
  designer you are, go all out"). The short prompts work because the model already has motion taste; the long ones
  work because they constrain facts, copy, assets and timing, not the look. That matches craft-canon §13.
- The serious prompts all render deterministically (every frame from the time value, headless capture, ffmpeg join),
  the same model HyperFrames uses, so their methods carry over without a new renderer.
- Maps (9 entries) and charts (5) are thin; our own route-map and number recipes are ahead of the gallery there.
