---
name: social-humanize
description: Clean any written draft before the creator sees it - captions, X and LinkedIn posts, comment replies, comments on other people's posts, DMs, story text. Strips invisible characters and curly quotes automatically (tools/writing/clean_text.py), reports dashes, stock words and AI-sounding sentence shapes for a hand rewrite, runs the AI-tells pass, and can score a draft on five local heuristics (tools/writing/check_text.py, a second opinion, never a gate). Use when the creator says humanize, de-slop, "does this sound like AI", "remove the em dashes", or as the last step of social-reply, social-comment, social-dm, social-story and social-derivatives drafts. Do not use to write the draft (those skills), to edit a long-form or Short script's wording (write-video-script, write-short-script; the creator's script lines are his), or to post anything.
---

# Social Humanize

Run tool commands from the checkout root. Packaged Python entry points use `python3 -m tools.<family>.<module>`. Repository paths begin with `tools/`, `studio-plugin/` or `workspace/`; other reference links are relative to this skill. Follow the approval and privacy gates below.

The last pass on anything the creator will post in writing. It removes what a keyboard never types and points at what reads machine-written; the rewrite itself is judgment, done by hand, keeping the creator's words.

## Steps

1. **Clean.** `python3 -m tools.writing.clean_text <draft> --in-place` (or `-o`, or `-` for stdin). Only invisible characters (zero-width spaces, word joiners, soft hyphens, BOMs, Unicode tag characters, hard spaces) and curly quotes / the ellipsis character change automatically. URLs are never touched.
2. **Rewrite what it reports**, by hand:
   - **Dashes:** the creator never uses em or en dashes in copy (VOICE.md "Never"). Rewrite the sentence; don't just swap in a comma.
   - **Stock words and phrases** (`references/social-lexicon.json` in the plugin root): each hit shows a plainer option. Use it only when it keeps the meaning. The creator keeps the real term and explains it (VOICE.md fingerprint 2): "harness", "context", "agent" and product names stay.
   - **Sentence shapes:** "it's not just X, it's Y", rule-of-three lists, "The result?", staged reveals, emoji bullets, reflex follow-bait. Say the one thing meant.
   - `--spoken` skips the written-only items (a Short may say "follow for more"; a caption may not, post-formats README rule 9).
3. **AI-tells pass:** `../social-derivatives/references/ai-tells.md`. Fix-on-sight patterns first, then the ones that only matter in clusters. Then check that no fact was added or lost.
4. **Captions and posts:** `python3 -m tools.packaging.social.lint_caption <file> --platform instagram|linkedin|x|tiktok|youtube` shows what the feed shows before "more". It checks one ask, no hashtags, no dashes, no invisible characters, and links the platform can't click. Fix every FIX; decide each warning out loud.
5. **Optional score:** `python3 -m tools.writing.check_text <draft>` (or `before after`). It gives five 0-100 heuristics (sentence variety, specificity, stock-word density, typographic fingerprint, voice). It is not GPTZero or any detector and promises no verdict. Use it to find the weakest signal, never as a pass/fail, and never tell the creator a draft is "undetectable".
6. Show the creator the cleaned draft, with one line on what changed. Never the score alone.

## Rules

- Nothing is replaced with a "plainer" word automatically. The source tool turned "harness" into "use"; that is why the lexicon here is report-only.
- Keep the creator's callbacks, jokes and spoken rhythm (`VOICE.md`). A deadpan line they wrote is not a tell.
- Two rounds is normal. If a draft needs five, it was written by formula; write a new draft instead.
- Edit `references/social-lexicon.json` when the creator uses a word the lexicon reports (record the removal in its `note`).

## Files

- `tools.writing.clean_text`: the automatic passes plus the report. `--self-test`.
- `tools.writing.check_text`: the five-check score.
- `tools/writing/posts/social_text.py`: shared code (`clean`, `strip_invisible`, `lint_caption`, `post_body`), also used by `tools.packaging.social.build_post_captions` and `tools.writing.posts.standalone_post`.
- `../../references/social-lexicon.json`: the report-only lexicon.

Adapted from `ig-human` in Jakeschincariol/instagram-agent-skill (MIT); see `studio-plugin/THIRD_PARTY_NOTICES.md`.
