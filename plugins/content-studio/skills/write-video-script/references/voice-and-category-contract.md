# Voice and category contract

The voice stays the creator's; the category changes the proof, pacing, and beat grammar.

1. Read the creator's voice guide, `<brand>/VOICE.md`, before drafting or editing. It is the canonical voice source: fingerprint, never list, lexicon and tone by format, each backed by recorded evidence. Load `assets/script-category-profiles.json` and use `sid-core` for every script; its principles summarize VOICE.md, and VOICE.md wins any conflict. When the creator accepts or rejects wording at a table read, propose the matching VOICE.md update instead of letting the lesson live only in project memory.
2. Select exactly one category. A category is an editorial contract, not a cosmetic label.
3. Meet that category's required proof and example requirement before drafting the full script.
4. Use hook-bank entries as abstract patterns only. Never reuse a competitor's distinctive wording, sequence, or anecdote.
5. Write `script-packet.json` before `script.md`. It must connect the approved idea, reviewed transcript insights, selected hook pattern, accepted the creator voice evidence, category proof plan, independently verified claims, promise contract, beats, examples, and ending.
6. Show the creator a `script-preview.md` with three original hook variants, one selected variant, one recommended cold open, and one representative body beat. Draft the full script only after the direction is accepted and the choice is recorded as a script decision.
7. Run `python3 -m tools.writing.scripts.validate_script_packet --stage draft` before a full draft.
8. Complete a creator table-read, preserve stumbles and accepted rewrites, and record those decisions. Run `python3 -m tools.writing.scripts.validate_script_packet --stage approval` before script approval.
9. Hash the exact approved `script.md` and preserve that hash in the manifest and `script_lock` decision so later analytics cannot attach to the wrong wording.

## Category choice

- `evidence_led_explainer`: a concept or system needs a clearer model.
- `hands_on_workflow`: the viewer needs repeatable steps and a visible result.
- `field_test_case_study`: the value is what happened under real constraints.
- `comparison_buyer_guide`: the viewer faces a concrete choice.
- `timely_analysis`: a dated change affects a current decision.
- `personal_story`: a true experience carries a transferable lesson.

If two categories appear plausible, choose the one that determines the strongest proof obligation. Record the rejected category in the angle brief.
