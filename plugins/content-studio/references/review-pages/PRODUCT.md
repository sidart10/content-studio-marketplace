# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

One user: the creator, a solo creator who makes AI videos, Shorts and posts with the help of this content agent. He opens
these pages between other work, on a Mac (claude.ai artifacts in the Claude desktop app, sometimes Chrome) and on his
phone. He is scanning for "what's next, what's stuck, what did well", deciding on ideas and drafts, and leaving notes.
He is not a designer; he judges by whether a page feels clear, quick and his own, and he says so bluntly.

## Product Purpose

The working pages are the agent's side of the conversation: everything the agent builds for the creator to look at, decide on
or annotate. They are tools, not marketing. Success is that the creator can open any of them, understand the state in seconds,
act (pick, approve, note, schedule) without hunting, and trust that what he did was saved.

## Positioning

One system across every page the agent makes, so a calendar, a script review and a cut player feel like one product
built for one person's content operation, not a set of separate generated pages.

## Operating Context

Pages on the system (sources in `studio-plugin/references/review-pages/README.md`):

- **Studio** (one permanent artifact): Ideas, Calendar, In production, Published, Analytics. Reads live data written
  by the agent; the creator marks lanes, verdicts and posts.
- **Script review**: the locked or draft script with comments per line.
- **Cut player**: a review render with timed notes.
- **Footage review**: shoot frames and clips to confirm.
- **Post batch pages**: the week's written drafts in full, with picks keyed by draft revision.
- Content calendar fallback page.

Assets (sounds, graphics, thumbnails, B-roll, logos) are browsed in **Crate**, the read-only asset app on the same kit
(`tools/assets/crate/`), never a new page.

Data arrives as cards of single things: an idea, a project, a post, a note, a clip. Platforms (YouTube, Shorts,
Instagram, TikTok, X, LinkedIn) recur everywhere.

## Capabilities and Constraints

- Every page is one self-contained HTML file. `kit.css` is inlined by `tools.review.review_page build`; a
  page's own CSS may only use kit tokens and classes (`python3 -m tools.review.review_page check` fails hex colours and own fonts).
- Artifact rules: web fonts only from Google Fonts, scripts only from the allowed CDNs with pinned versions; layout must
  work at phone width with a 16px gutter. The look is dark only (the Catalog sleeve's matte black); there is no light
  theme.
- Pages that save input show each item's real save state (Saving, Saved, Not saved) and count only confirmed saves.
- State is never colour alone: every state carries a word.
- Platform colours appear only as square blocks, square dots and bar fills, never as text colour.
- Images of the creator shown as usable come only from the likeness ledger "yes" set.

## Brand Commitments

- The working pages have their own interface look, the **Catalog sleeve** the creator picked on 2026-10-18 ("Whichever this
  design was, I like this one"): a Factory Records style catalogue on matte black #0c0c0c, white type, one signal orange
  #ff5a1f only for next, selected and new, Schibsted Grotesk for everything, small tracked caps labels, square corners
  (4px at most), platform colours as square blocks, and the catalogue row (number, title, platform strip, views) as its
  signature. Values live in `kit.css` and their use in `DESIGN.md` beside this file; a page never brings its own
  palette or fonts.
- The video brand
  (`<brand>/DESIGN.md`: cream paper, Newsreader, Inter, Terracotta) is for
  videos, thumbnails and social graphics only. On 2026-10-18 the creator rejected that look for his pages: cream background,
  serif titles, the rust accent, and the airy, generic feel all failed.
- Plain words in the interface, written the way the creator talks: no jargon, no hype.
- **Show design options as real screenshots.** When the creator chooses between looks or layouts, send rendered screenshots of
  each option at real size, filled with real data. Impeccable's picker skeleton previews drew blank on 2026-10-18 and
  he never saw the first hand.

## Evidence on Hand

Real data only: idea bank, content calendar, releases bank (posts and metrics), project manifests, thumbnails and
covers on disk. Never invent numbers, posts or ideas for a page the creator uses; sample pages say they are samples.

## Product Principles

1. State first: what's next, what's stuck and what's done are readable before anything else.
2. One thing, one card: every idea, post or project is its own clickable item that opens to its detail.
3. Same parts everywhere: a button, tag, card or save state looks and behaves the same on every page.
4. Dense but calm: show a lot without shouting; colour does jobs (state, platform, selection), not decoration.
5. Saved means saved.

## Accessibility & Inclusion

WCAG AA contrast for text in both themes, visible keyboard focus, 44px touch targets on phone, reduced-motion respected.
