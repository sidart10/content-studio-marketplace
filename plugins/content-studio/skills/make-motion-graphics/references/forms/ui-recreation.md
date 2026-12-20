# UI recreation

A product's real interface rebuilt as live parts so it can animate: a settings screen that changes state, a cursor
clicking "Share".

- **Status:** `recipe-only`. Nothing in the studio builds it today; the screen-evidence contract
  (`tools/assets/broll/validate_screen_evidence_scene.py`: zoom, focus, cursor, annotation and redaction
  states) is the closest existing piece.
- **Renderer:** HyperFrames.
- **Default style:** `editorial-v1-9x16`. The UI keeps the product's own colours and type; the pack sets the frame
  around it.
- **Placement:** full-frame, or a sub-composition in an editorial Short.
- **Use only when a real recording cannot show it.** The creator's default is the real screen: on the memory video
  (`v31-memory-settings`, logged in the graphics bank 2026-10-12) he said "also you have claude for chrome you can technically go sent record the
  screen please drive it and record the memory files". A screen
  recording through `gather-broll` comes first; a recreation is for what a recording cannot do (an exact zoom path,
  a redaction, a state that is hard to reach).

## Viewer jobs

- **Show how:** where the control is and what happens when you use it.
- **Prove:** this is the real product's screen, not a mock-up.

## Variants

| Variant | Shows |
|---|---|
| `ui` (default) | the rebuilt screen changing state on cue (a toggle, a panel opening, a value updating) |
| `cursor-demo` | an oversized cursor that travels, clicks a control and the screen responds |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - component `browser-device-stage`: app surface in browser, window or phone chrome, with a slot for the rebuilt UI.
  - component `device-frame-stage`: a phone or tablet mock-up as a scene prop with a screen slot.
  - component `ui-focus-zoom`: establish the whole surface, then zoom and pan to the anchored region on cue.
  - component `cursor-zoom-follow`: screen-recording style auto-zoom toward each upcoming click. A real capture's click log (`tools/assets/broll/screen_record.py`, `<id>.cursor.json`, normalised t/x/y) can drive its click times and targets; `tools/editing/vertical/cursor_zoom.py` gives the zoom regions within the camera budget.
  - component `oversized-cursor`: the macOS arrow at 3.5x lands its tip on one control and clicks it.
  - component `press-ripple`: a cursor arrives, presses a target and releases with a small ripple.
  - component `cursor-text-select`: an I-beam drags a selection across a phrase.
  - component `settings-toggle-flow`: preference rows with toggles and active-state feedback.
  - component `agent-cursor`: an agent's cursor typing and clicking each step (for agent demos only).
- Avoid: blocks `ios26-liquid-glass`, `macos-tahoe-liquid-glass`, `vfx-iphone-device` (generic 3D device showcases,
  glass effects), component `dart-cursor` (flies in from depth with squash), blocks `app-showcase`,
  `vpn-youtube-spot` (stock-style promos).
- Read: `~/.claude/skills/hyperframes-animation/blueprints/cursor-ui-demo.md`, the rules `cursor-click-ripple.md`,
  `coordinate-target-zoom.md` and `camera-cursor-tracking.md`, and `~/.claude/skills/motion-graphics/categories/webpage/module.md`
  (anchor to real element positions measured from the captured DOM).

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| The real page or app | `tools/assets/broll/capture_page.py` (DOM and screenshots) or a screen recording | copy, colours and layout from the capture; the logo from the logo kit or traced to SVG; no stock UI kits |
| Click targets | measured boxes from the captured DOM (`getBoundingClientRect`) or OCR (`tools.editing.editorial.find_text_boxes`) | never eyeballed coordinates |
| Personal data | redaction states from the screen-evidence contract | no account details, keys or private names on screen |
| Cues | the spoken words | each click lands on its word |

## Beats

Establish the surface (one settle, 0.4 s `expo.out`), then per step: cursor travels (0.5 to 0.8 s, `power2.inOut`),
presses on the word (`landsOnCue`), the UI responds within 2 frames, the camera zooms to the change (`power3.inOut`,
at most 2x) and holds. One action per spoken step.

- **Screens change on the phrase:** split the narration into phrases from the aligned words and land each screen or state on its phrase (craft-canon §4.1). Zooms follow the camera budget (craft-canon §5).
- **One shape through every state** (a launch-film variant): a single UI element morphs from state to state (button to panel to card to result), driven by the cursor and timed to music, instead of cutting between screens. Use it when the steps are one continuous flow; every frame is computed from time. (Examples by slug in `../prompt-patterns.md`.)

## Camera

The camera follows intent, not every cursor wiggle: zoom to where the next action happens, hold while it happens,
pull back only to show the result.

## Sound

One soft click per press (`click-soft.mp3`), 9 to 14 dB under the voice. No typing loops under the voice.

## Default assertions (until `assets/forms/ui-recreation/` exists)

- L2: UI text at least 64 px on 9:16 after zoom (zoom to about 2x on the key line); nothing covers the target;
  caption band clear.
- L3: each press `landsOnCue` within 0.1 s; `reaches`: the cursor tip is on the target's centre within 4 px when it
  clicks; `before`: the zoom settles before the press; `staysInFrame` for the cursor; `keepsMoving` with
  `maxStaticSec` 2.5.

## Knobs the creator may tweak

Which steps are shown, cursor size, zoom level, hold per step, light or dark theme as captured.

## Approved examples

None yet. The nearest approved real-material pieces are the editorial page zooms (`VID-YYYY-MM-example /
editorial-short`, `VID-YYYY-MM-example / editorial-short`).

## Rejects (the creator's words)

- 2026-07-20, Core Video Kit review, VD-004 screen demo: "what even is this????"
- 2026-07-22, Codex video: the motion-led "Dispatch Rail" direction was rejected; he wanted his real video and screen
  kept visible.
- The anshuffle-style phone UI frames were never built and are moot after the clean-object rejection (2026-10-12).

## Current tools

- `tools/assets/broll/capture_page.py` (captures), `tools/editing/editorial/find_text_boxes.py` (OCR),
  `tools/assets/broll/validate_screen_evidence_scene.py` (screen-evidence states).
