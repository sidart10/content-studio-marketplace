---
name: social-derivatives
description: Turn a locked YouTube video into its social package for LinkedIn, X, Instagram, TikTok and YouTube - threads, single posts, LinkedIn posts, Instagram captions, sketch or brand carousels and quote cards (captioned vertical clips only on request) - saved as drafts in the video's publish/social folder and tracked in the manifest, written to the same format guides and validator as stand-alone posts. Use after script lock when the creator asks for social posts, threads, carousels, quote cards, launch posts, repurposing, the cover for a Short, Reel or TikTok (make_short_covers.py, 1080x1920, the title on the cover), or "what can we post from this video". Do not write stand-alone posts with no video behind them (write-social-posts), the YouTube title, description or thumbnail (package-video, design-video-thumbnail), cut the long-form edit (edit-youtube-video), or post, schedule or upload anything (publish-video, only on the creator's explicit send it).
---

# Social Derivatives

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Make the posts that carry one video across every platform, in the creator's voice and the episode's look, without posting anything.

## Preconditions

- A stand-alone post (an idea or calendar slot with no video behind it) belongs to `write-social-posts`, not here.
- The video's script is locked (`script.status: locked` in the manifest). Social copy quotes the locked wording, never an older draft.
- Exception: if the creator explicitly asks for posts before lock, write them as pre-lock drafts. Set `source_script` to the working draft, marked NOT locked. Don't add `packaging.social` entries until lock. After lock, re-check every line against `script.md`.
- Read `<brand>/VOICE.md`, the project `AGENTS.md`, `memory.md`, the locked `script.md`, and the visual plan.
- Find the episode's look before making images: an approved episode exception (for example a sketchnote page system under `assets/motion/*/DESIGN.md`) wins; otherwise use the channel brand profile. Never mix looks in one package.

## Workflow

For a Short, Reel or TikTok, read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, and a rule there wins over this skill's defaults.

1. **Pick the ideas.** List every standalone idea in the script. Keep the ones that teach something concrete and checkable: a mechanism, an order, a rule, a real result. Cut ideas that only work on camera, like a hypothetical example retold as a story. Every abstract piece of advice needs a "what it looks like" line; mark any example that isn't in the video. Give each thread its own topic and one clear point. Don't hang the whole package on the video's cold-open hook, and don't frame any product as a copy. See `references/post-craft.md`.
2. **Write the copy** in `publish/social/copy/`, one file per platform (`x.md`, `linkedin.md`, `instagram.md`, `tiktok.md`, `youtube.md`), from `assets/copy-draft.template.md`. Give each piece a format from the format guides (`studio-plugin/references/post-formats/`: X post, X long post, X thread, X Article, LinkedIn post, carousel, quote card; a video's X caption is a long post) and follow that guide's hook, skeleton, length and close, the same standard `write-social-posts` uses for stand-alone posts. Write three themed hooks per piece (theme, curiosity line, identification line; `hook-principles.md` §10), keep the one that passes both tests and its platform preview, and keep the others in the copy file for the creator. Follow the platform rules in `references/platforms.md`. Run the edit passes from `../write-video-script/references/edit-passes.md`. No new claims, numbers, jokes or personal stories; quote the creator's lines where they work. Then run the accuracy pass: check every "who shipped / invented / first" claim against a primary source, and note what changed in `social-package.md`. Then run the AI-tells pass in `references/ai-tells.md`. Finally check each piece against its guide: `python3 -m tools.writing.posts.validate_post text <piece.md> --format <format> --platform <x|linkedin|instagram> --stage <tofu|mofu|bofu> --ask <ask>` (one piece per file, a thread's posts split by a line holding only `---`; fix every FAIL).
3. **Make the images.** Every carousel is made by `make-carousel` (the creator, 2026-11-29: carousels hand over to one skill with a recipe per format); this skill writes its captions. Quote cards are made with `tools/packaging/social/social_kit.py` in `cards/`; the older sketch carousels below stay as history. Each episode keeps its style and content scripts in `publish/social/build/` (`style.json` plus one script per set). Reuse the episode's existing drawn objects before asking for new ones; any new paid generation needs the creator's OK per batch. When a thread is made (creator asks, or an approved plan slot says x-thread), it carries one topic and gets its own carousel, one slide per post. A carousel's words can also be written as a copy spec (`slides.json`, see `../write-social-posts/assets/slides.example.json` and `carousel.md`), checked with `python3 -m tools.writing.posts.validate_post slides` and rendered with `python3 -m tools.writing.posts.render_slides <slides.json> --out carousels/<slug> --style-file publish/social/build/style.json --pdf <slug>` in the episode's look. When the video is built around a presented board or diagram, cut images from it and use its fonts (the example is VID-YYYY-MM-example `publish/social/build/board_crop.py`).
4. **Vertical clips only when the creator asks for them.** The default package is copy, carousels and cards (the creator, 2026-10-10). On request, cut them with `tools.packaging.cutdowns.make_vertical_clip` from the latest approved review cut into `clips/`, choosing spans that start and end on whole thoughts and checking caption placement over the face.
5. **Write the index** `publish/social/social-package.md` from `assets/social-package.template.md`: every piece, its platforms, which copy pairs with it, how it was made, known limits.
6. **Record each piece** in the manifest as a `packaging.social` entry (`id`, `platform`, `format`, `path`, `sha256`, `status: draft`, `pairs_with`). Do not change other packaging fields.
7. **Validate** with `python3 -m tools.packaging.social.validate_social_package <VID-project>` and fix every error. Then regenerate indexes with the reindex script.
8. **Show the creator** one review page with every post next to its images, grouped by platform (the example is VID-YYYY-MM-example `publish/social/build/review_page.py` → `review.html`), plus the contact sheets. Record his choices in `memory.md`; never mark anything approved on his behalf.

## Stand-alone posts

Posts with no video behind them (an idea routed to `post`, or a post slot in an approved month plan) are made by
`write-social-posts`, which owns `<projects>/standalone-posts` and `tools.writing.posts.standalone_post`. Both skills read the same format
guides and use the same validator, so a video's thread and a stand-alone thread meet one standard.

## What this piece can feed

After the package passes its checks, propose (never make) what each piece can feed, one line each, in your reply with the review page (step 8). Name each by its plan type (`tools.planning.calendar.month_plan` OWNERS), so a pick becomes a slot as it is:
- `quote-card`: a strong line on a card (`post-formats/quote-card.md`; never the caption repeated);
- `ig-story` or `yt-community-post`: a poll or pointer planned for the day the piece goes out (`social-story` builds the frames from what actually went out);
- `carousel` only when the idea is a saveable step-by-step resource (`post-formats/carousel.md`), not because it has sections;
- `cutdown-short`: a moment from the video (`find-short-moments` ranks them; the video's content tree from `plan-content-month tree` may already list it).

Record the proposals in `publish/social/social-package.md` under "Spin-offs" (`type`, line or angle, why). The creator's picks become plan slots through `plan-content-month`. Drop the ones he passes on; never post a proposal.

## Folder layout

See `references/folder-layout.md`. In short: `publish/social/{social-package.md, copy/, carousels/<slug>/, cards/, clips/, build/, _archive/}`. Earlier launch drafts made before this layout stay where they are as history.

## Hard rules

- Nothing is posted, scheduled, uploaded or sent. Every draft says DO NOT POST. Release goes through `publish-video` with the creator's explicit `send it`, and only then may an entry become `scheduled` or `published`, with its receipt.
- No em dashes, no "stuff" where the real thing has a name, no hype, no engagement bait, no invented anecdotes.
- Images use exact rendered text, never model-generated lettering.
- Keep clips to the creator's actual words; do not speed up, pitch-shift or rearrange speech.
- Large media (clips) are git-ignored; record their sha256 in the manifest entry.

## Resources

- `tools.writing.posts.standalone_post`: canonical stand-alone post manager (shared with `write-social-posts`).
- `tools/packaging/social/social_kit.py`: slide and card rendering kit (local Chrome).
- `tools.packaging.cutdowns.make_vertical_clip`: captioned 9:16 clips (ffmpeg, local whisper.cpp).
- `tools.packaging.cutdowns.assemble_vertical`: a Short from a spec of beats. It switches layout per beat (full-face crop, portrait page, held last page frame), adds burned captions from the reconciled SRT in the animation's sketch lettering with the spoken word in lime (creator rejected the Inter box captions, 2026-10-12; `caption_style: "box"` keeps the old look), a hook card in the episode's sketch lettering and an end card. Use it for every Short cut from a long video (moments from `../find-short-moments`, words locked with `write-short-script` cutdown); `tools.packaging.cutdowns.make_vertical_clip` remains for quick face-only clips. `--self-test`.
- `tools.packaging.cutdowns.cut_vertical_master`: Shorts cut straight from a finished 9:16 master that already has captions (a long vertical explainer, e.g. the OpenAI–Hugging Face Reel). Cuts in the pause between sentences and inside the Short's own caption cues, holds or plays on the page when the next section's page arrives under the last words (`hold_from`, `tail_page`), adds the end cards and writes social (clean), youtube and x (music bed) files plus `cut.json`. Use it instead of `tools.packaging.cutdowns.assemble_vertical` when the source is already vertical. `--self-test`.
- `tools.packaging.cutdowns.retime_like`: gives a re-rendered page (for example a 9x16 re-layout from `design-explainer-motion`) the exact frame timing of the clip the edit used, so it lines up with the master. Frames that match no page frame (a dissolve to or from A-roll) take the nearest matched frame; the receipt counts them as `unmatched_frames`.
- `tools.packaging.covers.make_short_covers`: one 1080x1920 cover per Short (the title in sketch lettering, under the drawing or above the creator's head). The title lives on the cover, never as a card inside the video (the creator, 2026-10-12). Used as the Shorts thumbnail and the Reels/TikTok cover.
- Covers carry one aesthetic, intriguing idea; the creator's face is optional (shorts-profile "An idea on the cover, face optional", 2026-11-18). Pitch 2-3 cover ideas, at least one faceless (`design-video-thumbnail/references/faceless-concepts.md`), and build only the one the creator picks.
- `tools.packaging.covers.face_cover`: covers that use the creator's face: `cutout` cuts the creator out of a likeness-ledger "yes" image or a frame of the Short's own cut (Apple Vision, on this Mac); `build` renders 1080x1920 covers from a layer spec (photo window, cut-out, stickers, title with one marked word, series pill), checks the field/pop colour pair is 120-180 degrees apart, refuses a near-black or brown field, a likeness-ledger image of the creator not labelled "yes" and a drawer or filing-cabinet prop (`tools/review/corrections.py`; `allow_pair` does not exempt these), and writes grid-crop guide copies and a side-by-side sheet. Research behind it: `<banks>/research/creator-studies/2026-11-short-covers/notes.md`.
- Endings: slate `outros` maps a platform to a ready-made 1080x1920 ending clip, and the assembler writes `<slug>--<platform>.mp4` for each. Use a 2.6 s sketch end card with the long video's thumbnail: `youtube` says FULL VIDEO with an arrow to the related-video link; `social` says FULL VIDEO, LINK IN BIO. `assemble_vertical.py spec.json --variants-only` swaps the ending without re-rendering the Short. A slate Short with `"loop": true` (the loop-shorts experiment) gets no ending clip: `tools.packaging.cutdowns.build_short_slate` writes the bridge into the packet, drops the end card and outros, and adds the on-screen "full video on my channel" pointer before the last sentence; `tools.packaging.cutdowns.cut_vertical_master` does the same per Short (`pointer_png` in the slate). The creator passed on an avatar outro: the voice clone mispronounced "YouTube", and the cut to a different shot felt abrupt.
- `tools.packaging.cutdowns.build_short_slate`: turns the project's `publish/derivatives/shorts/slate.json` (spans, hook card, hook options, closing line, lane, pages, holds, optional flash-forward) into each Short's cutdown packet (`short-script.json`, `script.md`) and its `spec.json`. From the project root, first export `PYTHONPATH="<checkout>"` using the absolute checkout path. Run the slate builder, then `python3 -m tools.writing.scripts.validate_short_script --packet ... --script ...`, then `tools.packaging.cutdowns.assemble_vertical`.
- Captions: the assembler times each word with local whisper (cached as `heard-words.json` beside the spec) and keeps the reconciled SRT's spelling. It splits each sentence into phrase lines (no one-word orphans, no line ending on a lead-in word, idioms like "more or less" kept together) and sits the card 250 px from the bottom (`caption_bottom` in style.json).
- `tools.packaging.social.validate_social_package`: package and manifest checks.
- `references/post-craft.md`: choosing ideas from a video, and the index of the format guides (`studio-plugin/references/post-formats/`, approved 2026-10-18).
- `tools.writing.posts.validate_post` (`text`, `slides`, `card` modes) and `tools.writing.posts.render_slides`: the per-format checks and the copy-spec renderer, shared with stand-alone posts.
- `references/platforms.md`: sizes, limits and link rules per platform (dated; re-check before relying on them).
- `references/folder-layout.md`: the standard `publish/social/` layout.
- `references/ai-tells.md`: the AI-writing tells to remove before showing the creator (adapted from humanizer, MIT).
- `tools.packaging.social.lint_caption`: checks a caption or post the way the feed shows it (preview before "more", one ask, no hashtags, no dashes, no invisible characters, dead links, emoji, `--keywords`). Run it on every copy file, then `../social-humanize` (`tools.writing.clean_text`) before showing the creator. `tools.packaging.social.build_post_captions` and `python3 -m tools.writing.posts.standalone_post status ... ready` run the same checks (`tools/writing/posts/social_text.py`). Reel and photo captions: `../../references/post-formats/reel-caption.md`.
- `assets/copy-draft.template.md`, `assets/social-package.template.md`, `assets/style.sketchnote.example.json`.
- Full step-by-step run (moments to posted), with the posting steps: `../publish-video/references/shorts-posting-runbook.md`.
