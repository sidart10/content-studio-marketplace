---
name: edit-vertical-short
description: 'Edit a sketchnote-style vertical Short, Reel or TikTok (`visual_style: sketchnote`) from its script packet, visual plan, narration, HeyGen twin clips and 9:16 graphics: full-page, split, face and played-sample compare beats, script-exact word captions, -14 LUFS and Short cut QA before review. Use when asked to edit, assemble, cut or re-cut a Short or Reel, make the vertical rough cut, add or fix captions, or rebuild after notes. Also owns the sound bank and sound library: music, sound effects, trending audio, sound boards and downloads. Not for editorial Shorts (compose-editorial-short), long-form 16:9 edits (edit-youtube-video), making graphics (make-motion-graphics; sketchnote pages: design-explainer-motion), avatar or voice (make-avatar-video), planning layouts (plan-short-visuals), or publishing.'
---

# Edit Vertical Short

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

Stage 8 of the Shorts system (`<projects>/PROJ-YYYY-MM-channel-system/shorts-system-design.md`). Built only from what the pilot proved: `VID-YYYY-MM-example`, rough cut v4, which the creator approved on 2026-10-12 ("pretty fucking good, I absolutely love it"). Layouts the pilot did not use (face-PIP over screen, B-roll, screen recordings) go through `custom` until a Short proves them.

## Load

- The project `AGENTS.md`, `content-manifest.yaml`, `memory.md`, `short-script.json` (shape in `../write-short-script/assets/short-script.template.json`) and `short-visual-plan.json` when it exists.
- `../plan-short-visuals/references/vertical-layouts.md` for safe zones and layout IDs.
- The twin `receipt.json` from `make-avatar-video` and each page's `renders/mix-report.json` from `design-explainer-motion`.

A draft (unlocked) packet may be cut for review; the plan records the warning and every cut is labelled a rough review copy. A final master needs the locked script.

## Graphics go through make-motion-graphics

This skill cuts graphics; it never makes them. A missing graphic (a count-up, a title, a post card, a callout, a chart) goes to `../make-motion-graphics` with the creator's words, the project, the placement (a full page or the 1080x960 split top), `9:16`, the cue word and the style; sketchnote pages and pops are handed on from there to `design-explainer-motion`. Its render lands in `assets/motion/<spec-id>/renders/`, which the edit plan does not search yet: copy the picture and SFX (never re-encoded) to `assets/motion/vN/<beat>/renders/<beat>-picture.mp4` and `<beat>-sfx.wav`, where `tools.editing.vertical.build_short_edit_plan` finds them. Captions stay here (`tools/editing/vertical/burn_captions.py`).

## What the pilot proved (keep for every sketchnote Short; editorial-style rules live in `../design-explainer-motion/references/editorial-9x16-v1.md`)

- **Captions come from the locked script**, never raw whisper text. Whisper only times the words (v2's raw captions said "11 laps").
- **Phrase cues**: at most 2 lines, broken at punctuation, no one-word orphans, never across a beat or a sample label, lingering at most 0.25 s after the last word.
- **Look** (the creator, 2026-10-18): the sketch lettering, Architects Daughter uppercase, ink on paper (#FBF8F1) with an ink border and a slight tilt, the spoken word on the lime highlighter (#D7F27A), the same as the social cut-downs. The font draws 1 as a bare stroke that reads as I ("CODEX-I"), so `tools.editing.vertical.burn_captions` gives every digit 1 a small ink flag, as the sketchnote pages do (the creator's OK, 2026-11-13). The Inter paper box is dropped; `captions.style: inter` exists only to rebuild an old cut; played samples carry a small label (REAL ME, QUICK CLONE) above their real words.
- **Placement**: full pages get the low band (box bottom 352 px above the frame bottom, so the tilted box ends inside the safe box, by y 1580; 46 px lettering, 20 characters a line, the defaults since issue 87); splits get the seam (box top y 880); a page that carries its own labels gets none (the v4 hook).
- **Split** = graphic 1080x960 on top + twin crop `1080:960:420:120` of the 1920x1080 landscape twin (native, no upscale). **Face** = crop `608:1080:656:0` scaled to 1080x1920.
- **Graphics renders are picture + SFX** (`<beat>-picture.mp4`, `<beat>-sfx.wav`); narration is mixed here. A v2 build baked narration into pages, lost it on full pages, and only a transcript check caught it.
- **Played samples** sit between narration slices (40 ms fade-in per part), unedited, labelled.
- Loudness `-14 LUFS`, true peak `-1.5`, LRA 11; about 47 s.

## How a Short ends

Three cases, all current:

- **Original Shorts** end with one spoken ask after the thesis: a comment question tied to the thesis, or follow for more. It is part of the locked script (`write-short-script` rule 20 owns it); the creator turns it off per video with `cta.no_ask_reason`. Never "link in bio" on an original Short. Cut the ask as written; never add one the script lacks.
- **Cutdowns from a long video** (memory video example): no opening title card, because the title goes on the cover. End on the 2.6 s sketch end card (the long video's thumbnail in a hand-drawn phone; YouTube: "FULL VIDEO" plus an arrow to the related-video link; Instagram, TikTok and LinkedIn: "FULL VIDEO" and "LINK IN BIO") with a spoken outro in the creator's PVC voice, no avatar shot. A silent card is not enough (creator note: silence "is not helping"). The line: "Follow for more. The full video is on my channel (<creator name>). The link is in my bio." The YouTube version stops after `"<creator name>."` The clone never says "YouTube"; that word goes on screen. The avatar outro was rejected.
- **Loop Shorts** (2026-10-22, the loop-shorts experiment, `write-short-script` rule 39): no end card or outro; the last line flows into the first and the last frame matches the first (same face crop). The ask sits before the final line or on screen and in the caption; a cut-down shows "full video on my channel" for the 2 s before the last sentence. Lay the bed with `python3 -m tools.audio.music.add_music_bed --loop` (no fades); `tools.editing.vertical.qa_short_cut` checks the join when the plan has `"loop": true`.

## Long vertical explainers (Reels, several minutes, cut over one narration master)

Proven on the OpenAI–Hugging Face explainer, vertical v5 (4:28). Creator: "Everything is great". The assembler is project-local for now: `VID-YYYY-MM-example/scripts-build/assemble_v2.py --aspect 9x16`.

**Length and parts.** If a Reel is longer than the platform allows for the creator's account, cut it into **Part 1 / Part 2**. Don't trim content. Split at a story break near the middle. Each part opens with its own hook line and ends with a "Part 2" or "follow for Part 2" ask. Check the account's Reels limit on the upload screen; reports range from 3 to 20 minutes.

**Music (the creator, 2026-10-18; replaces the 2026-10-14 two-master rule).** Make **one** master with the music burned in, for every platform (Instagram, TikTok, X, YouTube, LinkedIn). Posting is automated, so nobody picks in-app music: "we're not gonna be able to select music on Instagram and TikTok. So we are just gonna make one versions." Without music "there is just something lacking"; keep it "not too much but like ominous" unless the video's mood calls for something else.

Pick the track from the sound library first (below). Generate a bed with `tools/audio/music/fal_music.py`: open-source ACE-Step in the cloud, about 5 cents for 4 minutes, with the creator's OK on cost. Mix it with `tools/audio/music/add_music_bed.py` at its defaults (`--under 5 --duck 2`): the bed ends up about 8 dB under the voice in the finished mix, a further 2 dB dip while he speaks. It must be clearly audible on a phone; 20 dB under was inaudible ("I don't hear any background music at all", 2026-10-18). Measure it (music vs voice RMS) before showing the creator, looped with a crossfade.

Never bake popular Reels audio into a file. It is licensed only inside the platforms' own pickers.

**Picking the sound (sound bank + sound library).** The creator keeps a downloaded library of licensed tracks and sound effects in `<banks>/sound-library/` (`music/<style>/`, `sfx/<kind>/`), indexed in `<banks>/sound-bank/catalog.md`. Every folder there opens with a **Use it for** line, and every music track has its BPM, an energy level and its beat times. Use it before generating anything:
- **Letting the creator pick by ear:** `python3 -m tools.audio.music.music_audition --video <cut with voice> --voice <narration> --out <clip> --track "Name=path[@start_s]" ...` makes one numbered clip, the same opening under each track at the real mix level.
- **The music bed (burned into the one master):** `python3 -m tools.audio.catalog.sound_bank shortlist --rights cleared --style suspense-dark --files` (or the style the moment needs; `--energy`, `--bpm 110-130`). Only `cleared` files may be burned in. Copy any credit line (Incompetech, 魔王魂) into every post description. Generate a bed with `tools/audio/music/fal_music.py` only when nothing in the library fits.
- **Cutting on the beat:** `python3 -m tools.audio.catalog.beat_grid --cuts <sound-id> --every 2 --length 30` gives cut points; beat times are in `sound-library/beats/<sound-id>.json`.
- **Trending in-app sounds:** `shortlist --platform tiktok` or `--tag dog`, or the Sound Board page (`tools/audio/catalog/sound_board.py`), only when the creator posts a video by hand and asks for one; they are in-app only and never downloaded or burned in.
- **Sound effects:** `sfx/<kind>/` (impact, whoosh-transition, ui-pop, meme-reactions, dog, ...). shorts-profile.md Sound rules still apply (soft hits only where something lands; nothing on handwriting). Place hits on a narration track with `python3 -m tools.audio.sfx.place_sfx --voice V.wav --cues cues.json --out V+sfx.wav` (each hit lands by its loudest 10 ms on its cue, set `under` dB below the voice, default 11; warns when two hits sit closer than 4 s). A collage Short (`tools/motion/runtime/collage.py`) gets its cue times from the same word timing as its picture.
- **Sound that sells a cut** (whip whoosh, riser into a reveal, landing hit, silence beat, voice duck): if the optional Wave 2 `edit-vlog` skill is installed, its `tools/editing/vlog/sound_devices.py` helper provides recipes (`list`, `build`, `measure`; cleared files only, each SFX placed by its peak). In a Short keep to about one hit per 6 s.
- **Log it:** `decide <id> --verdict keep|reject --sid-said "..."` when the creator reacts, `use <id> --video <VID> --platform <p>` when a post goes out.
- **Fetching more:** `tools/audio/catalog/fetch_sound_library.py` (Mixkit, Incompetech, OpenTracks, Freesound CC0; sources and licences in `sound-bank/sources.md`). Refresh trends with `python3 -m tools.audio.catalog.sound_bank pull-tiktok`, `pull-niche`, `pull-niche-ig` when a research/collection transport is configured.

**Build rules:**
- **Picture and audio.** Cut the picture over one master. Twin audio is dropped, and twin clips are placed by audio cross-correlation. The mix is sample-accurate in numpy; an ffmpeg `amix` + `loudnorm` graph skipped 3 s of narration. Loudness is set once, by `tools.shared.media.normalize_audio` (two-pass, -14 LUFS); captions never touch the sound.
- **Frame accuracy.** Every cut sits on the 1/30 s grid. Each segment is built with one `tpad` (start, and stop=-1) plus `trim=end_frame`, and its frame count is asserted. Rounding and chained `tpad` filters drifted the picture up to 5 frames late.
- **Cut placement.** A cut never lands after the next line's first sound. Snap it back into the pause before, and hold the page's first frame for the difference.
- **Captions.** Use the script's words, timed from `tools/audio/narration/align_master.py` (DTW, voiced onsets). Each line is captioned once.
- **Twin clips.** A clip shorter than its slot plays its tail in reverse rather than freezing on its last frame.
- **Review.** Before the creator sees a cut, run the cut-reviewer subagent and the `tools.editing.longform.qa_gate` hook. Then make a phone copy under 30 MB (CRF 28).
- **Promote.** Once the creator approves the cut, promote it with `tools.posting.promote_master`. That writes `exports/master/<scene-id>--publish-master--9x16--rNNN.mp4`, plus the `-music` variant for X, YouTube and LinkedIn. Posting always uses those files.

## Workflow

Read `<brand>/shorts-profile.md` first: it is what the creator wants in every Short, with his words as evidence, and a rule there wins over this skill's defaults.

Then `DIRECTOR.md` at the repo root: the directing decisions in the order a video is made (the spine, fresh choices before any example, one breath, sound, the "not the last one" check), each pointing to the file that owns it. Load order: `AGENTS.md` → the format profile → `DIRECTOR.md` → the style kit → this skill's own references → worked examples and the graphics bank last.

1. **Draft the edit plan** (free, local):

   ```bash
   python3 -m tools.editing.vertical.build_short_edit_plan --project <VID dir> --out <VID dir>/edit/short-edit-plan.json [--overrides edit/short-edit-overrides.json]
   ```

   It finds each beat's newest picture, SFX, narration (matched by the recorded text in `lines.tsv` / `lines.txt`, so a beat spoken in two files such as `b3` + `b3tail` gets both) and twin clips (by receipt), picks the layout (visual plan, else `visual_intent`) and caption mode, and records why in each beat's `sources`. Played samples come from the overrides file as `inserts` (`after_text`, `path`, `start`, `end`, `label`, `text`); the narration is split after `after_text` by local whisper timing. Editorial calls the files cannot show (a hook page that carries its own labels: `"caption": "none"`) also go in overrides. Exit 2 means open `problems`; fix them before assembly. Schema: `assets/short-edit-plan.template.json`.

2. **Assemble** the next rough cut (never overwrite one):

   ```bash
   python3 -m tools.editing.vertical.assemble_short --plan edit/short-edit-plan.json --out exports/review/<slug>--rough-vN.mp4
   ```

   Builds every beat segment in `edit/work/<slug>--rough-vN/`, concatenates, levels the joined audio once to -14 LUFS (`tools.shared.media.normalize_audio`), then runs `tools/editing/vertical/burn_captions.py`, which burns the captions and leaves the audio's level alone (stream copy; one plain AAC encode when the container can't take the source codec). A music bed (`add_music_bed`) sets -14 again through the same helper; builds that add a bed afterward assemble with `--no-level` so loudness is set once on the finished mix and the bed balances against the voice as it sits in the cut. All caption states render in one headless Chrome session over the DevTools protocol.

3. **QA the cut** before the creator sees it:

   ```bash
   python3 -m tools.editing.vertical.qa_short_cut --cut exports/review/<slug>--rough-vN.mp4 --plan edit/short-edit-plan.json
   ```

   Format, duration against the beat sum, -14 LUFS +-1 and true peak, every script sentence heard in a whisper transcript of the cut, captions inside the safe box, captions clear of each graphic's art (final-frame non-paper pixels), no black frames, and the AI-content note when the voice or avatar is synthetic. Fix each failure, or tell the creator exactly which ones remain and why. Then watch the cut yourself at phone size.

4. **Show the creator** the cut, the QA result and what changed since the last version. His notes go in `memory.md`; the next pass is `rough-v(N+1)`.

5. **Register** the cut in `content-manifest.yaml` (`editing.review_render`) with the plan and QA report paths. The creator's approval is his to give.

## Hook variants (hook tests)

Only when the locked packet has `variants.enabled: true` and `variants.approved: true` (on by default for series Shorts since 2026-11-17, opt-in for others since 2026-10-18). Render the approved master first, then one extra master per variant (`V1`-`V3`) by replacing only the hook beat B1: its narration, captions and the visual under it. Everything after B1 is identical, so keep the same timing from B2 on.
- Narration: render only B1's text per variant on the same voice settings as the master (a hook-only clip, gated by `voice_qa.py` like any take). It is a few seconds of credits per variant; outside a standing OK, the creator's yes on the extra narration comes with his variant approval.
- Name each master's scene-id `<scene>-hook-v1` to `-v3` so the posting guard knows it is a trial master. Each gets its own cut QA and goes through `publish-video` like any master.
- Documentary card-assembled Shorts (`visual_style: documentary`): the same, swapping B1's card render and its narration slice in `edit/short-edit-plan.json`; the cards from B2 on are reused unchanged.
Without the flag there is one master.

## Storage contract

| File | Path | Rule |
|---|---|---|
| Edit plan | `<VID>/edit/short-edit-plan.json` (+ overrides) | Versioned with the project; regenerate rather than hand-edit discovered fields |
| Review cut | `<VID>/exports/review/<slug>--rough-vN.mp4` | Never overwritten; next N for every change |
| Captions | `<cut stem>.captions.json` | Cues, word timings, measured caption boxes, render time |
| Receipt | `<cut stem>.edit.json` | Plan hash, beat timeline, input hashes, disclosure |
| QA report | `<cut stem>.qa.json` | Written by `tools.editing.vertical.qa_short_cut` |
| Intermediates | `<VID>/edit/work/<cut stem>/` | Disposable |

Path A Shorts cut from a long video keep the same files under `<VID>/publish/shorts/<short-id>/`.

## Boundaries

- Never changes script words; captions show the locked words (and the real words of played samples) only.
- Never renders graphics, voice or avatar, and never makes paid calls. Missing assets go back to their owners: `make-motion-graphics` (it hands sketchnote pages to `design-explainer-motion`), `make-avatar-video`, `gather-broll`.
- Never overwrites or deletes source media or an earlier review cut.
- The AI-content label is set by the creator at upload; this skill only records the note. No publishing, scheduling or posting.

## Resources

- `tools/editing/vertical/build_short_edit_plan.py`: drafts the plan from the packet, visual plan and project files.
- `tools/editing/vertical/assemble_short.py`: beat segments, concat, captions, loudness, receipt.
- `tools/editing/vertical/burn_captions.py`: script-exact captions in one Chrome session; `--renderer cli` is the slow fallback.
- `tools/editing/vertical/burn_band_captions.py`: screen walkthroughs (creator filming his monitor). Small one-line white captions in the wall band above the monitor (`--center-y`, default 175; 195 on the 2026-10-25 walkthrough), no box, from burn_captions.py's word timings; `--stills` renders a look check first. The boxed captions there were "very overbearing" (shorts-profile.md, Captions).
- `tools/editing/vertical/qa_short_cut.py`: the Short cut QA; exit 1 on failure.
- `tools/audio/sfx/mix_end_card_voice.sh`: mixes the creator's end-card voice line and the woosh into a Shorts end-card render (`<card.mp4> youtube|social`).
- `tools/audio/sfx/mix_master_sfx.py`: lays page SFX buses onto a narration master sample-accurately (`<master.wav> <out.wav> '[[sfx, start_s, max_s], ...]'`); no loudness change, normalise after.
- `tools/editing/vertical/punch_in.py`: keyframed virtual camera (smoothstep, sub-pixel crop) that reframes a clip to 9:16 and punches in on small subjects such as glasses-lens text; keys are `{t, cx, cy, w}` in source pixels. First used on the muse-glasses clip (2026-10-19).
- `tools/editing/vertical/short_edit_lib.py`: shared helpers and the pilot's proven values.
- `assets/short-edit-plan.template.json`: plan schema with field notes.
- Every script has `--self-test` (tiny ffmpeg fixtures, no network, no paid calls).

## Record the phase

This skill owns these lifecycle steps. Record each with `tools.pipeline.phase` (it validates the stage first and refuses a skipped step); never edit the manifest's `phase:` line by hand, the guard hook denies it:

- `editing` when assembly starts: `python3 -m tools.pipeline.phase advance <VID-project> --to editing --by edit-vertical-short`
- `rough_cut_review` when the QA'd cut goes to the creator: `python3 -m tools.pipeline.phase advance <VID-project> --to rough_cut_review --by edit-vertical-short`
