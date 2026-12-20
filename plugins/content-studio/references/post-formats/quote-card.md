---
type: reference
description: The copy spec for a quote card (a single image with words): when one is worth making (proof or a line worth keeping, never the caption repeated), the card text, the caption, close by stage and platform rules, each rule with its evidence. Words only; the look is chosen at render time.
updated: 2026-10-18
status: approved
approved: 2026-10-18. creator note: "Yes, I do approve" (after reviewing the Post Format Guides page)
---

# Quote card (copy spec)

**Who is being quoted (creator note, 2026-10-21: "Whom are we quoting?"; then "my own line and all of that metaphor is also fine. Like, don't make that as a rule").** Every card makes clear whose words they are. The line can be the creator's own or a well-known person's, and the picture can be a person or a metaphor; none of that is ruled out. A well-known person's words are checked word for word at a primary source and listed as a claim with its link, and their photo is one they or their company published or one with a licence that allows it. When unsure which kind of card the creator wants, ask him for an example before building. A model account for the look: @vesting.

**Generated, designed images beat plain text cards (creator note, 2026-10-21, Claude Duet post).** The creator called three renderer cards (sketch lettering on paper, a page screenshot behind a line, a hand-lettered list) "all so fucking bad" and picked a GPT Image 2 generated image (a phone on a black desk with the product's notification, a bold headline, blue #5B8CFF accent, real logo from the maker's own file) for both X and LinkedIn: "They are the best first ones." For a launch or news post, generate the image (`generating-images`, gpt-image-2 for words) from the product's real logo and real copy; the text-only renderer cards are a fallback, not the default.

Evidence tags are defined in [README.md](README.md). Shared rules there apply too.

**The evidence here is thin.** Nobody in the Phase A corpus posts designed quote graphics; the rules below come from the nearest proxies (short-caption image posts) and should be re-checked once the creator has posted a few cards. *A§7.* As with carousels, this guide is the words only; the look is chosen at render time. *CREATOR (plan).*

## Job and when to pick it

A single image wins when **the image is proof or the line is worth keeping on its own.** A card that repeats words already in the caption doesn't show up among the winners. *A§7.*

| Pick it when | Stage | Evidence |
|---|---|---|
| A real screenshot proves the point (a feature screen, a log, a cost, a terminal) | TOFU | short-caption X photo posts beat their median only as real screenshots with a one-line take: shreyas 37x, swyx 14x, HamelHusain 5.5x (A§7) |
| One piece of advice someone would save or screenshot (a test, a rule, three questions) | TOFU/MOFU | LinkedIn single advice images: Peter Yang 23x and 12x; LinkedIn images with short captions median 1.34x (A§7) |
| A joke or a two-panel meme | TOFU | DataChaz two-panel 15x (A§7); humor stays the creator's to write (VOICE) |
| A quote-style image of a line already in the caption | avoid | Instagram quote-style single photos hold the account's norm (0.99x, 143) but don't beat it (A§7) |
| A short essay on one card under a question | rarely | thedankoe's 2-slide "If you're so smart, why are you broke?" 5.5x is a dense essay page, not a quote, on a 1M-follower account (CR) |

On LinkedIn a single image is the best-scoring media type (1.10x), so a card fits there best. *A§5.*

## The card text

- **One line or one short list, no more than the reader takes in at a glance.** The winning proxies carry a one-line take or one piece of advice. *A§7.* (No direct measure of card word counts exists.)
- **A claim, a test or a rule, not a slogan.** "Sayings that sound deep" are an AI tell; state the plain claim. *ai-tells 3.*
- **In the creator's words.** Use a line from his script or post that carries a fact (his callbacks pass: "The model didn't change. The files did."). *ai-tells "Keep", VOICE.*
- **Never a hook already posted** in the same week. *A§wins (repeats 0.5-0.7x).*
- Attribution: his name or handle on the card only if the style calls for it; the card itself makes no claim it can't source. *README rule 7.*

## The caption

- The caption adds what the card doesn't: why it's true, the creator's example, or where it came from. **Never the card's words again.** *A§7.*
- Keep it short: the proxies are captions of 120-150 characters or fewer (X 120, LinkedIn 150). *A§7.*
- First line inside the preview (LinkedIn ~140, Instagram ~125). *A§5, A§6.*

## Close and ask

| Stage | Close | Evidence |
|---|---|---|
| TOFU | None; the card is the point | A§7 winners carry a take, not an ask |
| MOFU | Where the full video or post is (link in reply or comment) | CREATOR platforms.md |
| BOFU | A keyword for the full resource, only if it exists | A§6 (keyword mechanic), AP |

## Platform rules

- X: images can't be posted through the configured transport yet, so an X card goes out by hand. *CODE.*
- LinkedIn and Instagram: posted through `tools.posting.post_content` (LinkedIn images; Instagram single images are not in the script today, carousels of 2-10 are). *CODE.*
- Alt text on every image (Instagram). *CREATOR platforms.md.*
- No hashtags, no em dashes. *Creator taste, VOICE.md.*

## Do and don't (from the creator's posts)

**Do (too new to score)**, his only card-like post, "Agent skills are memory too." (X, 2026-10-18, 52 views at day 0). The caption adds what the card can't: "A skill is basically a saved how-to guide... Memory of how, instead of memory of what." *SP.* Re-score it at 7 days before treating it as evidence.

**Don't**, a card of a line he has already used several times this week ("Your AI agent isn't learning anything about you."). *A§wins.*

## Open for the creator

- Should a card ever carry a screenshot of his own setup (proof) rather than lettering? The evidence says proof wins; it needs his privacy check per screen.
