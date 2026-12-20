# ticket

An admit-one ticket slides into the headroom from the right and settles centred with a 2° tilt: a small caps line
("ADMIT ONE"), a big title and an optional sub line on the body, then a dashed perforation with notches cut top and
bottom, and a stub carrying "NO." over a big mono serial number. On its punch cue a round hole opens in the stub
(the footage shows through), the punched paper disc drops away and the ticket takes a 2-frame knock.

Module: `tools/editing/editorial/th_effects/objects.py`. Status: built 2026-10-18, waiting on the creator's watch.

## When to use

Access, entry or a limited spot: early access, a waitlist, "you're in", a launch invite, a seat at an event. The
punch lands on the spoken word that grants it ("you're in", "approved", "day one").

## Fields

| Field | Default | What it does |
|---|---|---|
| `at`, `out` | builder | Cue in; the builder removes it at `out` (the last effect holds to the end) |
| `title` | required | The ticket's big line, 1 to 18 characters, one line (long titles shrink) |
| `line` | `"Admit one"` | Small caps line above the title, 22 characters max |
| `sub` | none | Small grey line under the title, 28 characters max |
| `serial` | `"001"` | The stub's big number, 6 characters max |
| `punch_at` | `at + 0.7` | When the hole is punched; cue it to a spoken word |
| `label` | none | A small line above the ticket (placed by the module; moves below an index-panel when one is up) |
| `y` | from the head band | Ticket top; leave unset |

Size: 720 × 210 px, centred; top = max(`ctx.safe_top` (or below the label) + tilt allowance, head band − 220).
Timing: slide-in 0.45 s expo.out from x +820 and 9°; hole 0.1 s power3.out; the disc falls 0.42 s power3.in.
Small caps use a deeper shade of the accent (`color-mix` 72% accent with ink) so they pass 3:1 on paper with light
accents.

## Example

```json
{"kind": "ticket", "at": 12.3, "title": "Early access", "sub": "Opens Monday", "serial": "0042", "punch_at": 13.1}
```

Preview: `python3 -m tools.editing.editorial.effect_preview ticket [--start 19]`.

## Justyn reference and how ours differs

From his "3 styles" reel notes (no frame in the effects-reel set): a ticket object in the headroom. We take the
device only. Ours is the creator's paper, ink and accent in Inter with a mono serial; the punch shows real footage through
the hole (a CSS mask, not a drawn circle); it lands with expo.out, no bounce; titles and serials are ours per video.
