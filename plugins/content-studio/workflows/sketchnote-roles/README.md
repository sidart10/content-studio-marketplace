# Sketchnote explainer roles

Plain role prompts for the agents of the `sketchnote-explainer` workflow (`../sketchnote-explainer.js`, linked into `.claude/workflows/`). Each file says what one agent reads, does and returns. They hold no credentials and approve nothing on the creator's behalf. They are read by path, not registered as subagents.

| File | Role | Who uses it |
|---|---|---|
| `beat-planner.md` | Turns a locked script and narration timeline into `assets/motion/beat-plan.json` for a sketchnote explainer. | Run once by `design-explainer-motion`, before the workflow; the creator approves the plan. |
| `beat-designer.md` | Designs one beat as a 16:9 and a 9:16 styleframe with a brief. | `sketchnote-explainer` workflow, Design phase and redesigns. |
| `beat-animator.md` | Animates each assigned page until its mechanical check passes. The lean tier assigns both aspect pages of a beat. | `sketchnote-explainer` workflow, Animate phase and re-animate cycles. |
| `story-brand-reviewer.md` | Scores concept clarity, visual storytelling and brand fit. | `sketchnote-explainer` workflow, both grading phases. |
| `craft-legibility-reviewer.md` | Scores animation craft, hierarchy and text readability. | `sketchnote-explainer` workflow, both grading phases. |
| `integrity-safety-reviewer.md` | Checks on-screen facts against `script.md`, narrative-level safety and narrative utility. | `sketchnote-explainer` workflow, both grading phases. |

The workflow passes role-file paths to its agents as `studio-plugin/workflows/sketchnote-roles/<file>`, relative to the project root (override with the `roles` argument). Reviewers never grade work they made.
