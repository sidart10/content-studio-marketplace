# Recipe: same frame, one variable

Status: **approved** (the creator, 2026-11-29: "sure this isnt so bad either"; a milder yes than the photo story and hidden company got, so watch how it performs).

Why it might work: identical slides where only one thing changes make people swipe to the end to see the next one and save the set (Oval Office portraits, a16z's founder-age series in the 2026-11 research). Teardown recipe R4.

## Use for

A list of the same kind of thing told in order: the people who left a company and what they built, model generations answering the same prompt, a founder at each company's start. Five to eight items, each with one picture and one big fact.

## Content, and where it comes from

| Need | Where it comes from |
|---|---|
| The items and their order | the project's research and claim ledger; order by year (or a rising number) |
| Each person's face | Google Images (name + the year of their item) → Lens for the original page and photographer; the same kind of shot on every slide (head and shoulders, front-facing) |
| The big fact per slide | a primary source per item (company announcement, filing, the person's own post); names checked live |
| Real outputs (model-generation version) | real runs or published outputs, never written by us |

## Slide order (up to 10)

1. **cover**: "[What they did], one by one" style claim with a stake, over the first item's person in a different photo from slide 2 (or a photo of several of them), so slide 2 is already promised.
2-9. **same** layout every time: the photo, one huge line (the company and year, the number), the person's name and role, at most 15 words more. Only the variable changes.
10. **close**: what the pattern means in one line (this recipe's payoff sits on the close), where to see more, credits.

Use `photo` slides with `"big": true` (an 80px title), a short `title` (the big line) and short `text`; keep every slide's wording in the same shape.

## Checks (on top of the shared ones)

- Every slide has the same crop size and face position; no slide is the odd one out. A square or tall portrait can only crop tighter; a face up to about 10% larger is fine.
- Photos match the year of that person's item.
- Company names are current (shown "(now X)" when renamed).

Reference carousel: `<projects>/VID-YYYY-MM-example/publish/social/carousel-same-frame/` (2026-11-29).

## The creator's notes

- 2026-11-29: approved as made, with less enthusiasm than the story formats.
