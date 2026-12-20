---
type: reference
description: The visual-idea pass for Shorts - find the picture for each line before choosing layouts, the visual_idea fields the checker reads, the shared-stage limit, and the named devices to pick from.
tags: [plan-short-visuals, visual-idea, explainer, devices, storyboard, 9x16, shorts]
---

# Visual ideas: a picture per line

Why: Short 1 of the agents series (`VID-YYYY-MM-example`) gave nine graphic beats to one evidence board with one continuous camera. It labelled nouns, the red string carried nothing, and one view held for most of the runtime. The creator called it "so lazyy... mid to poor" (2026-11-14). The method below comes from `<banks>/research/2026-11-14-explainer-visual-storytelling.md` (§3), which has the sources.

## Method (before any layout)

1. **Circle the verb in the line.** "Runs", "hands", "comes back", "writes". The picture acts the verb out; a line with no verb worth acting gets the face or a real artefact, not a diagram.
2. **Write the picture sentence.** One line a viewer could say with the sound off, with a verb: "A typed slip pokes out of the model's mail slot and a hand outside carries it to the files drawer". "The harness ring" is a noun, so it fails.
3. **Pick a named device** that performs the verb: from the style pack's device list (for documentary, `<brand>/styles/documentary-v0-9x16/devices.md`; for Archive Story, `../../compose-archive-story/references/devices.md`) or the research note's catalogue below.
4. **Consider three candidates on hero beats** (the hook picture and the main mechanism) and pick on sound-off clarity first, surprise second.
5. **One concrete case first, then the pull-back.** Follow one real request, file or email through the system, then pull back to show it is the general shape (Bret Victor's ladder). The map is where we arrive, not where we live.
6. Only then choose the layout (`vertical-layouts.md`).

## Rules the plan is checked against

- **A connection is drawn only if something travels along it** within the beat. No static strings or arrows.
- **Labels are a last resort.** Words on screen are proper nouns and stamps of up to three words. If a beat needs a label to make sense, the device is wrong. `device: label` or `card` gets a warning.
- **A new visual idea every 3-5 s** of graphic runtime: a new device or a new state of the scene, not a camera nudge. List those moments in `visual_idea.state_changes_s`; the checker warns past 5 s.
- **Shared stages.** A series map or board may open and close a Short and come back as a hub to *place* what a beat just showed. It is never the stage for every beat. Hub time is at most 25% of the runtime unless each reuse states its own new visual idea. The checker fails one graphic asset that carries more than 2 beats or more than 20 s unless every one of those beats has its own `picture_sentence`, and warns over 25% even then.
- **Show the actor.** When the line says who acts ("the harness runs it"), that actor does it on screen: the hand, the operator, the clerk.
- **The metaphor must be true.** The model has no hands, MCP is not USB-C, the model does not remember between sessions.
- **One metaphor family per Short** (for the agents series: "a 1920s newspaper office that moves paper").
- **Hold the payoff.** Real artefacts arrive when they are used, not up front.

## The `visual_idea` object

Required on every graphic or screen beat (`full-graphic-page`, `full-screen`, `split-graphic-face`, `face-pip-screen`, `text-punch-card`, and `broll-full-bleed` when its asset is made rather than filmed).

| Field | What it holds | Checker |
|---|---|---|
| `picture_sentence` | What the viewer sees happen, with a verb. Unique in the plan. | error if missing, empty or repeated |
| `verb` | The action in the line. | warn if empty |
| `device` | A named device (catalogue number in brackets helps). | warn if empty, or `label` / `card` |
| `sound_off_read` | What the picture explains with the sound off. | warn if empty |
| `candidates` | The alternatives considered (strings). At least 3 on hero beats. | warn on a hero beat with fewer than 3 |
| `hero` | `true` for the hook picture and the main mechanism beat. | |
| `state_changes_s` | Absolute times inside the beat where a new device or scene state lands (not camera moves). | feeds the 5 s idea-gap warning |

## Device catalogue (research note §2, short names)

Connections and flow: 1 courier on the string, 2 pneumatic tube, 3 switchboard operator, 4 note under the door / mail slot, 5 the round trip (out is not back), 6 hand-off, 7 relay / assembly line, 8 light-up route on the map, 9 chain reaction, 10 puppet strings (carefully).
Opening the box: 11 cutaway / x-ray, 12 exploded view, 13 scale jump / zoom-through.
State and quantity: 14 meter filling, 15 before/after morph, 16 split-screen comparison, 17 stamp / verdict, 18 loop wheel, 19 gate / checkpoint.
Characters, anchors and pacing: 20 recurring character, 21 the narrator's hand, 22 visual anchor / real artefact, 23 delayed reveal, 24 ladder: instance, then pattern.
