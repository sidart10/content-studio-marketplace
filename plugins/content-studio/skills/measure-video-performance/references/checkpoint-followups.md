# Checkpoint follow-ups

The scheduled post check records every due checkpoint with `python3 -m tools.analytics.checkpoints.checkpoints_due --run` (via the creator's private daily post-check routine, if configured). There are no per-post scheduled tasks. When the sweep records a **7d or 28d checkpoint for a
YouTube video**, do these follow-ups in the same run. They replace what the old one-off tasks did. Paths are from the
workspace root; run Python through `.venv/bin/python`.

Read-only on every platform: never publish, edit a video, change a Test & Compare, or message anyone.

1. **Numbers no API has.** In the in-app browser (the creator is signed in), open YouTube Studio analytics for the video:
   impressions, impressions click-through rate, traffic sources, and, for a long video, the Test & Compare status.
   If you got them, rebuild nothing (checkpoints are immutable): log them with the bank commands below and say CTR
   and impressions came from Studio. If Studio was unreachable, say they're missing.
2. **Test & Compare** (long videos, 7d): report status, the winner and its share. Log the title result with
   `python3 -m tools.packaging.title_bank result <VID> --test <id> --winner "<title>" --share <x>`
   and the thumbnail result with `python3 -m tools.thumbnails.thumbnail_studio result`.
   Pairs can't separate the title effect from the thumbnail effect; say so.
3. **Title bank checkpoint:** `python3 -m tools.packaging.title_bank checkpoint <VID> ... --at <7d|28d>`, then `python3 -m tools.packaging.title_bank catalog`.
4. **Graphics retention:** for each graphic window in `python3 -m tools.motion.explainer.graphics_bank status <VID>`,
   read the retention change across it from the checkpoint's retention curve and log it with `tools.motion.explainer.graphics_bank`.
5. **Hook:** `python3 -m tools.writing.scripts.hook_bank result <VID>:<hook> --at <window> --hold-3s <x> --retention-30s <y> --views <n>`,
   then `python3 -m tools.writing.scripts.hook_bank catalog`.
6. **Idea outcome:** when the video came from the idea bank, `python3 -m tools.research.ideas.idea_bank outcome <idea> --video <VID> --at <window> --views N [--ctr x --avd y]`.
6b. **Comments** (28d): read the comments, including answers to the pinned question, and list the recurring answers. They feed the next video.
7. **Learnings:** one `python3 -m tools.analytics.learnings propose` per clear finding, with
   the checkpoint as evidence and the skill or file it would change. They stay proposals until the creator decides.
8. Append the results to the project's `memory.md`, and put a two-line summary in the daily check's report.

Shorts and other platforms need only the checkpoint itself and steps 5 to 8 when a hook or idea is linked.
