---
name: Working pages (Catalog sleeve)
description: The one interface look for every page the content agent builds for the creator: matte black, white type, one signal orange, square platform blocks.
colors:
  ground: "#0c0c0c"
  surface: "#161616"
  field: "#1c1c1c"
  hairline: "#2a2a2a"
  hairline-strong: "#444444"
  ink: "#f2f2f2"
  quiet: "#8f8f8f"
  signal: "#ff5a1f"
  signal-soft: "#2c1710"
  good: "#4ccf7f"
  warn: "#f2b33d"
  bad: "#ff5d5d"
  look: "#b49cff"
  p-youtube: "#ff3b30"
  p-shorts: "#ff7a3d"
  p-instagram: "#d63aa0"
  p-tiktok: "#22c3b5"
  p-x: "#f2f2f2"
  p-linkedin: "#3d7cff"
typography:
  catalogue-number:
    fontFamily: "Schibsted Grotesk, -apple-system, sans-serif"
    fontSize: "34px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.02em"
  page-title:
    fontFamily: "Schibsted Grotesk, -apple-system, sans-serif"
    fontSize: "28px"
    fontWeight: 800
    lineHeight: 1.1
    letterSpacing: "-0.02em"
  section-title:
    fontFamily: "Schibsted Grotesk, -apple-system, sans-serif"
    fontSize: "20px"
    fontWeight: 700
    lineHeight: 1.2
  item-title:
    fontFamily: "Schibsted Grotesk, -apple-system, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.3
  body:
    fontFamily: "Schibsted Grotesk, -apple-system, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.5
  caps-label:
    fontFamily: "Schibsted Grotesk, -apple-system, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "0.14em"
rounded:
  none: "0px"
  sm: "2px"
  card: "4px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "16px"
  xl: "24px"
  xxl: "32px"
components:
  tab:
    textColor: "{colors.quiet}"
    typography: "{typography.caps-label}"
    padding: "10px 0 8px"
  tab-active:
    textColor: "{colors.ink}"
  button:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    typography: "{typography.caps-label}"
    rounded: "{rounded.sm}"
    padding: "11px 14px"
  button-primary:
    backgroundColor: "{colors.signal}"
    textColor: "{colors.ground}"
    rounded: "{rounded.sm}"
    padding: "11px 14px"
  item:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "12px"
  tag:
    textColor: "{colors.quiet}"
    rounded: "{rounded.sm}"
    padding: "5px 7px"
  signal-box:
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "14px 16px"
---

# Design System: Working pages (Catalog sleeve)

Source of truth for values is `kit.css` beside this file; this file says how to use them. Every working page
(Studio, script review, cut player, footage review, the calendar fallback, post batch pages) inlines `kit.css` through
`tools.review.review_page build` and adds layout only. Video graphics, thumbnails and social images follow the
channel brand (`<brand>/DESIGN.md`), never this file.

## Overview

The creator chose this look on 2026-10-18 from Impeccable's direction rounds, after rejecting the cream paper, Newsreader
serif and Terracotta kit ("everything about it is not good") and two other hands. The world is a Factory Records style
catalogue: everything the creator makes is an entry with a catalogue number, a name, a strip of platform colour blocks and a
number, on matte black. It is a working tool first: standard tabs, buttons, tables and drawers; the world shows only in
the palette, the one type family, the density and one signature move, the catalogue row.

Key characteristics: dark matte ground, flat surfaces separated by hairlines, white type, one signal colour used
sparingly, square corners, small tracked caps for labels, big heavy numerals for identifiers and counts.

## Colors

### Primary
- **Signal** (`--accent`, #ff5a1f): what's next, what's selected, what's new. The active tab underline, the "Next
  release" box outline, the today marker, focus rings, "New" on an entry with no numbers yet, the primary button.
  Nothing else.

### Neutral
- **Ground** (`--bg`, #0c0c0c), **Surface** (`--card`, #161616) for cards and hover rows, **Field** (`--field`,
  #1c1c1c) for inputs and filled chips.
- **Hairline** (`--line`, #2a2a2a) separates; **Hairline strong** (`--line-strong`, #444444) outlines controls and
  empty strip blocks.
- **Ink** (`--ink`, #f2f2f2) for text and numbers; **Quiet** (`--quiet`, #8f8f8f) for secondary text and labels.

### State and platform
- Good, warn, bad and look are for state tags and buttons, always with a word.
- Platform colours (`--p-*`) appear only as square blocks, square dots and bar fills, never as text colour.

### Named Rules
- **The one signal rule.** One orange thing per region at most. If two things want orange, one of them is not next.
- **Charts are white.** Lines and points in ink; colour in a chart only when it is a platform series.

## Typography

One family, Schibsted Grotesk, for everything (`--f-title`, `--f-body` and `--f-mono` all resolve to it).

### Hierarchy
- Catalogue number: 800, 34px (28px on phone).
- Page title: 800, 28px. Section title: 700, 20px. Item title: 600, 16px.
- Body: 400, 14px, 1.5. Secondary lines: 12.5px quiet.
- Caps label: 600, 11px, tracked 0.14em, uppercase, quiet. Used for tabs, column and table heads, field labels, the
  wordmark line.

### Named Rules
- **Tabular figures on numbers only.** Put `.num` or `td.n` on number cells. This face's tabular feature also widens
  commas and colons, so never set it on a whole page or a text line (it made "live , where ," on 2026-10-18).
- **No monospace.** Labels are tracked caps, not a code font.

## Layout

Page column up to 1240px (780px for reading pages), 16px side gutter. Lists are rows separated by hairlines rather than
stacks of boxes. A working view puts the main list left and the "what's next" column (340px) right; under 960px the
side column drops below. Phone at 375px: tabs scroll sideways, catalogue rows wrap their strip under the title, every
control is at least 44px tall.

## Elevation & Depth

Flat. Surfaces are separated by hairlines and a one-step lighter surface, never shadows. The only shadow (`--shadow`) is
for things that float above the page: the drawer and the toast.

## Shapes

Square world: 4px for cards and panels, 2px for items, controls, tags and blocks, 0 for tabs. No pills, no circles
(platform dots are squares too).

## Components

### Navigation
Tabs in caps labels with a count, quiet at rest, ink with a 2px signal underline when active. No filled pill tabs.

### Buttons
Caps label, 2px corners, hairline-strong outline, transparent fill; hover outlines in ink. Primary fills with signal
and inverts to ink on hover. State buttons use the soft state colour and fill when pressed.

### Chips (calendar)
Posted: filled field. Scheduled: solid hairline-strong outline. Planned slot: dashed outline. Each has a legend.

### Cards / Containers
`.card` for a section block, `.item` for one thing that opens on click (idea, project, post). Hover lifts the surface
one step and strengthens the border. Never nest cards.

### Inputs / Fields
Field fill, hairline border, signal border on focus. Notes fields have no border until hovered.

### Catalogue row (signature)
`.sleeve` in Studio Published: catalogue number (`.catno`, VID / SHT / PST + a two-digit sequence by first post date,
with the date under it), title and kind, the platform `.strip` (YouTube, Instagram, TikTok, X, LinkedIn; filled =
live, outlined = not there yet, dashed = scheduled) and views. Always followed by a `.legend`. Any page listing videos
or posts across platforms uses this row.

### Platform rows
`.prow` in Analytics: a square platform block, the name with a quiet second line, a big number right, and either a
change line (followers) or a thin bar (views). Every platform gets a row, with "Not read yet" when there is no count.

### Idea rows
`.idea-row` in Ideas: the priority score sits in the catalogue-number slot with "of 100" and a bar under it (creator note, 2026-10-18: a bare number read as the list position), then title, why, and tags. The view header says what the number means. Lists sit on the
ground with hairlines, under a 2px ink rule per column; no boxes. "Suggested first" is a white outlined tag
(`.tag.strong`), not orange, because many ideas carry it at once.

### Sections
Working views divide into sections with a caps title over a strong hairline (`.ana-sec`), never cards. Two short
sections may sit side by side, aligned to the top; a long one gets the full width.

### Signal box
`.signal`: the single next thing, outlined in signal, with a caps label, a bold title and a caps meta line.

## Do's and Don'ts

### Do:
- Do use the catalogue row wherever a list of videos or posts shows where each one is live.
- Do keep the orange for next, selected and new only.
- Do give every state a word as well as a colour.
- Do build with `python3 -m tools.review.review_page build` and pass `python3 -m tools.review.review_page check` before publishing.

### Don't:
- Don't bring back cream paper, a serif, the rust accent or round pill tabs: the creator rejected them on 2026-10-18.
- Don't add colours or fonts in a page; add them to `kit.css` and this file.
- Don't use shadows for cards, rounded corners above 4px, or monospace for labels.
- Don't put a caps label above a heading as decoration; a label names a column, a field or a list.
