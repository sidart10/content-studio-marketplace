# Logo reveal

A logo or wordmark arriving and settling: a product's real logo as a short sting inside a video, or the channel's own
mark.

- **Status:** `recipe-only`, late in the plan (Phase 4, long-form). The channel's own bookends and sting (July Core
  Video Kit VD-001, Signal Cut) belong to `build-channel-brand`; this form covers a product or partner logo moment
  inside an episode, and a HyperFrames port of the channel mark only when `build-channel-brand` asks for it.
- **Renderer:** HyperFrames.
- **Default style:** the channel brand (`<brand>/DESIGN.md`); a product logo
  keeps its own colours.
- **Placement:** an overlay (`mov-4444-alpha`) or full-frame.

## Viewer jobs

- **Sign:** whose product or brand this is, cleanly, in under 3 s.

## Variants

| Variant | Use |
|---|---|
| `wordmark` (default) | a product or brand wordmark mask-revealed or drawn on, then a calm hold |
| `sting` | a channel sting; only through `build-channel-brand` |

## Renderer and starting blocks

- Registry pieces (exact catalog names):
  - component `logo-brand-close`: a wordmark cascades letter by letter into a centred lockup, optional tagline.
  - component `svg-mask-reveal`: a soft sweep reveals media through an SVG wordmark mask.
  - component `svg-stroke-trace`: an SVG logo draws from its measured length, then fills.
  - component `titlecard-lockup`: a kicker, a centred mark and a hairline rule.
  - component `tracking-in`: a letter-spacing reveal for a type-only wordmark.
- Avoid: component `logo-sting` (an accent ring and a white impact frame), block `logo-outro` (glow bloom), block
  `extruded-logo` (3D bevels), blocks `frost-sequence-camera-orbit`, `gooey-split`, `yt-logo-intro`, components
  `wordmark-tiles`, `scan-band` (RGB fringe), `facet-morph`.
- Read: `~/.claude/skills/motion-graphics/categories/logo-reveal/module.md` and the rule `svg-path-draw.md`.

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Logo | the logo kit (real logos, through `gather-broll`) or the brand's own SVG | never redrawn from memory or generated |
| Tagline or URL | the brand's own copy | exact |
| Rights | provenance from `gather-broll` | editorial use of a product logo; never implies endorsement |

## Beats

Reveal 0.6 to 0.9 s (`power3.out` or `expo.out`), tagline 0.2 s after, hold about 1 s with a slow drift, out with the
pack's exit. Total 2 to 3 s.

## Camera

A slow push during the hold (1.00 to 1.03); nothing else.

## Sound

None, or one soft hit as the mark settles, 9 to 14 dB under the voice. No sonic bump.

## Default assertions (until `assets/forms/logo-reveal/` exists)

- L2: the logo at its own aspect (uniform scale); clear space around it; `noHalo` (no glow).
- L3: `appearsBy` 0.9 s; `finalHoldBreathes`; `staysInFrame`.

## Knobs the creator may tweak

Reveal style (mask, draw, cascade), tagline on or off, length.

## Approved examples

- The channel opener (VD-001 since 2026-10-22, owned by `build-channel-brand`): `PROJ-YYYY-MM-channel-system/assets/motion/logo-reveal-channel-opener/`,
  a hand builder citing two proven motion recipes (MotionLove study), library master `ytlib-motion-channel-opener` v1. The creator: "good";
  "It works there. Lock it as the channel opener." It replaced the July Signal Cut sting.

## Rejects (the creator's words)

- July 2026: the Registered D logo and the portrait challenger were rejected; motion proof 01 was "SaaS-like"; the sonic
  "bump at the end was too harsh".
- 2026-10-12: the avatar outro on Shorts cutdowns, "terrible"; the silent end card, "not helping at all".

## Current tools

None. `tools/assets/brand/editorial_titles.py` (or legacy kit if present) renders the July kit sting and bookends.
