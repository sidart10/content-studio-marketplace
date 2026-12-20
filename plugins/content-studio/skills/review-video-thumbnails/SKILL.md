---
name: review-video-thumbnails
description: Check thumbnail renders automatically and give the creator an options board to pick from. Runs free, local checks (likeness ledger gate, face size and eyes via Apple Vision, text over face, YouTube badge corner, phone-size legibility, contrast, colour pair, hair halo, logo provenance, claim honesty, paired title), shows every option at full and phone size with its results, and records the creator's Pick / Maybe / Revise / Reject. Use when thumbnails are ready for review, when the creator asks to see or compare thumbnail options, asks whether a thumbnail is ready or what is wrong with it, or before registering finals for YouTube Test & Compare.
---

# Review video thumbnails

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Every thumbnail the creator sees has passed the automatic checks, and every final traces back to the creator's own pick. This skill owns both. `design-video-thumbnail` makes the renders; `evaluate-presenter-likeness` owns the face-likeness verdicts these checks rely on.

> Run commands from the checkout root with `.venv/bin/python`. CLI input paths must be checkout-relative or absolute; only documentation links are skill-relative. Do not change into a project or the thumbnail-studio folder before running `-m tools...`: Python then cannot locate the `tools` package. The selected tool defines paths stored inside a spec separately from the CLI path to that spec.

## Rules

- **Options, always.** Show the creator at least three different ideas per video, never one favourite. The board warns when fewer than three usable options exist.
- **Checks before eyes.** Fix every `fail` before showing a render. Show `warn` results to the creator with the image; don't hide them.
- **The creator decides.** Only the creator clicks Pick / Maybe / Revise / Reject. When he gives a verdict in chat, register finals with his exact words (`python3 -m tools.thumbnails.thumbnail_studio final ... --sid-said "..."`). Never record a pick for him.
- **Likeness is his.** The likeness check reads the ledger. It never judges a face itself. Eye openness is reported as information because the numbers overlap between "sleepy", "approved" and "crazy big" (`references/check-thresholds.md`).

## Workflow

1. **Check.** `tools/thumbnails/composition/make_thumbnail.py` runs the checks on every render automatically. To re-check a render, or check an outside image, run:
   `.venv/bin/python -m tools.thumbnails.checks.check_thumbnail <render.png> --spec <concept.yaml>`
2. **Fix fails.** Edit the concept spec, re-run `tools/thumbnails/composition/make_thumbnail.py`, and repeat until no check fails. Each run makes a new version; old versions stay.
3. **Show options.** Run `.venv/bin/python -m tools.thumbnails.review_board serve <VID>` in the background, then open `<local-server-url>:8766/`. The board reads history on every load, so new renders appear when the creator refreshes. Run `status <VID>` for a text summary.
4. **Read decisions.**
   - `revise`: apply the creator's note in the spec and render a new version.
   - `reject`: leave it. Rejected options stay in history.
   - `pick`: register it with `python3 -m tools.thumbnails.thumbnail_studio final <VID> <concept> --slot a|b|c`. The command refuses unless the checks pass and the creator picked it. It exports a stripped, under-2 MB copy to `upload/<slot>-<concept>.png` and moves any earlier final in that slot to `finals/_replaced/` with the date (names: `../design-video-thumbnail/references/naming.md`).
5. **After Test & Compare.** Record the winner with `python3 -m tools.thumbnails.thumbnail_studio result <VID> --winner a --share 0.41 --note "..."`, then `python3 -m tools.thumbnails.thumbnail_studio catalog`. Winners by template feed the next video's ideas.

## Hooks

`.claude/settings.json` runs `tools/workspace/hooks/thumbnail_guard.py`. It blocks hand edits to the ledger, history, finals registers, generated catalogs and `upload/`, and asks the creator before anything deletes or moves his photos or approvals. After image or video generation it reminds the agent to register images of the creator and log spend. Codex has no hooks; there, the scripts' own gates still apply.

## Resources

- `tools/thumbnails/checks/check_thumbnail.py`: all checks; exit 1 on any fail.
- `tools/thumbnails/checks/viral_grade.py`: virality pre-screen grades (A–D, veto) from the blind `thumbnail-critic`; show them on the board with the control hit rate, never as a pick.
- `tools/thumbnails/checks/face_metrics.py`: Apple Vision face boxes and eye openness (needs the workspace `.venv`).
- `tools/thumbnails/review_board.py`: the creator's options board (`serve`) and a text `status`.
- `references/check-thresholds.md`: every threshold and the evidence behind it.
