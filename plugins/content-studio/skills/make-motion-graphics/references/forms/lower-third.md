# Lower third

A name, and what they are, on the person's first appearance.

- **Status:** `long-form` is `ready` as the July Core Video Kit `lower-third` (VD-002, HyperFrames), rendered by
  `tools/assets/brand/editorial_titles.py` (or legacy kit if present), with a Resolve-editable twin `channel-lower-third`
  (OGraf, placed by hand). `name-tag` (vlog) is `ready` as `tools/assets/brand/editorial_titles.py` kind
  `name`. A HyperFrames port of the VD-002 look is `recipe-only` (Phase 4).
- **Renderer:** `hyperframes` for `long-form` (frozen, July kit only); HyperFrames for `name-tag` and the port.
- **Default style:** the July Core Video Kit (VD-002) for long-form; `vlog-family-v1-16x9` (Editorial serif) for vlogs.
- **Placement:** an overlay over footage or the presenter, in the title-safe lower band.

## Viewer jobs

- **Name:** who this is and why they matter, once, without covering the face.

## Variants

| Variant | Look | Tool |
|---|---|---|
| `long-form` (default for talking videos) | VD-002 editorial lower third, 16:9 and 9:16 | `tools/assets/brand/editorial_titles.py` (or legacy kit if present) (HyperFrames `Editorial-LowerThird-16x9`, `-9x16`); OGraf `channel-lower-third` |
| `name-tag` (vlogs) | smaller Editorial serif lower third: name in Newsreader, a short Inter caps line ("VISITING FROM INDIA") | `tools/assets/brand/editorial_titles.py` `name` |

Changes to the VD-002 look itself are channel brand work (`build-channel-brand`); this form only places it.

## Renderer and starting blocks

- For the HyperFrames port (exact catalog names): blocks `lt-accent-underline` (cardless: name rises, a rule draws,
  role fades in), `lt-kicker-name` (kicker tag, heavy name, drawn baseline), `lt-side-rule` (vertical rule), and
  `lt-mask-reveal` (clip-path reveal). These blocks are text-shadowed for footage: strip the shadow to meet the halo
  rule, and keep the accent as a thin rule only.
- Avoid: blocks `lt-color-block` (slides in with overshoot), `lt-bold-block`, `lower-third-bild`, `lt-neon-border`,
  `lt-soft-pill`, `lt-clean-bar`, `lt-dark-card`, `lt-stack-bars` (cards, pills, neon and news styling), block
  `yt-lower-third` (a subscribe prompt, not a name).
- Read: `~/.claude/skills/motion-graphics/categories/lower-thirds/module.md`.

## Inputs and their sources

| Input | Source | Rule |
|---|---|---|
| Name and role | The creator; for long-form, `script.md` (the kit derives copy from the script with a hash receipt) | public names only; family are "my dad", "my mom" unless the creator says otherwise |
| First appearance | the cut's timeline | once per person per video |

## Beats

VD-002 timing is owned by the HyperFrames kit (its five primitives: uncover, mount, trace, focus, page). `name-tag`
(`tools/assets/brand/editorial_titles.py`): rise 24 px and fade in, `power3.out` 0.6 s; hold about 3 s; fade out 0.4 s.

## Camera

None.

## Sound

None.

## Default assertions (until `assets/forms/lower-third/` exists)

- L2: inside the title-safe lower band and clear of the face; `noHalo` (no light shadow or stroke); name at most 6 %
  of frame height on 16:9; on 9:16, centred and above the caption band.
- L3: `appearsBy` 0.8 s; `staysInFrame`; `keepsMoving` with `maxStaticSec` 3.0 (it is an overlay; the footage moves).

## Knobs the creator may tweak

Wording, hold length, side (left by default on 16:9), the accent rule on or off.

## Approved examples

- July Core Video Kit VD-002 (title, claim, lower third, caption), approved 2026-07-20/21
  (`legacy kit (optional / retired for new work)/templates/template-catalog.json`, template `lower-third`).
- example vlog vlog name tags (`tools/assets/brand/editorial_titles.py` `name`, e.g. "a speaker / VISITING FROM INDIA"), in the cut approved on
  2026-10-14.

## Rejects (the creator's words)

- July 2026: the Quiet Systems electric blue (not elegant enough).
- 2026-10-12: Inter box captions on cutdowns were "horrendous" (a type and box lesson for any text on footage).
- 2026-10-18, N007: "remove that white shading around the fonts and everything."

## Current tools

- `tools/assets/brand/editorial_titles.py` (or legacy kit if present) (HyperFrames kit; retired runtime kept only for the July
  components).
- `tools/editing/resolve/ograf` `channel-lower-third` (scripted placement crashes Resolve 21.1.1; place by hand). *(optional Wave 2, if installed)*
- `tools/assets/brand/editorial_titles.py` `name`.
