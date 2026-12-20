# Study mode: taking in references

Use it when the creator sends a reference ("like this", a reel, a YouTube link, a screenshot), when a form has no approved
example yet, or before a form's first styleframes. The output is graphics bank swipes tagged by form and technique,
which later fill a spec's `references.swipes`. For one reference video, `study-reference-video` (`tools.research.references.study_reference`)
wraps the measuring steps and writes a recipe with device ids; the swipes and styleframes below stay by hand.

## Rules

- **Analysis only.** Learn the technique (timing, easing, layering, camera, type scale); never copy a reference's
  footage, sequence, layout, type or music. Copying an asset grants no rights.
- **Read only in Instagram.** Never like, follow, save, unsave, comment or message; never export cookies or tokens.
  Stop at a login wall, a challenge or a CAPTCHA and tell the creator.
- **Downloads need the creator's go-ahead.** With it, analysis copies go to
  `<banks>/research/creator-studies/<study>/reels/` (git-ignored, with `frames/`) and are deleted after
  the analysis. Trending audio is never downloaded.
- **Paid analysis needs the creator's OK on cost** (a few cents per reel, about $1 to $2 for 30). Free passes come first.
- **Family footage never goes to a cloud model.** These rules are for public third-party references only.

## Steps

1. **Refresh the saves (free).** Follow `studio-plugin/skills/research-short-topics/references/instagram-saves-recipe.md`
   in the in-app browser, where the creator is signed in (load the `built-in-browser` skill first). New rows land in
   `<banks>/research/youtube-channels/shorts/instagram-saves/saved-reels.tsv`. For saves older than
   one pull covers, ask the creator for a fresh Instagram data export; the old 3,147-post export is not on this Mac.
2. **Free visual pass.** Watch the reel or video in the in-app browser, pause and scrub, and note the timecodes of
   each motion moment worth learning. No download.
3. **YouTube URLs (paid, no download).** With the creator's OK on cost:
   `python3 -m tools.editing.longform.analyze_reference_gemini --prompt vlog --out <banks>/research/vlog-editing/reference-breakdowns <youtube-url>`
   for 16:9 vlogs and travel films. Use `--prompt reel` for vertical videos; creators who cross-post to YouTube can be
   passed as URLs the same way. The script skips videos already analysed and deletes uploads from Google after each
   call.
4. **Reels (paid, local copy).** Only with the creator's OK for both the download and the cost: download the analysis copy
   locally (step rules above), then run the same script with `--prompt reel --out <study>/analysis <files>`. The free
   tier stopped at 4 reels a day last time.
5. **Log each finding as a swipe.** One swipe per technique worth keeping, through the bank's only writer:
   `python3 -m tools.motion.explainer.graphics_bank swipe <ref-id> --title "<what it is>" --source <url or file> --tags form:<form>,technique:<technique>,creator:<handle>,rights:analysis-only --note "<what to learn, with timecodes>"`.
   The ref id is `<creator>-<form>-<slug>`, for example `kraigadams-route-map-desert-drive`. Then
   `python3 -m tools.motion.explainer.graphics_bank catalog`.
6. **Use it.** At intake, `python3 -m tools.motion.mmg find --form <form>` and `python3 -m tools.motion.explainer.graphics_bank find "<request>" --semantic` return the
   swipes; quote the technique (not the look) in the styleframe note, so the creator sees where an idea came from.

## What is already on disk

- Vlog breakdowns (Gemini, `--prompt vlog`): `<banks>/research/vlog-editing/reference-breakdowns/`
  (five videos). No analysed reel or vlog contains a map yet; maps are the biggest gap.
- Prompt Motion gallery study: `<banks>/research/creator-studies/2026-10-promptmotion/analysis.md`.
- Opus 5.5 video gallery (703 prompts, 2026-10-21): what the strongest prompts teach, by slug and by the skill file each lesson went into, is `prompt-patterns.md` here. Check it at intake before designing a new form.
- The @itsmarceliina sketchnote study (the bank's one swipe so far, `itsmarceliina-sketchnote`).
- The Instagram saves and their frame reads: `<banks>/research/motion-system/2026-10-18-ig-saves-and-reel-breakdowns.md`.
- Rejected source styles: the @anshuffle study is archived as rejected (`creator-studies/_archive/`); do not swipe
  from it.

## First study planned

Six to eight map and title moments from the vlog creators the creator cites (Life of Riza, Kraig Adams, Elliot Choy), as
YouTube URLs with `--prompt vlog`, once the creator OKs the cost. Tag them `form:route-map` and `form:title-card`.
