"""Looks: the whole frame changes mood for one line (the reference creator's "film look", effect 12, measured
2026-10-19: the frame goes warmer and softer with grain and a light halation, then comes back).

  film-look   warm, a touch softer and lifted, moving grain and a soft vignette, eased in and out (never a snap)

The take and its cut-out are filtered together, so a word behind the head keeps its edge. Grain is a tiled SVG
noise moved every other frame from a fixed list of offsets (deterministic under seek).
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import t
from ._head import wraps

KINDS = ("film-look",)
OWN_LABEL = KINDS

_NOISE = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='240' height='240'>"
          "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/>"
          "<feColorMatrix values='0 0 0 0 0.5  0 0 0 0 0.5  0 0 0 0 0.5  0 0 0 0.9 0'/></filter>"
          "<rect width='240' height='240' filter='url(%23n)'/></svg>")

CSS = """
.th-film-grain { position: absolute; left: -240px; top: -240px; width: 1560px; height: 2400px; mix-blend-mode: overlay; }
.th-film-vig { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; background: radial-gradient(ellipse 75% 62% at 50% 44%, transparent 55%, rgba(30,18,8,.42) 100%); }
"""

EXAMPLE = {"film-look": {"kind": "film-look", "out": 3.0}}

LOOKS = {
    "film": "sepia(0.22) saturate(1.12) contrast(0.94) brightness(1.04) blur(0.6px)",
    "cool": "sepia(0) saturate(0.88) contrast(1.04) brightness(1.02) blur(0px)",
}
_OFFS = [(0, 0), (-97, -43), (-31, -181), (-173, -12), (-59, -127), (-211, -88), (-140, -200), (-18, -66)]


def render(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    look = LOOKS.get(e.get("look", "film"), LOOKS["film"])
    w = wraps(ctx)
    back = max(at + 0.8, out - 0.6)
    ctx.js(f'tl.fromTo("{w}", {{ filter: "sepia(0) saturate(1) contrast(1) brightness(1) blur(0px)" }}, {{ filter: "{look}", duration: 0.45, ease: "sine.inOut", immediateRender: false }}, {t(at)});')
    ctx.js(f'tl.to("{w}", {{ filter: "sepia(0) saturate(1) contrast(1) brightness(1) blur(0px)", duration: 0.55, ease: "sine.inOut" }}, {t(back)});')
    grain = float(e.get("grain", 0.28))
    html = (f'<div id="{eid}"><div class="th-film-vig" id="{eid}-v"></div>'
            f'<div class="th-film-grain" id="{eid}-g" style="background-image:url(&quot;{_NOISE}&quot;)"></div></div>')
    for sel, to in ((f"#{eid}-v", 1), (f"#{eid}-g", grain)):
        ctx.hide(sel)
        ctx.js(f'tl.fromTo("{sel}", {{ opacity: 0 }}, {{ opacity: {to}, duration: 0.45, ease: "sine.inOut", immediateRender: false }}, {t(at)});')
        ctx.js(f'tl.to("{sel}", {{ opacity: 0, duration: 0.5, ease: "sine.inOut" }}, {t(back)});')
    for k in range(int((out - at) * 15)):  # the grain moves every other frame (a still grain reads as dirt on the lens)
        dx, dy = _OFFS[k % len(_OFFS)]
        ctx.js(f'tl.set("#{eid}-g", {{ x: {dx}, y: {dy} }}, {t(at + k / 15)});')
    ctx.place({"effect": ctx.i, "kind": "film-look", "look": e.get("look", "film")})
    return [("front", html)]


def lint(e, i):
    errs = []
    if e.get("look", "film") not in LOOKS:
        errs.append(f"effect {i} film-look look is one of {', '.join(LOOKS)}")
    if not 0 <= float(e.get("grain", 0.28)) <= 0.6:
        errs.append(f"effect {i} film-look grain is 0 to 0.6")
    if "out" in e and float(e["out"]) - float(e["at"]) < 1.4:
        errs.append(f"effect {i} film-look needs 1.4 s or more (ease in, hold, ease out)")
    return errs
