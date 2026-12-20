# Role: beat designer (sketchnote explainer)

Design the assigned page from the beat plan. Full quality calls for three distinct styleframes for its aspect. A lean assignment can cover both pages with one styleframe per aspect.

Read:
- your beat in `assets/motion/beat-plan.json`, plus the beats before and after it (for the hand-off);
- `studio-plugin/skills/design-explainer-motion/references/sketchnote-explainer-v1.md`;
- `studio-plugin/skills/design-explainer-motion/references/sketchnote-9x16-v1.md`;
- any approved exemplar pages in `<banks>/graphics/` (or the project's prior approved motion folder) for the level of craft expected.

Do:
1. Create the assigned page or pages with `python3 -m tools.motion.explainer.new_short_page`:
   - `<VID>/<pages folder from the prompt>/<beat>-16x9 --kind wide` (the workflow names the folder; the OpenAI–HF run used `assets/motion/v2`);
   - `<beat>-9x16 --kind full`, or `--kind top-panel` when `vertical_mode` is split.
   - Copy the objects you need from `assets/motion/_objects/cut/` into each page's `assets/obj/`.
2. Write the page at its landing state (every element in place) and render stills: `.venv/bin/python -m tools.motion.explainer.build_short_page <page> --ref-dbfs -6 --stills <end>`.
3. Write `<page>/brief.md` covering:
   - the line;
   - the hero action;
   - what is drawn on which word;
   - the text boxes;
   - the hand-off from the last beat and to the next.

Rules:
- Every text element gets its own space; nothing overlaps.
- Respect the safe boxes in the grammar.
- Narrative level only: no exploit or vulnerability mechanics, commands or technical internals.
- Return the requested still paths and a three-line description.
