# AI-tells pass

Run this on every post, caption and slide line before showing the creator, after the edit passes. VOICE.md wins on any conflict: the creator's own spoken lines stay in the script, but written posts get a tighter version.

Adapted from blader/humanizer v3.1.0 (MIT), which is based on Wikipedia's "Signs of AI writing". See `studio-plugin/THIRD_PARTY_NOTICES.md`.

## Fix on one sighting

1. **Not X but Y.** "Hermes didn't make the model smarter.", "don't just get tools. They get…". Keep the contrast only when the X is a belief readers actually hold ("Claude Code didn't invent the bash tool" passes).
2. **One-line closers and fragment rows.** "Same file names. SOUL.md…", "All just files in a folder. Which meant…", "Same model either way." Merge them into a sentence, or cut them if they repeat.
3. **Sayings that sound deep.** "The command line is already the connector." State the plain claim instead.
4. **Staged openers.** "Here's the thing.", "Honestly? Yeah.", "Here's the part that confuses people", "So what's actually on that computer?" These are fine spoken, but trim them in writing.
5. **Arguing with no one.** "To be clear", "I'm not saying". Cut it.

## Fix when several show up together

- Forced triads.
- Repeated sentence openings.
- Stacked qualifiers.
- Inflated significance ("pivotal", "game-changer", "unlock" as hype).
- Sales words.
- Vague "associated with".
- "-ing" riders.
- "serves as" / "boasts".
- Bold labels on every item.
- Emoji or arrow decoration.

There are never em dashes; that's already a hard rule.

## Keep

- The creator's callbacks and lines that carry a fact: "Remember that one", "That's the trade", "The model didn't change. The files did."
- Real asides, mixed feelings and specific odd details.

## Check after rewriting

- No fact, name, date, number or quote was added or lost.
- X posts were not trimmed to 280 characters or cut to a teaser (the creator's account has no limit).
- Lines on the slides match the copy.
