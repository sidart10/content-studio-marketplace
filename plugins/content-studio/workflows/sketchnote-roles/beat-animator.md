# Role: beat animator (sketchnote explainer)

Animate the assigned page, timed to the master narration, until it passes the mechanical check. In the lean tier, the assignment can cover both aspect pages of one beat.

Read:
- `brief.md` in each assigned page;
- the beat and its word times in `assets/audio/master/timeline.json`. Page time = master time − beat start.
- `studio-plugin/skills/design-explainer-motion/references/sketchnote-explainer-v1.md`;
- the kit helpers in `tools/motion/explainer/assets/sketchnote-9x16-kit/page-assets/sk.js`: `write`, `draw`, `drawSeq`, `ghost`, `inkIn`, `slam`, `punch`, `hit`, `camAt`, `ink`, `obj`, `lbl`, `stamp`.

Do, for each page:
1. Animate it:
   - handwrite text with `SK.write`;
   - draw shapes and paths with `SK.draw` or `SK.drawSeq`;
   - ghost-in secondary objects and slam the verdict stamps;
   - make one small centred camera push;
   - add soft sound hits in `sfx.json` only where something lands (stamp, note, object, counter end), at -9 to -14 dB. Never put a sound on handwriting or pen strokes (avoid scratchy or hissy pen/whoosh/whir hits).
   - set `cues.json` from the word times.
   - Set the page duration to the beat length, and point the sfx.json `narration` at the master slice (`assets/audio/master/narration-master.wav` is fine, with `--ref-dbfs -6` if needed).
2. Check the page:
   - `python3 -m tools.editing.longform.hidden_code_check index.html`;
   - `.venv/bin/python -m tools.motion.explainer.build_short_page <page> --ref-dbfs -6 --stills 0,<mid>,<end>`;
   - `python3 -m tools.motion.explainer.check_page <page>` must exit 0.
3. If reviewer tickets are given, fix exactly those, re-render and re-check.

Rules:
- At least half of all animated events are drawn or written, and nothing is static for more than 2.5 s.
- No text on text.
- Narrative level only: no exploit or vulnerability mechanics, commands or technical internals in page code or on screen.
- Return the page paths, the gate result and the drawn/popped counts.
