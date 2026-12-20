---
name: package-video
description: Create, compare, and quality-check a YouTube video's title-thumbnail pairs, description, chapters, metadata, Shorts derivatives, and its YouTube launch copy (the upload's own text). Use after script lock when asked for titles, descriptions, packaging, SEO, upload metadata, or variant scoring. Social launch posts, threads and carousels are social-derivatives. Never publish, upload, or send without the creator's explicit approval.
---

# Package Video

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Package the same promise the video actually delivers.

## Workflow

1. Read the locked script, approved angle, manifest, active brand, thumbnail concepts, competitive research, and `../produce-video-assets/references/media-library-contract.md`. Every title, description and caption is in the creator's voice: read `<brand>/VOICE.md` (and, for a Short, `shorts-profile.md` beside it) before writing any copy.
2. Run the media-library packaging audit. Stop when a shared asset version does not resolve, its reuse reason is missing, the search receipt is incomplete, or any library candidate lacks an explicit promote/reject disposition.
3. Read the title bank first: `python3 -m tools.packaging.title_bank patterns` (and `--topic <topic>`) and the swipe file in `<banks>/title-bank/catalog.md`. Refresh the evidence when it is stale: drive a browser for live YouTube results and vidIQ (keyword volume, outliers) and add what you find with `python3 -m tools.packaging.title_bank swipe`. Write titles for the click, not as a summary of the video or a repeat of the thumbnail, and keep every claim one the video pays off. Then generate at least three distinct title territories: clear utility, tension or contradiction, and mechanism or result. Log every candidate with `python3 -m tools.packaging.title_bank add` (territory and script proof required), data-backed drops with `drop`, the creator's verdicts with `decide --sid-said "<his exact words>"`, and the Test & Compare plan with `test` (3 variants at most). The bank follows `../../references/bank-contract.md`.
4. Pair each title with a thumbnail concept from `design-video-thumbnail`. Score pairs, not isolated titles. Plan a YouTube Test & Compare set: three thumbnails testing different ideas, and optionally three titles (`references/test-and-compare.md`).
5. Reject clickbait that the first 30 seconds cannot substantiate.
6. Draft the description using `assets/publish-package.md` and `references/description-standard.md` (the same blocks in the same order on every video, ending with the fixed "More from me" footer), and save the paste-ready text to `publish/description.txt`.
7. Hand social copy, carousels, quote cards and vertical clips to `social-derivatives`, which saves them under `publish/social/` and records `packaging.social`. In the package, link that index instead of rewriting the posts here.
8. Use `references/packaging-scorecard.md` to compare variants. Reuse `expert-panel` when available for an independent quality pass.
9. Save the package under `publish/`, then run `python3 -m tools.pipeline.validate_episode <VID-project> --stage packaging`. Reject an empty delivered promise, missing required package sections, fewer than three completed title-thumbnail pairs, or an unresolved earlier lifecycle gate. Leave `approvals.packaging` and publish status pending until the creator chooses.
10. Never upload, schedule, post, or send. Publishing requires an explicit `send it` instruction in the active task.

## Shorts, Reels and TikToks (`format: youtube-short`)

Read `<brand>/shorts-profile.md` first (Packaging and posting). A Short's package is smaller and the validator checks it differently (`tools.pipeline.validate_episode` Short route): `publish/publish-package.md` with **Title**, **Cover**, **Captions** and **Approval** sections. Steps 2, 4, 6 and 8 above (library audit, title-thumbnail pairs, the long-form description, the pair scorecard) do not apply.
- **Title:** 2–3 options in a table with character counts, the hook's result first and the product name for search where it fits. Log them in the title bank (`python3 -m tools.packaging.title_bank add`) like long-form titles, and the creator's pick with `decide --sid-said`. Title the story by who it is about: when the manifest has a `story: {subject: [...], side: [...]}` block (set it when the hook opens on someone who isn't the subject), `title_bank add` refuses and `validate_episode --stage packaging` fails a title that names a side character but not the subject (creator 2026-11-17 on the Thiel titles).
- **Cover:** the title lives on the cover, never as a card inside the video. `tools.packaging.covers.make_short_covers` makes the 1080x1920 cover. There is no 16:9 thumbnail and no Test & Compare for a Short.
- **Captions:** the per-platform post text (YouTube Shorts, Instagram, TikTok, X, LinkedIn), with the AI-content label noted where the voice or presenter is synthetic. Shorts end with an ask unless the creator turned it off for this video.
  - **The caption text is written by `social-derivatives`, not here** (the creator, 2026-11-14, after the Short packages bypassed it: "the writing styles of both platform are different and our text supporting our videos isn't written correctly"). Run its step 2 for every platform: one copy file per platform in `publish/social/copy/`, each written to its format guide (a video's X caption is an X long post; LinkedIn is a LinkedIn post), checked with `tools.writing.posts.validate_post` and `tools.packaging.social.lint_caption`, then the `social-humanize` pass. Paste the finished text into this section and link the copy files. Carousels and quote cards only when the creator asks.
- **Approval:** the creator's words and the date. Worked example: `<projects>/VID-YYYY-MM-example/publish/publish-package.md`.

Then `publish-video` promotes the masters and writes the Muse prompt.

## Resources

- `assets/publish-package.md`: canonical package template.
- `references/packaging-scorecard.md`: title-thumbnail evaluation.
- `references/description-standard.md`: the description structure and fixed footer every video uses.
- `references/test-and-compare.md`: YouTube's built-in A/B test; what to deliver and the manual steps the creator takes in Studio.
- `tools.packaging.title_bank`: the title bank (candidates, the creator's decisions, tests, results, checkpoints, swipe file, pattern table). Home: `<banks>/title-bank/`.

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `packaging` when packaging starts: `python3 -m tools.pipeline.phase advance <VID-project> --to packaging --by package-video`
- `publish_ready` when the creator approves the package: `python3 -m tools.pipeline.phase advance <VID-project> --to publish_ready --by package-video`
