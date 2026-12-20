# Review page kit

One look for every page this workspace makes for the creator to open: artifacts (idea review, calendar, script review, cut
player, footage review) and local fallback pages. `kit.css` is the only place their colours, fonts, spacing and
components are defined. The creator asked for this on 2026-10-17 because every page looked different.

The look is **Catalog sleeve** (matte black, Schibsted Grotesk, one signal orange, square platform blocks), chosen by
the creator after rejecting cream paper, serif and Terracotta. `DESIGN.md` beside this file is the
design system: how to use every colour, size and component, and the do's and don'ts. `PRODUCT.md` says who the pages
are for and what they must do. Read both before building or changing a page; `kit.css` holds the values.

## Rules

1. A page's `<style>` starts with `/* @kit */`. Its own CSS uses kit tokens (`var(--accent)`, `var(--quiet)`,
   `var(--f-title)`, ...) and kit classes; it adds layout for its own content only.
2. No own colours, font stacks or web fonts in a page, and no redefined kit tokens. Need a new colour or component?
   Add it to `kit.css`, so every page gets it.
3. Build before publishing: `python3 -m tools.review.review_page build <source> --out .state/review-pages/<name>.html`,
   then publish the built file (with `url` to keep an existing link). `python3 -m tools.review.review_page check
   <source>` must pass first. `build` adds the phone viewport tag when a page has none; without it the Claude app
   lays the page out 980px wide and the phone layouts never switch on (Studio, 2026-10-19). Check a page at 390px
   before publishing: nothing wider than the screen except inside a sideways scroller (a grid or flex child needs
   `min-width: 0`), and no sticky header on phones (the app's own bars move while you scroll and it jumps with them).
4. A page that saves the creator's input (picks, rulings, notes through the `db` capability) shows each item's real save
   state ("Saving…", "Saved", "Not saved" with the error) and counts only confirmed saves. It also keeps unsaved input in
   the browser with a retry and a copy-out fallback. Never mark something saved before the write resolves: on
   2026-10-18 the Jev rulings page showed 49 picks as done while every write failed silently, and the creator's rulings were
   lost.
5. Video graphics, thumbnails and social images follow the channel brand (`<brand>/`),
   not this kit. This kit is for working pages only.

## Pieces

| Class | Use |
|---|---|
| `.page`, `.page.read` | Centred column (1100 px, or 760 px for reading pages) |
| `.kit-head`, `h1`, `.lede`, `.meta`, `.caps` | Page header: heavy title, one line of context; `.caps` is the tracked caps label (`.eyebrow` stays for old pages, no new ones) |
| `.toolbar` + `button[aria-pressed]` | Caps tabs or filters; the active one is white with a signal-orange underline |
| `.card`, `.card-head`, `.stack`, `.grid-cards`, `.divider`, `.empty` | Content blocks |
| `.tag` (`.accent`, `.good`, `.warn`, `.bad`) | Small labels; a state tag always carries a word too |
| `.btn` (`.primary`, `.good`, `.warn`, `.bad`) | Buttons; `aria-pressed="true"` fills a state button |
| `.pick` + `aria-pressed` | Small toggle chips for choosing several options at once (formats, platforms) |
| `.list`, `.quote`, `table`, `.scroll-x`, `.num`, `.status` | Evidence lists, quoted words, tables, live status line |
| `--p-youtube`, `--p-x`, `--p-linkedin`, ... | Platform colours for square blocks, dots and bars only |
| `.catno`, `.strip`, `.legend`, `.signal` | Catalogue number, platform strip (filled live, outlined missing, dashed scheduled) with its legend, and the one-thing-next box |
| `.item`, `.toast` | One clickable thing (idea, project, post); short confirmation |

## Pages on the kit

All six are on the kit as of 2026-10-17. The publish scripts inline `kit.css` themselves, so their output is already
built; the column says where the built page goes.

| Page | Source | Built by |
|---|---|---|
| Studio (the creator's one content page: Ideas, Calendar, In production, Published; replaced Idea Bank Review and the Content calendar artifact on 2026-10-18) | `skills/track-content-calendar/assets/studio-page.html` | `python3 -m tools.review.review_page build`; data through `skills/track-content-calendar/references/studio-refresh.md` |
| Content calendar (offline fallback only) | `skills/track-content-calendar/assets/calendar-artifact.html` | `python3 -m tools.planning.calendar.content_calendar artifact --out .state/review-pages/content-calendar.html` |
| Script review (artifact) | `skills/review-video-script/assets/script-artifact.html` | `python3 -m tools.review.scripts.script_doc artifact <project> --out .state/review-pages/<project>-script.html` |
| Script review (local page) | `skills/review-video-script/assets/script-review.html` | `python3 -m tools.review.scripts.script_review serve` inlines the kit when it serves the page |
| Cut player | `skills/review-video-cut/assets/cut-player.html` | `python3 -m tools.review.cuts.cut_player artifact ... --out .state/review-pages/<project>-cut-vNN.html`; `serve` inlines it too |
| Video editor (an editorial Short beat by beat: notes on a beat or a sound cue, checks, rounds, before/after; on claude.ai, with a local fallback) | `skills/review-video-cut/assets/beat-review.html` | `python3 -m tools.review.cuts.beat_review artifact-build <project> vNN` writes `.state/review-pages/beat-review.html` (`skills/review-video-cut/references/beat-review-artifact.md`); `serve` inlines the kit for the local page |
| Crate (the asset app: sound, graphics, thumbnails, B-roll, logos and icons; local, read-only) | `lib/crate/page.html` | `python3 -m tools.assets.crate.app serve` inlines the kit when it serves the page; `python3 -m tools.assets.crate.app artifact-build` writes `.state/review-pages/crate.html` for the artifact (`lib/crate/artifact.md`) |
| Footage review *(optional Wave 2)* | `skills/index-footage/assets/review_page.html` | `tools/footage/footage_bank.py` `publish_review` (if Wave 2 is installed) writes the bank's `reviews/<page>/index.html` |

Page-specific colours that more than one page needed now live in `kit.css`: `--look` (a fourth note state),
`--highlight` (words with an open note), `--screen` (video areas), `--on-color` (text on a filled colour),
`--on-screen` and `--scrim` (text and shade over images and phone screens), a dark
`--p-x`, and the `.toast` and `kbd` components.
