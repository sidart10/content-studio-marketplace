# Sketchnote explainer v1 (long-form, 16:9 and 9:16)

**Target look (the creator, 2026-10-10):** @itsmarceliina-style Instagram sketchnotes: dot-grid paper, small recognizable drawn objects (never boxes or logos), all-caps hand lettering, sparse marker colour, and a page that builds one object per beat while the camera follows and ends on a full zoom-out. Inspiration only, never copied. He found box-and-logo Excalidraw frames flat next to it.

Written 2026-10-12 after the creator reviewed the OpenAI–Hugging Face rough cut v1. His notes:
- "some parts are good animated, some parts are like lazily animated";
- text "overlapping over other text";
- the Hugging Face section was "just writing text on the screen as opposed to building out the penciled animations";
- "everything that you animate should all be put together and make sense in a story".

This grammar extends `sketchnote-9x16-v1.md` (the Short he loved) and the v0 rules in `<brand>/styles/sketchnote-v0/DESIGN.md` to multi-minute explainers in both aspects. The pipeline that enforces it is the `sketchnote-explainer` workflow (`studio-plugin/workflows/sketchnote-explainer.js`, linked from `.claude/workflows/`).

## Story first

1. **A story spine before any page.** The beat plan names:
   - the recurring characters (for example one robot agent, the message board) and how they change across the video;
   - the persisted objects each beat inherits from the one before;
   - the one hero action per beat.

   A page that could be moved to another video unchanged is not part of the story.
2. **Pages hand off.** Each beat starts from the last beat's end state (the same board, the same robot, the same sheet). Use a camera move across one big sheet, or carry an object, rather than a hard reset to blank paper. A hard reset is allowed only at a section break.
3. **Show the process, not a label.** If the line says agents "piled in", draw robots walking into the building one after another. Never write "700 AGENTS PILED IN" next to a static picture. Numbers can be written, but something on screen has to act them out.

## Drawing, not popping

4. **Text is handwritten** with `SK.write` (the pencil glides and the letters reveal), or slammed as a verdict stamp. It never fades or rises in.
5. **Shapes are drawn** with `SK.draw` or `SK.drawSeq` (pen paths: arrows, outlines, paths robots walk, clock hands, ticks, crossings-out). Objects first appear as a pencil ghost (`SK.ghost`) and ink in on their word, or are on screen from frame 0.
6. **At least half of all animated events are drawn or written** (`tools.motion.explainer.check_page` drawn ratio). Each beat needs at least three drawn events.
7. **One drawn thing per spoken idea,** landing within 0.3 s after its word (cue times from the master `timeline.json`).
8. **No static stretch longer than 2.5 s.** If the narration lingers, something keeps drawing: an underline, an arrow, a robot's eyes, a counter.
9. **The page accumulates.** Earlier elements dim (opacity about 0.45) rather than disappear, so the final frame reads as a finished sketchnote.

## Craft (carried over from 9:16 v1)

- Frame 0 is full: the hero is on screen at 0 s.
- One big hero object; scale contrast on the payoff word (punch about 2.7x).
- Easing: expo.out for slams, power3.out for pushes. The camera push stays centred and small (1.00 to 1.04) so nothing crops.
- **Sound (the creator, 2026-10-13):** "the scratchy noise... is so fucking bad", so there is no sound on handwriting or pen strokes, ever (no `pen.wav`, `penclick.mp3`, `whoosh-short.mp3` or `reel-whir.wav`). Sound hits only mark things landing (a stamp slamming, a note sticking, an object arriving, a counter finishing), 9 to 14 dB under the narration, and at most about one every 1.5 s. Log them in `mix-report.json`. `tools.motion.explainer.check_page` fails a page that uses a pen sound.
- Palette: ink black, red for fail, lime highlighter for the one key word, pencil grey for ghosts.
- **A blow-up must read as growth.** On a beat where something "blew up", "exploded" or "grew", the visible area of the hero must not shrink at the landing. On 9:16 a wide object usually ends up cropped to a slice; land that slice at least as tall as the object was in the previous beat (or add a visible scale-up overshoot, for example 1.0 to 1.15 to settle) and let it fill the middle third. If the hand-off needs a smaller slice, collapse back to it later, before the next element arrives. (b08 of the OpenAI–Hugging Face video, 2026-10-13: an 880x340 slice cut from an 800x470 board read as a shrink on "blew".)
- **Strips fade as one group.** When a label written on a paper strip (or any card) clears, the handwriting goes first and the paper follows about 0.1 s later, or both fade as one parent group with the same tween. Never fade the paper faster than its text, or the lettering ghosts over whatever is underneath for a few frames.
- **Retire the pencil before a hold.** The `SK.write` pencil leaves at `t + d + 0.05`. Size the last write so the pencil has gone by the time the closing mark is drawn, so the finished text gets a clean read before any out-move.
- **One pole per prop.** When a character holds a prop on a stick, end the stick at the character's hand (draw a grip over the hand if the art's arms hang) and mask any frame edge or line that runs parallel beside it.

## Layout

| Aspect | Canvas | Safe box | Minimum label | Notes |
|---|---|---|---|---|
| 16:9 | 1920x1080 | x 96–1824, y 54–1026 | 56 px | no captions burned in |
| 9:16 full page | 1080x1920 | art in x 96–984, y 220–1360 | 64 px | caption band y 1380–1580 left empty |
| 9:16 top panel | 1080x960 (over the twin) | critical content in y 220–860 | 64 px | used for split beats |

- Text never sits on text. `tools.motion.explainer.check_page` fails any overlap held across two or more samples. Mark deliberate layering with `data-allow-overlap`.
- Give every text element its own lane. Plan the boxes in the beat brief before writing code.

## Factual and safety rules

- Every number and quote on screen comes from the project's locked script fact notes.
- **Narrative level only.** For security stories, show what happened as behaviour and consequence ("found leaked logins", "unknown security holes", "one server → admin"). Never show exploit steps, vulnerability mechanics, payloads, commands, endpoint names or tool output, on screen or in page code.

## Gates (per beat)

**Lean tier (default since 2026-10-13):**
1. A beat that reuses a banked page pattern goes straight to animation.
2. A new beat gets a brief and one styleframe per aspect.
3. Animate, then `tools.motion.explainer.check_page` must exit 0.
4. One combined reviewer per section scores contact sheets (start, middle and end of each page). A failing beat gets one re-animate, then goes to the creator.

**Full tier (only when the creator asks):** two styleframes per beat, three independent reviewers before and after animating, and up to two re-animate cycles. This is what the OpenAI–Hugging Face video ran: about 330 agents.

Log every page and version in the graphics bank.

## What v2–v5 taught us (OpenAI–Hugging Face explainer, 2026-10-13)

The creator on v5: "This is pretty good. I like it. Everything is great."

**What made the pages work.** In order of impact:
1. A beat plan with a story spine and one hero action per beat, so recurring characters change across the video.
2. Drawing what is said, as pencil build-ups.
3. `tools.motion.explainer.check_page`, which caught most layout faults for free.
4. One independent cut reviewer at the end.

**What the review rounds actually caught.** Most were timing and pipeline faults, not design. Each is now handled in a script; use the script rather than re-reviewing by hand.
- **Word times.** Whisper `-ml 1` word times drift 0.3–1.0 s around pauses. Cue pops, captions and cuts from `tools/audio/narration/align_master.py`, which uses DTW times snapped to voiced onsets, or from the waveform. Never cue from `-ml 1`.
- **Cuts.** A cut must not land after the next line's first sound. That reads as "seeing the first word of that transition" on the wrong shot. The OpenAI–HF assembler snaps cuts back into the preceding pause, and the page holds its first frame for the difference so its drawing stays on cue.
- **Frame drift.** Per-segment rounding and chained `tpad` filters drifted the picture 2–5 frames late. Build segments on the 1/30 s grid with one `tpad` (start, and stop=-1) plus `trim=end_frame`, and assert each segment's frame count.
- **Twin clips.** Slice twin audio at waveform pauses. A clip sliced late starts mid-word, which looks like a repeated word. A clip shorter than its slot plays its tail in reverse rather than freezing.
- **Sound.** No pen or scratch sounds. One stitched voice. Dereverb the PVC master with `tools/audio/narration/dereverb_master.py`.

**Pops in a vertical cold open.** His hair fills the 9:16 width, so notes sit in the band above his head (y 58–438), alternate sides, use a 236x172 doodle and 62 px words, and land about 0.1 s after the word. Two doodles read weakly: "hacked Hugging Face" and "cheated!" with a tick. Draw the verb, not a smiley.
