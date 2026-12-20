# Recipe: decoded, every detail you missed

Status: **trial**. Its first carousel goes to the creator for review; it becomes approved only when he approves it.

Why it might work: one famous artifact taken apart detail by detail, so the reader keeps swiping to see the next crop (impact's "every detail you missed" carousels in the 2026-11 research). Teardown recipe R7.

## Use for

Something many people have seen or heard of but few have read closely: a landmark paper, a keynote slide, a famous memo, a launch page, a filing. The artifact must be real and reproducible (its own licence or permission, or press and scholarly use with credit).

## Content, and where it comes from

| Need | Where it comes from |
|---|---|
| The artifact | the original itself (arXiv PDF, the company's page, the filing), rendered at high resolution (macOS PDFKit at 300-600 dpi, as pdftoppm isn't installed; or a full-page browser capture); never a re-typed copy |
| Each detail | a real crop of the artifact, pushed in (the `photo` kind with `focus` and `zoom`, or a pre-cut crop file); the exact words on it, never retyped in the crop |
| What it is / what it meant | the project's script and research, primary sources for every "what it meant" claim (later papers, the authors' own words) |

## Slide order (7-10)

1. **cover**: the famous artifact (its first page or its most recognisable part) plus "Every detail you missed in [X]" style claim, or a sharper one with a stake.
2-8. **photo**, one detail per slide: the crop on top with the exact words to read boxed in gold (`"highlight": [x, y, w, h]`; the rest dims), a bold title naming *what it is* (about 8 words), a smaller line saying *what it meant* (at most 30 words), the source.
9. **photo** or **text**: what it all adds up to (the payoff, on the slide before the close).
10. **close**: one line, credits.

Details go in the artifact's own order (page order) unless a later detail is the payoff.

## Checks (on top of the shared ones)

- Every crop is readable on a phone at full size; zoom in until the key words are at least about 28px tall on the slide (body text of a paper may sit at about 22px rather than cut lines mid-word).
- The licence or permission line for the artifact is in the credits. A permission that covers only figures and tables leaves text crops as short credited quotes for commentary; say that basis in their sidecars.
- Key details sit in the top half of the crop (the photo frame fades its lower part to black); a tall figure gets its key part cropped first.
- "What it meant" lines are sourced; no hindsight claims the authors or later work don't back.

## The creator's notes

- 2026-11-29, on the first paper carousel: "what should i be looking at in those papers": raw crops left the reader guessing. Every crop now boxes the one line or number to read; one idea per slide; no technical slides (architecture diagrams, formulas) for a general audience.
