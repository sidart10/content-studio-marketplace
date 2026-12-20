# Sourcing and rights

This is working guidance, not legal advice. When the basis for an item is unclear, record `unclear` and ask the creator.

## Source ladder (take the highest rung that has the shot)

1. **The company's own material.** Its YouTube channel, product blog, docs, changelog, pricing page, press or media kit, and its official X account. `--official`.
2. **The creator's own capture of the live product or public page.** Screen recording or screenshot of the real thing, in his own session or a fresh browser. `--official` when the page belongs to the company shown; `usage_basis: own-capture`.
3. **The logo kit.** `<banks>/third-party-logos/`, already sourced with licenses in `manifest.json`.
4. **Neutral primary sources.** Benchmark leaderboards, papers, government or standards pages. Record the publisher; usually `news-commentary` with on-screen credit.
5. **Third-party creators, news outlets, reposts.** `--third-party`, `usage_basis: reference-only` by default. Usable only after the creator says so in chat; record his words with `sid-ok`.

A repost of official footage on another channel is rung 5. Find the original upload.

## Usage bases (one per item)

| Basis | When |
|---|---|
| `news-commentary` | Short excerpt of official footage or a screenshot that the creator is reporting on or commenting about. Keep it short and about the thing itself. |
| `official-press-kit` | Files from a press or media kit. Read and record its terms in `notes` (some forbid edits or require a credit line). |
| `own-capture` | The creator's own screen capture of a public page or a product he uses. |
| `open-license` | MIT, CC0 or CC-BY files. Record the license and any required credit. |
| `nominative-trademark` | A logo used only to name the product. Never alter its shape or imply endorsement. |
| `reference-only` | Kept to inform the edit, never shown. Default for third-party creator footage. |
| `unclear` | Anything else. Blocked in `verify` until the creator decides. |

## What to avoid

- Paywalled, private, unlisted-by-request, members-only or login-gated media. No `--cookies-from-browser`.
- Signing in to anything, or using accounts other than the creator's existing sessions. No posting, liking, following or commenting while browsing.
- Another creator's edit, motion graphics, captions, thumbnail or framing, even as inspiration for a recreation.
- Long excerpts. Use only the seconds that prove the point; the clip script caps ranges at 30 s.
- Screens that show other people's private data (names, emails, DMs). Crop or blur, or pick another shot.
- Mockups presented as the real product. Real product screens must be real captures.
- Leaks, rumours or "first look" footage that the company has not published.

## Who shipped what

Check on the company's own page that it released what the item shows, and record that company in `attributed_to`. Common traps: a feature first available through an API before a product made it popular; a model hosted by one company but built by another; a partner's demo shown at another company's event. If the claim ledger and the source disagree, stop and tell the creator.

## Attribution and on-screen credit

- Every shown clip or screenshot carries `attribution_text`, shown on screen while it plays.
- Format: `Video: OpenAI`, `Source: anthropic.com`, `Image: Google DeepMind blog`. Keep it short; the publisher name or domain is enough.
- Place it in the lower safe zone, small and legible at phone size, backed when the footage is busy. Hold it as long as the item is on screen.
- Claims the creator has not tested are credited to the source in the narration or a text card ("OpenAI says..."), not only in the corner credit.
- The video description lists the source URLs from `broll-manifest.json` for every shown item.
- Logos need no credit line; the kit's trademark note covers them.
