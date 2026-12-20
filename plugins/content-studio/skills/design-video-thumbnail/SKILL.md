---
name: design-video-thumbnail
description: Develop, generate, and evaluate YouTube thumbnail concepts for the creator's videos. Each thumbnail is generated whole by GPT Image 2.5 from a curated set of proven style-reference thumbnails, ledger-approved images of the creator and real kit logos, from a one-sentence brief; the model writes the exact headline and Apple Vision checks it. Use when asked for thumbnail ideas, thumbnail concepts, competitor or outlier thumbnail research, putting the creator into a scene, new outfits or backgrounds for the creator, faceless thumbnails built on a document, object or public figure instead of the creator's face, making or revising thumbnails (one command from a concept spec), or building three different ideas for a Test & Compare set. Route checking, comparing options, the creator's picks and finals to review-video-thumbnails. Long-form 16:9 only; a Short, Reel or TikTok cover is made by social-derivatives (make_short_covers.py), and Shorts have no Test & Compare.
---

# Design Video Thumbnail

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Make a thumbnail people want to click that the video can back up. Winning thumbnails sell one visual idea at a glance. A face plus a slogan is not enough.

**Read `references/prompt-guide.md` and `references/colour-theory.md` before generating anything.** It holds the method that works (2026-10-12), the house look, the concepts the creator rejected and why, and the operational traps. Never paste cut-outs of the creator over plates: generate the whole image ("stop editing over it").

> Run commands from the checkout root with `.venv/bin/python`. CLI input paths must be checkout-relative or absolute; only documentation links are skill-relative. Do not change into a project or the thumbnail-studio folder before running `-m tools...`: Python then cannot locate the `tools` package. The selected tool defines paths stored inside a spec separately from the CLI path to that spec.

## Gates

- **Likeness:** every image of the creator passes `evaluate-presenter-likeness` first. Use only ledger items labelled `yes`. Never say an image "looks like you" before the creator rates it.
- **Honesty:**
  - Thumbnail text and title must be claims the video substantiates.
  - Never accuse a named person or company of lying, and never put invented quotes in a real person's mouth.
  - A product logo may label a product. A fake UI with a product logo must depict something that is true of that product.
- **Spend:** follow the workspace rules. State provider, model, image count and cost before paid generation unless the creator has authorized the run.
- **Approval:** never mark packaging approved or pick a winner for the creator. Finals go through `python3 -m tools.thumbnails.thumbnail_studio final`, which needs his pick.
- **Checks:** every render passes `review-video-thumbnails` with no `fail` before the creator sees it.

## Home

Everything lives in `<banks>/thumbnail-studio/`. Read its `catalog.md` first and reuse what exists before generating anything. `workflow.md` there shows the whole pipeline on one page.

- **Ingredients:**
  - `refs/real/`: real photos
  - `likeness/`: the ledger, the approved library and ledger-linked compositing sources
  - `props/`: plus `props.yaml`, which records how each prop was made
  - `logos/`: the logo kit
  - `research/`
- **Per video, in `videos/<VID>/`:**
  - `concepts/`: one YAML spec per idea
  - `renders/`: every version, with its checks
  - `review/`
  - `finals/`
  - `upload/`
- **Records:**
  - `history.jsonl` (append-only: renders, the creator's decisions, finals, A/B results, spend)
  - generated `catalog.md`, `catalog.json` and `studio.db` (SQLite)

## Workflow

1. **Read the video.** Read its `AGENTS.md`, manifest, locked `script.md` and packaging notes. Pull out:
   - the contradiction,
   - the proof object (the file, the screen, the logo, the result),
   - the emotion,
   - the lines the video actually says. Cite them as `script.md:<line>`.
2. **Study what wins now.**
   - Run `tools/thumbnails/collect_outlier_thumbnails.py` on 4–8 reference channels (for AI explainers: mreflow, nateherk, rileybrownai, mkbhd, aiexplained-official, AliAbdaal).
   - Read `references/thumbnail-patterns.md`.
   - Check `ab_results` in `studio.db` for which of the creator's own templates have won before.
   - Study only; never copy a layout or treatment.
3. **Pitch ideas, not layouts.**
   - Draft 5+ concepts, each a single visual idea, using structures from `assets/thumbnail-templates.yaml`.
   - Pair each with 0–5 words of thumbnail text and a title, and score the pair as one unit.
   - Give each a **colour pair**: a field and a pop 120–180° apart on the wheel (`references/colour-theory.md`). Start from the creator's skin tone and wardrobe recorded in `references/colour-theory.md` and pick the field against the hero logo. Where the story has two sides (before and after, old and new), give each side one of the two colours. Never use black as the field: it disappears in YouTube's dark mode.
   - Pilot ideas that worked: an army of identical robot clones; a laptop chat ending "Sorry… who are you?"; a big printed page of real logos (ChatGPT → Claude Code → OpenClaw → Muse); the same logos climbing like steps beside a close face.
   - Never a filing cabinet or drawer (the creator, 2026-11-11: "the drawer thing is terrible"), even though it once shipped as the memory video's thumbnail. `check_thumbnail.py --spec` fails a concept that uses one (the `corrections` row).
   - Test each idea before spending: is the object **true for this video** (the Mac mini failed because the video's agents live in the cloud), is it a real object rather than a generic robot, and does it **raise a question**? A clear timeline is not yet a reason to click.
   - **Pitch at least one faceless idea** when a trusted or recognisable thing (a paper, an institution, a product, a public figure) can carry the click on its own: `document-set`, `object-hero`, `public-figure-safe`, `censored-group`, `reaction-card`. Method and gates: `references/faceless-concepts.md`.
   - **Start from the inspiration bank** (`python3 -m tools.thumbnails.inspo_bank find|devices|sheet`, `thumbnail-studio/inspo/`) and **look outside YouTube for the visual device** (Pinterest, Behance, magazine covers, print ads), adding good finds with `inspo_bank add`; and **make 4 photoreal drafts of the chosen idea** before finishing one; never show the creator flat, drawn or CSS-built mockups (`references/faceless-concepts.md`, craft bar).
4. **Write a spec per idea.** Create `videos/<VID>/concepts/<concept>.yaml` (format: `references/concept-spec.md`; names: `references/naming.md`, where the concept ID names the visual idea and never changes). Every visible word goes under `claims:` with its proof line.
5. **Collect the ingredients.**
   - **Logos:** only from the kit (`tools/assets/brand/build_logo_kit.py`); never let a model invent one. Feed the kit tile to the model as a reference image so it reproduces the real mark. Check fast-changing marks against the live product first (Grok Bot has its own mark, separate from Grok; Muse's is the muse.ai squiggle; dots is a ring; see the kit README).
   - **The base photo:** pick the approved ("yes") image whose pose fits the idea (`references/prompt-guide.md` lists them). If no approved pose fits, make one: `python3 -m tools.thumbnails.generation.make_presenter_edit edit <real photo>`, then the creator rates it. Better still, run the expression shoot in the prompt guide.
   - **Props:** usually just described in the change. `tools/thumbnails/generation/make_prop.py` remains for objects that need their own reference image.
6. **Generate the thumbnail from style references (default since 2026-10-12, evening):**
   - `.venv/bin/python -m tools.thumbnails.generation.make_presenter_edit styled --name <idea> --style colour-pair,<house-style> (configured default in style-sets.yaml; blend with a,b) --brief "<one sentence about the presenter and the hero objects>" --text "<exact headline>" --colours "<field>,<pop>" --identity <ledger yes> --identity <ledger yes> --ref <logo tile>`
   - It shows the prompt and cost as a dry run; add `--yes`. That's four versions at about $0.12 each. Each output is registered unrated, its headline is OCR-checked and its colour pair is measured (`colour:` line). Drop drafts that print "no second colour".
   - **Then always `python3 -m tools.thumbnails.generation.make_presenter_edit rebuild <approved photo> --design <draft> --ref <logo> --text "<caption>" --want 2`.** The draft alone invents a lookalike (0 of 4). Pick a base photo whose **expression and head angle match the draft**: from `thumbnail-studio/likeness/bases.yaml` once a shoot has been registered with `python3 -m tools.presenter.likeness.intake_shoot --register` (it writes the expression and outfit tags), until then by looking through the ledger's approved photos in `thumbnail-studio/likeness/approved/`.
   - **Face lock (2026-10-13):** every rebuild and variant puts the creator's face back from the base photo (`tools/presenter/likeness/face_restore.py`), so the face is his approved photo, not the model's guess. If the generated expression or angle differs from the base (landmark error over 1% of face width) the image is rejected, never forced, and the command generates again, up to `--max-rounds` (default 3; the dry run shows the cost cap). The creator confirmed the restored face looks like him. A face-recognition score can't do this job: it rates his "close" images as highly as his "yes" images.
   - OCR runs on every result; the creator still rates the result, and a "yes" becomes a baked plate with no extra layers.
   - The sets live in `thumbnail-studio/style-refs/style-sets.yaml` (third-party thumbnails, gitignored, style references only). Copy every new final into the creator's own reference set (`creator-own` / configured house style).

   **Or, for a faceless idea: a full-frame plate, no presenter.** `.venv/bin/python -m tools.thumbnails.generation.make_prop <name> --full-frame --desc "<what it is>" --prompt "<the hero object filling the frame>"` (dry run with cost until `--yes`); real documents and post cards are better typeset as `image` layers from the source. The spec has no `subject:` block. See `references/faceless-concepts.md`.

   **Or, for an exact edit of one approved image: one change from the approved base.**
   - `.venv/bin/python -m tools.thumbnails.generation.make_presenter_edit variant <ledger yes> --name <idea>-<frame> --change "<the one change, naming references as Image 2, 3...>" --ref <logo tile> [--look tasteful] [--allow-text]`
   - It shows the prompt and cost as a dry run; add `--yes` to generate. The default is four versions on GPT Image 2.5 at 2560×1440, about $0.34. Spend is logged and every output is registered unrated in the likeness ledger.
   - Contact-sheet the four. Drop any where the man changed or a logo or word is wrong. Then **the creator rates** (`python3 -m tools.presenter.likeness.likeness_review serve --only-unlabeled`); only a "yes" continues.
   - For a second change (a bigger page, a different object), run a new `variant` from the **same approved base**, never from a previous result.
   - Run paid generations one at a time: parallel secret-wrapper calls can drop `FAL_KEY`.
7. **Make it: one command.** `.venv/bin/python -m tools.thumbnails.composition.make_thumbnail <banks>/thumbnail-studio/videos/<VID>/concepts/*.yaml --sheet`
   - The spec's plate is the approved generated image, with `subject: {source: <same image>, baked: true}` (`references/concept-spec.md`). The command typesets the caption, renders, runs every `review-video-thumbnails` check and logs the render.
   - Caption rules (prompt guide): 0–4 words that add something, no "→" glyph, near-black plus a deep red on neutral backdrops, at least 84 px.
   - For headline room on a plain backdrop, mirror the backdrop strip; never stretch the frame or regenerate the creator for it.
   - Fix every `fail` and re-run; each run is a new version. Unrated images fail the likeness check, so previews before the creator's rating are labelled "unrated" and stay out of `renders/`.
   - Legacy: the compositing route (`black`/`upscale` cut-outs, `subject.mode: lighten|matte`) still rebuilds the memory video's finals, but don't use it for new thumbnails.
8. **Review with the creator** through `review-video-thumbnails`: the options board shows full and phone size, the title and the checks. He clicks Pick / Maybe / Revise / Reject. Show the full set, not just your favourites. Rejected versions stay in history; nothing is deleted.
9. **Hand off.**
   - Register three *different* ideas with `python3 -m tools.thumbnails.thumbnail_studio final <VID> <concept> --slot a|b|c`. It refuses without passing checks and the creator's pick.
   - The creator uploads `upload/` in Test & Compare (`../package-video/references/test-and-compare.md`).
   - Record the winner with `python3 -m tools.thumbnails.thumbnail_studio result`, then run `python3 -m tools.thumbnails.thumbnail_studio catalog`.
   - Back up photos and renders to the SSD (studio `README.md`).

## Resources

- `references/prompt-guide.md`: **read first.** The variant method, models, house look, rejected concepts, captions and operational traps.
- `references/colour-theory.md`: the colour pair every thumbnail is built on (field and pop, 120–180° apart), why the creator's first thumbnails lacked one, and the calibration.
- `references/likeness-pipeline.md`: routes for images of the creator, what failed, and the creator's standing preferences.
- `references/thumbnail-patterns.md`: what outlier thumbnails in the creator's niche have in common.
- `references/faceless-concepts.md`: thumbnails without the creator's face (document, object, public figure made safe, censored group, reaction card), mockups first, ideas from outside YouTube.
- `references/image-providers.md`: provider capabilities, costs and licensing.
- `assets/thumbnail-templates.yaml`: concept structures.
- `tools/thumbnails/collect_outlier_thumbnails.py`: outlier research sheet (public data via yt-dlp).
- `tools/thumbnails/checks/viral_grade.py` with the `thumbnail-critic` agent: blind virality pre-screen of drafts against real hits and flops (`references/faceless-concepts.md`, Virality pre-screen).
- `tools/thumbnails/composition/compose_on_plate.py`: legacy cut-out compositing (`lighten` or `matte` mode); used by `tools/thumbnails/composition/make_thumbnail.py` for non-baked specs.
- `tools/thumbnails/composition/render_thumbnail.py`: HTML → PNG, plus a phone-size review sheet.
- `tools/thumbnails/composition/make_thumbnail.py`: concept spec (usually a baked, approved generated image) → typeset, rendered, checked, logged thumbnail.
- `tools/thumbnails/inspo_bank.py`: the inspiration bank of outside-YouTube photos and covers, tagged by visual device (`add`, `find`, `devices`, `sheet`).
- `tools/thumbnails/thumbnail_studio.py`: sync approvals, add compositing sources and props, gated finals, A/B results, spend, catalog + `studio.db`.
- `tools/thumbnails/studio_lib.py`: shared paths, ledger lookups and history.
- `tools/thumbnails/generation/make_prop.py`: generate and register a prop, or with `--full-frame` a faceless thumbnail plate (dry run with cost until `--yes`).
- `tools/thumbnails/generation/make_presenter_edit.py`: `styled` then `rebuild` (the default thumbnail route since 2026-10-12: a style draft, then his approved photo as the base with the face lock), `variant` (one exact change to an approved image), `edit` (new approved bases), `scene` (experimental), `black`/`upscale` (legacy). Dry run until `--yes`.
- `tools/thumbnails/generation/fal_api.py`: minimal fal queue client and cost estimates (endpoints overridable by env).
- `tools/thumbnails/studio_doctor.py`: read-only integrity check of the whole system (records vs disk, privacy, backup, hooks, tools). Run it before a review with the creator and after any manual change.
- `references/concept-spec.md`: the spec format.
- `references/naming.md`: how every thumbnail file and folder is named (workspace standard applied); `python3 -m tools.thumbnails.thumbnail_studio names` checks it.
- `tools/thumbnails/generation/build_generation_request.py`: validate references and preview cost for direct API requests.
