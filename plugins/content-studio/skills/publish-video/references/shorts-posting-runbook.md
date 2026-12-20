---
type: reference
description: The whole derivatives run, from a published long video to Shorts posted on Instagram and TikTok, first done for the AI memory video on 2026-10-12; posting updated 2026-10-14. Follow it for every video.
---

# Shorts: from long video to posted

Each step names its tool. The creator's decisions are quoted where they set a rule.

## 1. Pick the moments
- Run `find-short-moments` (`tools.packaging.cutdowns.find_moments`) on the final master's reconciled captions SRT, the graphics plan and the chapters. This writes `publish/derivatives/moments.md` and `moments.json`.
- Propose 6 to 8 Shorts, one per idea, each 45 to 100 s, built from whole sentences only. The creator picks.
- Shorts that explain a whole section work best ("the four places" one). A narrow one reads as broken.
- A Short may join several ranges (slate `ranges`), including pages from later in the video.
- A flash-forward opener (the payoff line first) needs the creator's OK for each Short.

## 2. Slate, scripts, specs
- Write `publish/derivatives/shorts/slate.json`. Each Short gets: slug, title, cut or ranges, the card text (used for the cover title), 3 hook options, the closing line, the lane, its pages, any holds and any flash-forward. Set `"hook_cards": false`.
- For endings, set `outros` to `{youtube, social}` end-card clips.
- Run `PYTHONPATH="<checkout>" python3 -m tools.packaging.cutdowns.build_short_slate --slate ...` from the project root, using the absolute checkout path. It writes `short-script.json`, `script.md` and `spec.json` for each Short.
- Run `python3 -m tools.writing.scripts.validate_short_script --packet ... --script ...` on each. Warnings about the creator's verbatim wording are expected; never change his words.

- **Source already vertical** (a long 9:16 explainer with captions burned in): skip steps 3 and 4's page work. Cut each Short from the clean 9:16 master with `python3 -m tools.packaging.cutdowns.cut_vertical_master --slate ...` (slate: master, captions_json, outros, music, shorts with cut / hold_from / tail_page). It writes `<slug>--social.mp4` (clean), `--youtube.mp4` and `--x.mp4` (music bed). Copy the end card per video so it shows that video's thumbnail and title. First done on VID-YYYY-MM-example, 2026-10-15.

## 3. Tall pages
- Every page a Short shows needs a 9:16 re-layout. A subagent builds each one as `assets/motion/<page>-9x16/`, keeping the same timeline, cues and frame count.
- Keep content between y 220 and 1150. Below that is for captions and the platform UI.
- Retime each page to the edit with `tools.packaging.cutdowns.retime_like`, using the venv Python. Output goes to `edit/graphics-9x16/<page>-9x16--v20.mp4`. Use the edit clip the master actually used (for example the v22 bottle patch).

## 4. Render
- Run `assemble_vertical.py spec.json` for each Short. For long batches, use a detached `nohup` script that writes a status file, because session restarts kill background jobs.
- **Captions:** the animation's sketch lettering, uppercase ink on a paper card, with the spoken word in lime. They sit 250 px from the bottom. Lines split at phrase ends, two-line captions wrap evenly, and word timings come from local whisper (cached in `heard-words.json`). The creator rejected the Inter box captions ("horrendous").
- **No title card inside the video.** The title goes on the cover.
- **Endings:** a 2.6 to 5 s sketch end card: a drawn phone with the long video's thumbnail, then FOLLOW FOR MORE, FULL VIDEO and CREATOR.
  - The YouTube version adds an arrow to the related-video link.
  - The Instagram, TikTok and LinkedIn version adds CREATOR ON YOUTUBE and LINK IN BIO.
  - The creator's PVC voice says "Follow for more. The full video is on my channel (<creator name>). The link is in my bio." The YouTube cut stops after `"<creator name>."`
  - Mix the voice in with `tools/audio/sfx/mix_end_card_voice.sh <end-card.mp4> youtube|social` (the per-project `mix_voice.sh` copies before 2026-10-26 did the same mix with a hard-coded voice path).
  - No avatar video: the creator rejected the cut to his twin. Never let the clone say "YouTube"; it mispronounces it.
- Swap endings without a full re-render: `assemble_vertical.py spec.json --variants-only`. This writes `<slug>--youtube.mp4` and `<slug>--social.mp4`.
- **Covers:** `python3 -m tools.packaging.covers.make_short_covers --slate ...` writes `<slug>--cover.png`. The title sits under the drawing, or above the creator's head on face Shorts. Pick an eyes-open, unpunched frame.

## 5. Check before showing the creator
For each Short, check:
- 1080x1920, about -14 LUFS;
- 10 frames spread across the Short;
- captions under the chin;
- the end card and its voice, transcribed to confirm the words.

Send files to the creator's phone. Files over 30 MB go as compressed preview copies.

## 5b. Queue, captions, grid
- Write `publish/derivatives/shorts/posting-queue.json`, one entry per Short in posting order. Each entry has the date, time (PT), hook, body paragraphs (the creator's words) and comment question. Space posts 2 to 3 days apart, about 2 a week, because the whole series is one topic.
- Run `python3 -m tools.packaging.social.build_post_captions --queue ...`. It writes `posting-queue.md` and `captions.json`, ready to paste per platform:
  - Instagram ends with "The full video is on my YouTube channel, the creator." and the comment question (one ask);
  - TikTok spells out youtube.com/<creator-yt-handle>, then the question;
  - YouTube Shorts gets a title plus a description that links the full video;
  - X gets the full explanation like the others, plus the full-video link and the question. No 280-character limit (the creator: "we are no longer living in an era of 280 characters");
  - no series line ("part n of N"), no "link in bio" and no "follow for more" (post-formats README rule 9; the creator confirmed for every platform, 2026-10-18).
  It strips invisible characters and runs `tools.packaging.social.lint_caption`'s checks (limits, hashtags, dashes, invisible characters, preview).
- Run `python3 -m tools.packaging.covers.make_short_covers --slate ... --queue ...` so each cover carries "AI MEMORY · n/N" small inside the title card.
- Run `python3 -m tools.packaging.social.make_grid_preview --queue ...`, with current post thumbnails in `_grid/existing-*.jpg`, to see the profile grid in 3:4 tiles before posting. Every title must survive the crop (y 240 to 1680 of the cover).

## 5c. Promote the upload files
- Before any post, promote each approved cut with `python3 -m tools.posting.promote_master <VID> --src <cut> --scene-id <slug> --aspect 9x16 [--lines ...] --cover <cover.png>`.
- The cover is copied beside the video as `<slug>--cover--9x16--rNNN.png`, and Muse uses it from there. This writes `exports/master/<slug>--publish-master--9x16--rNNN.mp4` plus a `.verify.json`, and registers the file in the manifest.
- When platforms need different audio, promote two files, each with its own scene-id: a clean one for Instagram and TikTok (music added in-app) and a `<slug>-music` one for X, YouTube and LinkedIn.
- The in-app sound for the clean cut comes from the sound bank (`python3 -m tools.audio.catalog.sound_bank shortlist --platform tiktok|instagram`, or `--tag dog` and the Sound Board for pet posts): name it in the posting prompt with its link, and log it with `python3 -m tools.audio.catalog.sound_bank use <id> --video <VID> --platform <p> --post <url>` once live. Credit lines for burned-in library music go in every description.
- Every Muse prompt and upload points at `exports/master/`.
- Captions, description and thumbnail for the upload go beside the master too: `--captions <srt> --description <txt> --thumbnail <png>` (or later with `--attach-to <master>`).

## 5d. Launch-day Story
- On each Short's launch day, plan an Instagram Story for it with `social-story` (the creator, 2026-10-18): 3 to 5 frames, a face or hands first, one sticker at frame 4, and the link sticker to the Short with a line on why it's worth going back for (never a bare repost). Save it to `publish/social/stories/<date>.md`. The creator shoots and posts the frames in the Instagram app.

## 6. Posting order
Post in this order, every platform, on the creator's send it (posting updated 2026-10-18):
1. **Direct API first:** `python3 -m tools.posting.post_content plan`, then `send --send-it "<the creator's words>"` (or `tools.posting.post_queue` for a set time) for every platform configured transport can take: YouTube, Instagram Reels, LinkedIn, X text posts. It records the release itself. What each platform takes: `direct-posting.md`.
2. **Muse for platforms not covered by direct API:** public TikToks (private only until TikTok approves the developer app), X video and threads, and anything the API refused or ran out of quota on. The Muse prompt is written for every post anyway (6a).
3. **By hand last** (6b), when Muse fails too.
Hook tests are the exception to this order: each hook goes to Instagram as an auto Trial Reel (`--trial auto`, a day apart) and the other platforms are queued to wait for the winner (`post_queue.py add --after-hook-test`); see `../SKILL.md` "Hook-variant masters". A hook-variant master without `--trial` is refused on Instagram.

## 6a. Posting with Muse (for platforms not covered by direct API)
The creator's Muse agent app (Meta, bundle `com.meta.endo`) posts Reels to Instagram <creator-ig-handle> directly, and to TikTok <creator-ig-handle>  through its own browser. Since 2026-10-14 the creator pastes the prompt into Muse himself; Claude writes it and does not drive Muse.
1. Write the prompt to the video's `publish/muse/muse-prompt*.md`. Keep it short, with one platform per numbered step. It covers:
   - the absolute paths to the promoted master and cover in `exports/master/` (full quality, no 10 MB limit);
   - "keep the full 9:16 frame, comments on, no hashtags, no AI label";
   - "use the <slug> section of posting-queue.md, Instagram version for Instagram, TikTok version for TikTok, pasted exactly";
   - "before posting, confirm you can read the files and which accounts you will post to";
   - "post Instagram videos as Reels (Reels tab plus grid)";
   - "send every post link back".
   - For a whole series, list every post with its slug, platforms and date/time (PT), and ask Muse to explain how it will schedule them and list the schedule back. X <creator-x-handle> gets the music cut plus the X caption.
2. The creator pastes it into Muse and passes back what Muse replies.
3. Muse is unreliable at times: it does not always follow the prompt or post everything. Always verify each live post in the in-app browser (caption, cover, frame, and for Instagram the profile's Reels tab at `instagram.com/<creator-ig-handle>/reels/`), not just from Muse's reply.
4. Record the verified links in `posting-queue.json` (`status: posted`, `posted: {instagram, tiktok}`) and the manifest.
5. Record each verified post in the releases registry and back up the finals (see section 7).
- Muse has a usage cap. Never read or repeat the creator's other Muse chat content.
- Claude in Chrome's file upload is not a working route: Instagram ignores videos attached that way, and TikTok's bot checks stall it.

## 6b. Post by hand (last, when Muse fails too; the creator is signed in to the in-app browser)
Accounts: Instagram **<creator-ig-handle>**, using only the configured public account. TikTok **<creator-ig-handle>** . YouTube **<creator-yt-handle>**.

**Instagram**
1. Open Create → Post.
2. The creator clicks "Select from computer" and picks `<slug>--social.mp4`. The in-app browser can't attach files: no file picker, popups blocked, and Instagram blocks local fetches. Reveal the file in Finder for him.
3. On Crop, choose **Original**. The default is 1:1.
4. On Edit, the creator uses "Cover photo → Select from computer" to pick `<slug>--cover.png`.
5. Type the caption **one paragraph at a time**, pressing Enter between paragraphs. A long single paste is dropped. Read the caption box back to check there are no duplicates.
6. The web flow has no alt text for Reels. Leave auto-captions off, since captions are burned in. Leave the AI label to the creator.
7. Share only with the creator's go. Then open the post and check the caption.
8. Check that the post appears in the profile's **Reels tab** (`instagram.com/<account>/reels/`), not just the grid. The 2026-10-12 web upload of s03 never showed as a Reel and later disappeared; Muse's posts do show there.

**TikTok** (`tiktok.com/tiktokstudio/upload`)
1. The creator clicks "Select video".
2. Clear the filename from the description, then type the caption paragraph by paragraph. Write "youtube.com/<creator-yt-handle>" instead of "link in bio", because bio links need 1,000 followers.
3. Set the cover with "Edit cover".
4. Under "Show more": comments on. Turn the AI-generated label on only when the video is mostly AI-made (TikTok's own bar).
5. Wait for the music and content checks to pass, then Post. The post sits in "Content under review" (Only me) until TikTok approves it.

**Caption:** detailed and explanatory, with no hashtags and no em dashes. Every claim comes from the creator's words. Close with "The full video is on my YouTube channel, the creator" and a question for comments: one ask, no "follow for more" in captions (post-formats README rule 9, the creator 2026-10-18).

## 7. Record
- Record every live post, one per platform, from the promoted file it used:
  `python3 -m tools.posting.releases record <VID> --master exports/master/<slug>--publish-master--9x16--rNNN.mp4 --platform instagram --account <creator-ig-handle> --url <post link> --posted-at <ISO time with zone> --posted-by muse|creator|claude`.
  It checks the file's sha256 against its verify.json, adds the row to `<ledgers>/releases.yaml` and writes the Release JSON in `exports/master/releases/`.
- After checking the live post in the in-app browser: `python3 -m tools.posting.releases verify --url <post link>` (add `--status broken` or `under_review` when that is what you saw, for example TikTok's "Content under review").
- Back up the finals to the SSD: `python3 -m tools.posting.releases backup <VID>`. Each released Short lands in `Published/short-form/<date>--<topic>--<short-slug>/` (no slug for a standalone Short project), the full video in `Published/long-form/<date>--<topic>/`. It skips files already there and exits 0 with a message when the drive is unplugged; run it again once it is back.
- Log each post in the manifest under `derivatives_shorts.posted`, plus a line in `memory.md`.
- Bios and links must match everywhere (see the memory note on keeping profiles consistent).
- Fix wrong or dead links directly. Exceptions:
  - the Instagram bio link can only be changed in the phone app;
  - pushes to <creator-site> (repo `<creator-site-repo>`) need the creator, because they deploy live.
