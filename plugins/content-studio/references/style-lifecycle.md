---
type: reference
description: What counts as a visual style in the creator's studio (seven layers, one story shape), how a creator's work becomes one (study, trial pack, one trial video, the creator's watch), and how a style is registered so every skill can use it without code changes.
tags: [styles, design-system, style-pack, creator-study, johnny-harris, vox, collage]
---

# Style lifecycle

A style is the whole look of a video, not one graphic. The creator, 2026-10-22: Johnny Harris and Vox are styles of their own,
and every style carries its editing too ("Love editing as well for Vox and Johnny Harris").

## What counts as a style

A look is a style only if it passes all five:

1. It changes the whole video: at least three of look, type, how material is framed, transitions, pacing and sound.
   One effect is a graphic for the library (`make-motion-graphics`), not a style.
2. It has its own **story shape** (below) that no live style already serves better.
3. We can make it with what we have: the twin and the voice clone, real pages and logos, HyperFrames, the kits.
4. You can tell it apart from one still frame.
5. The creator would use it more than once a month.

## Story shape picks the style

Any style fits any topic, Short or long-form; the shape of the story decides.

| Shape | The story is | Style |
|---|---|---|
| mechanism | how something works | sketchnote |
| news | what shipped, a demo, a comparison | editorial |
| sequence | this, then this, then this (a history, a timeline) | collage |
| narrative | one protagonist, a bet or crisis, a turn and a payoff (an origin story); unlike sequence it has a hero and a climax and loops to its cold open | archive-story (Hex Creatives) |
| network | who connects to whom, on one map or board | documentary (Johnny Harris) |
| argument | a claim, its evidence, a chart | vox |
| footage | the film carries itself (family, travel) | vlog |

## The seven layers

A full style answers all seven in its pack's DESIGN.md (a `## The seven layers` table) and lists the done ones in
`layers_done:`. A layer may point at where it is already set (a skill reference, `shorts-profile.md`), but "channel
default" does not count as done for a style that claims its own edit.

| Layer | What it fixes |
|---|---|
| job | which videos, by story shape |
| look | background and texture, palette, grain (`tokens.json`) |
| type | fonts, sizes, captions |
| graphics | the graphics it uses, each with its measured recipe |
| edit | shot lengths, cut types, transitions, camera moves, how often it comes back to the creator |
| presenter | how the creator appears (twin, cut-out, full frame) and how often |
| sound | music style, hits, level under the voice |

## From a creator to a style

The Rituraj Das study became `collage-v0-9x16` this way (`<banks>/research/creator-studies/2026-10-rituraj-das/`).

1. **Study 3-4 of the creator's videos** in `<banks>/research/creator-studies/<yyyy-mm>-<slug>/`.
   `study-reference-video` reads each video's whole edit (free, local); `research-creator-content`
   `tools.research.references.edit_forensics` finds what repeats across them. One top-level `findings.md` covers the seven layers with
   measured numbers.
2. **Measure the 3-5 signature effects** with `reverse-engineer-motion` and rebuild each until its claims pass. Budget:
   $10 per style (creator note, 2026-10-22), inside the $40 a month motion-study cap; ask before going over.
3. **Move the look onto the creator's brand.** Black and blue, no brown or beige (`<brand>/DESIGN.md`). The grammar
   carries over; the creator's palette and footage do not. Two or three styleframe directions; the creator picks one.
4. **Write the trial pack** under `<brand>/styles/<style>-v0-<9x16|16x9>/`:
   `DESIGN.md` with the frontmatter below and the seven-layer table, `tokens.json` with a `canvas.full` of the right
   size (without it the graphics tool treats the pack as 1920x1080). Move any builder into `tools/motion/runtime/`
   before a second video uses it.
5. **One trial video or section**, then the creator's full watch.
6. **Approve** (`status: approved`, his words in the file) **or archive** (move under `styles/_archive/` and add a
   line to `<brand>/rejected.md`).

## Changing a kit

An approved kit changes in small, visible rounds, so the style stays itself.

- **Sort each change into one of three groups first:**
  - *safe:* a fix, a clearer rule, a new move added to the moves menu, a pitfall written down;
  - *changes the style's character:* the palette, the type, the camera grammar, the signature move, the pace. The creator
    decides each one;
  - *can't change:* the style's job and its story shape. Changing those makes a new style: start a new `-vN` pack or
    a new style, as above.
- **At most five changes per round, and at most one signature move swapped.**
- **Show first:** a styleframe of the changed kit next to the same frame in the current kit, before anything else is
  built on it.
- Each kit's `DESIGN.md` carries **Not this**, a **camera grammar** table, a **moves menu**, the **pitfalls of the
  medium**, a **variation space** (three structures, openings and endings far from its first video) and **sound**.
  Values stay in `tokens.json` and the profiles (`DIRECTOR.md` §0).

## Registering a style

`tools/motion/styles.py` reads every pack's frontmatter. A new folder with this frontmatter is the whole
registration: the Short validators (`tools.writing.scripts.validate_short_script`, `tools.planning.visuals.check_visual_plan`) accept its style word once it
has a 9:16 pack, and `tools.motion.mmg` maps a manifest's `visual_style` to its pack.

```yaml
style: documentary          # the word scripts, plans and manifests use
name: Paper Atlas           # what the creator calls it
aliases: [johnny harris, jh, atlas]
status: trial
job: ...
story_shape: network
inspired_by: [Johnny Harris]
layers_done: [job, look, graphics]
```

- Folder names keep `-vN` and the aspect (`-9x16`, `-16x9`): the router and the probe read the shape from the name.
- Never rename a pack folder that finished graphics already pin (`spec.json` `style.pack`); change `name:` instead.
- Archive under the full folder name with its aspect. A bare `<word>-vN` under `_archive/` that `rejected.md` points to
  bans `<word>` in every graphics request; `python3 -m tools.motion.styles check` catches it.

```bash
python3 -m tools.motion.styles list
python3 -m tools.motion.styles resolve johnny harris
python3 -m tools.motion.styles check
```
