---
name: evaluate-presenter-likeness
description: Run the creator's blind likeness review and keep the likeness ledger that gates every generated or edited image of the creator. Use whenever images of the creator are generated, edited, retouched or proposed for a thumbnail, avatar or social asset, or when the creator asks which images look like him, wants to rate images, or asks to set up or rerun a likeness eval. Never present a generated image of the creator as usable until it has a "yes" in the ledger.
---

# Evaluate presenter likeness

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

The creator is the only judge of whether an image looks like him. This skill records his verdicts so later work starts from what he approved instead of guesses.

> Run commands from the checkout root with `.venv/bin/python`. CLI input paths must be checkout-relative or absolute; only documentation links are skill-relative. Do not change into a project or the thumbnail-studio folder before running `-m tools...`: Python then cannot locate the `tools` package. The selected tool defines paths stored inside a spec separately from the CLI path to that spec.

## Ledger

- Location: `<banks>/thumbnail-studio/likeness/ledger.json`.
- Each item records the absolute image path, sha256, kind (`real` or `generated`), method, label (`yes`, `close`, `no`), flattering flag and the creator's note.
- Images stay where they are and are never copied into Git.
- History is append-only: never relabel an item on the creator's behalf or delete a verdict.

## Workflow

1. **Register** every new candidate with its method:
   `.venv/bin/python -m tools.presenter.likeness.likeness_review add --method "<model, inputs, settings>" <paths>`
   Register every derivative too: a background swap or touch-up is a new image and needs its own verdict.
   Mix in 2–6 real photos as blind controls (`--real`).
2. **Review:** restart the server after adding items, because it loads the list at start (`pkill -f "tools/presenter/likeness/likeness_review.py serve"`). Then run `.venv/bin/python -m tools.presenter.likeness.likeness_review serve --only-unlabeled` in the background and open `<local-server-url>/`. Items are shuffled and the page never reveals which are real.
3. **Read results:** `.venv/bin/python -m tools.presenter.likeness.likeness_review summary` gives the yes/close/no counts per method.
   - A real control marked "not me" means the review was rushed or the controls are poor. Say so and don't trust that batch.
4. **Use results:**
   - Only "yes" items may be used in thumbnails or as references.
   - "Close" items need the creator's note addressed first.
   - Methods with no "yes" are retired.
   - Pick new references and methods from the highest yes-rate methods.

## Verdicts given in chat

When the creator judges an image in conversation ("these look worse", "beard too thick"), record it with his exact words, then say so. Don't wait for the page:
`.venv/bin/python -m tools.presenter.likeness.likeness_review chat-verdict <path> --label close --sid-said "beard too thick"`
Never edit `ledger.json` by hand; the studio hook blocks it.

## Face lock and face check (2026-10-13)

- **Face lock** (`python3 -m tools.presenter.likeness.face_restore GENERATED BASE`) puts the presenter's face back from the approved base photo: Apple Vision landmarks line it up on macOS (structured skip on non-macOS), colour-matched to the scene and blended with a feathered mask. A different expression or head angle (landmark error over 1% of face width) is rejected, never forced. `python3 -m tools.thumbnails.generation.make_presenter_edit rebuild` and `variant` run it on every output.
- Optional automated face-embedding floor checks live in Wave 2 (if installed separately). They never replace the creator's blind rating: only a ledger `"yes"` makes an image usable.

## New photo shoots

`tools/presenter/likeness/intake_shoot.py <shoot-dir>` checks every photo (face found, sharpness on the face with an absolute floor, eyes open, bursts reduced to the sharpest open-eyed frame), tags facing and framing, writes `selects/`, `intake.json` and a contact sheet. `--register` adds the selects as real photos and writes their tags to `thumbnail-studio/likeness/bases.yaml` (fill in expression and outfit by looking); `--backup` copies the originals to an optional backup drive when mounted. Then the creator rates them blind. The shot list is in `../design-video-thumbnail/references/likeness-pipeline.md`.

## After rating

Run `python3 -m tools.thumbnails.thumbnail_studio sync`. It copies every new "yes" into the studio's approved library.
For compositing, register the 4x black-background version with `python3 -m tools.thumbnails.thumbnail_studio add-compositing <4x.png> --from <ledger path>`. It refuses anything that isn't a "yes". `review-video-thumbnails` fails any render whose image of the creator doesn't trace back to a "yes".

## Current evidence

`summary` is the source of truth. The proven route is in `../design-video-thumbnail/references/likeness-pipeline.md`.

## Rules

- Never call a generated image "you" or "looks like you" before the creator labels it.
- Never show only my favourites. Show every candidate from a batch so selection bias doesn't hide failures.
- Thumbnails (the creator, 2026-10-18): each thumbnail is generated whole with GPT Image 2.5 from approved photos of the creator (ledger "yes" only), style references and real logos (`design-video-thumbnail`: `python3 -m tools.thumbnails.generation.make_presenter_edit styled`, then `rebuild` on an approved base photo). The safeguards are the face lock (`tools/presenter/likeness/face_restore.py` puts his face back from that approved photo on every rebuild and variant) and this ledger: nothing is usable until the creator rates it "yes". Generation from scratch with no approved photo, photo avatars and trained LoRAs failed and stay retired.
- Paid generation follows the workspace spend rules. Review itself is free and local.
