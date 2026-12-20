# Budget: agents, money and the laptop

Full quality is the default for every graphic (AGENTS.md rule 8; the creator, 2026-11-11). Each page gets styleframes, an animator and an independent reviewer, with up to two animation retries. Use the lean tier only when the creator asks for a cheaper pass. Before any run, write `budget.tier` and `budget.agents_est` in the spec and say the expected agent count.

## Agents

The main agent writes the card and coordinates the assigned builders and independent reviewers. Use the owning workflow for per-page assignments and retry limits.

| Situation | Subagents (explicit lean request unless marked full) |
|---|---|
| A new graphic or a new look | 1 to 2: an optional `motion-critic` pre-screen of the styleframes, plus one critic on the proof. At most 3 if a builder subagent is really needed. |
| An approved recipe with new data (a second leg map, another place stamp) | 0, plus one batch critic per about five pieces |
| A revision from the creator's note | 0 to 1 |
| Full tier, default | about 9 to 11: 3 variant builders, 3 review-protocol reviewers, the critic run in both A/B orders, up to 2 repairs |

For scale: all of the parents' vlog graphics come to about 10 to 12 subagents in the lean tier, against 50 to 70 for
a 22-beat sketchnote explainer and about 330 for that explainer's full-tier run.

## Waiting and resuming

- Never start an endless sleep loop to keep an animator alive. For a delegated task, use the host's completion notification or wait on that task's handle. For a local render, wait on the actual process with a timeout. If it times out, check whether it is still running before retrying. Never start a duplicate while the first attempt is live.
- At a scene boundary, save the spec, timing, chosen styleframe and alternatives, build hash, latest checks, outstanding notes and critic evidence. Keep shared creative decisions and the neighbouring beats available. If another session resumes, give it just the current scene and these references. Read the underlying evidence before acting. Stop for missing evidence or a changed build.
- For a batch, keep the shared brief and unresolved decisions together. At a handoff, list every affected scene and load their records as needed. Keep the same animator through related changes. A new worker per scene can pay repeatedly for the same setup. Keep maker notes and previous picks out of blind review.
- For repairs, take the scene list and exclusions from the actual work order. A shared helper path can point to an unrelated scene. Match the candidate's build hash to the check and proof sheet, carry the current objections, tickets and repair count, and retain earlier reviews by reference. Reopen relevant history for a repeated failure, unclear scope or escalation. A handoff never resets the repair limit.
- For a changed transition, check the actual cue and the frames on both sides. When text or objects cross, inspect every frame of the crossing. Include the cue times with blind samples so the reviewer can distinguish a late cue from a gap in the samples. Keep the full playback check.
- Before reusing a styleframe board, compare each variant's recorded build duration, still times and probe against the intended cut. After a retime, rebuild affected rows and rerun checks before comparing alternatives. Never apply the new time labels to archived stills. Keep every finding with the row that produced it.
- For another look at an unchanged render, reopen the verified file. Keep the existing repair limit, independent critic and creator decision. A matching file only establishes which render the reviewer sees.

## Money

| Step | Cost | Who approves |
|---|---|---|
| Local HyperFrames renders, stills, checks, probe | $0 | nobody; run it |
| Road geometry from the public OSRM server (`tools/motion/runtime/route.py`), cached | $0 | nobody; low volume, credit OSM |
| AWS terrain tiles, Natural Earth, kit fonts and SFX | $0 | nobody |
| Gemini breakdown of a reference (YouTube URL or a reel) | a few cents each; about $1 to $2 for 30 | The creator, per batch |
| A generated object or plate (through the generation layer; `generate quote --job image --model <id>` prints the price) | per call | The creator, each time |
| ChatCut, vidIQ or HeyGen-hosted motion tools | credits | The creator, each time; not used by default |
| metered API calls | inside its $25 a month cap | The creator's standing cap; still say so |

Record every paid step in `budget.paid[]` with `what`, `usd` and `approved_by` (his words). A spec with a paid step
and no `approved_by` fails L0. Letters and numbers are never generated: text, figures and geometry stay in code.

## The laptop

- Draft renders before delivery renders; stills before motion.
- Render in waves of at most three, and never alongside a music generation or a Resolve render.
- No heavy local models (local music or video generation hang the laptop).
- ProRes is large: a vlog's renders go to the SSD work folder the caller names, and `renders/` stays git-ignored.
  The laptop disk filled once at 17 GB of ProRes cache.
- Run long renders in the foreground with a timeout; HyperFrames and Chrome can hang.
