"""Light-leak recipe: a warm, muted leak made from soft gradients, rendered on black and laid over footage in Screen.

    page(kind="cut"|"drift", seconds=None, peak_s=None, edge="right"|"left", strength=None, palette="amber")
        -> (body, script, css, fonts, assets) for project.make(..., width=1080, height=1920)

kind="cut"   a leak that blooms in from one frame edge, peaks on the cut and leaves (default 1.4 s = 42 frames, peak at 0.64 s:
             place it so the peak frame sits on the cut). Rule of thumb from the lexicon: 15 to 45 frames, warm tint,
             Screen at 50 to 80 percent. Peak opacity 0.85 of a gradient that is never white: on footage that adds
             about +20 to the frame mean at the cut (0.62 measured +4 on a dark forest, invisible; QA 2026-10-18).
kind="drift" an ambient leak that hugs one edge and wanders slowly for the whole shot (default 4.5 s, opacity <= 0.6; the
             light reaches about a fifth of the way in, measured mean about +20 on black).

How it is used: render to ProRes (lib/motion/render.py, fmt="mov"); in Resolve put it on the track above the
picture and set CompositeMode = resolve.COMPOSITE_SCREEN (black disappears, only the light adds). A real leak
"blooms from a frame edge, independent of lamps in the scene" (melies.co): every blob starts outside the frame.
Taste (Sid, 2026-10-18): muted, classy, never saturated; no flash to white. The hottest colour is cream, never white.
Blue skies: Screen adds warm light to blue and the result reads lavender, not warm (QA 2026-10-18 on the Big Sur
coast and the golf range sky). Use leaks on warm, green or shaded shots, or put the leak on the edge without sky.
Deterministic: the blob layout comes from a fixed table, not randomness.
"""

from __future__ import annotations

PALETTES = {
    # (r, g, b) per blob layer: outer, mid, core, accent
    "amber": [(176, 84, 48), (222, 146, 82), (244, 214, 170), (200, 120, 104)],
    "rose": [(150, 70, 74), (214, 136, 116), (240, 208, 184), (186, 110, 120)],
    "gold": [(160, 104, 40), (220, 170, 90), (246, 226, 180), (190, 140, 70)],
}

# blob layout in units of the frame (x, y of the centre at start and end, size in frame widths, layer index)
_CUT = [(1.30, 0.30, 0.55, 0.38, 1.9, 0), (1.25, 0.55, 0.62, 0.52, 1.4, 1), (1.20, 0.42, 0.72, 0.44, 0.9, 2),
        (1.35, 0.78, 0.80, 0.66, 1.2, 3)]
_DRIFT = [(-0.12, 0.18, 0.10, 0.30, 1.6, 0), (-0.10, 0.34, 0.08, 0.24, 1.1, 1), (-0.06, 0.26, 0.04, 0.36, 0.65, 2),
          (-0.18, 0.55, -0.02, 0.48, 1.0, 3)]


def _mirror(layout, edge, native):
    """Layouts are drawn for one edge (_CUT enters from the right, _DRIFT hugs the left); flip x for the other."""
    if edge not in ("left", "right"):
        raise ValueError(edge)
    if edge == native:
        return layout
    return [(1 - x0, y0, 1 - x1, y1, s, k) for x0, y0, x1, y1, s, k in layout]


def page(kind: str = "cut", seconds: float | None = None, peak_s: float | None = None, edge: str | None = None,
         strength: float | None = None, palette: str = "amber", width: int = 1080, height: int = 1920):
    pal = PALETTES[palette]
    if kind == "cut":
        seconds = seconds or 1.4
        peak_s = peak_s if peak_s is not None else seconds * 0.46
        strength = strength if strength is not None else 0.85
        layout = _mirror(_CUT, edge or "right", "right")
    elif kind == "drift":
        seconds = seconds or 4.5
        strength = strength if strength is not None else 0.6
        layout = _mirror(_DRIFT, edge or "left", "left")
    else:
        raise ValueError(kind)
    blobs, sets, tweens = [], [], []
    for i, (x0, y0, x1, y1, s, k) in enumerate(layout):
        r, g, b = pal[k]
        d = s * width
        blobs.append(f'<div class="b" id="b{i}" style="width:{d:.0f}px;height:{d * 1.25:.0f}px;margin:{-d * 0.625:.0f}px 0 0 {-d / 2:.0f}px;'
                     f'background:radial-gradient(closest-side, rgba({r},{g},{b},1) 0%, rgba({r},{g},{b},.55) 38%, '
                     f'rgba({r},{g},{b},.18) 68%, rgba({r},{g},{b},0) 100%);"></div>')
        sets.append(f'gsap.set("#b{i}", {{x: {x0 * width:.0f}, y: {y0 * height:.0f}, scale: 0.85}});')
        if kind == "cut":
            tweens.append(f'tl.to("#b{i}", {{x: {x1 * width:.0f}, y: {y1 * height:.0f}, scale: 1.15, duration: {seconds:.3f}, '
                          f'ease: "sine.inOut"}}, 0);')
        else:   # two slow legs out and back so the light keeps breathing for the whole shot
            mx, my = (x0 + x1) / 2 + 0.03 * (1 if i % 2 else -1), (y0 + y1) / 2
            tweens.append(f'tl.to("#b{i}", {{x: {x1 * width:.0f}, y: {y1 * height:.0f}, scale: 1.1, duration: {seconds * 0.55:.3f}, '
                          f'ease: "sine.inOut"}}, 0);'
                          f'tl.to("#b{i}", {{x: {mx * width:.0f}, y: {my * height:.0f}, scale: 0.95, duration: {seconds * 0.45:.3f}, '
                          f'ease: "sine.inOut"}}, {seconds * 0.55:.3f});')
    css = f"""
#bg {{ position: absolute; inset: 0; background: #000; }}
#leak {{ position: absolute; inset: 0; mix-blend-mode: normal; }}
.b {{ position: absolute; left: 0; top: 0; mix-blend-mode: screen; border-radius: 50%; }}"""
    body = '<div id="bg"></div><div id="leak">' + "".join(blobs) + "</div>"
    script = "".join(sets) + 'gsap.set("#leak", {opacity: 0});' + "".join(tweens)
    if kind == "cut":
        script += (f'tl.to("#leak", {{opacity: {strength}, duration: {peak_s:.3f}, ease: "sine.inOut"}}, 0);'
                   f'tl.to("#leak", {{opacity: 0, duration: {seconds - peak_s:.3f}, ease: "sine.inOut"}}, {peak_s:.3f});')
    else:
        script += (f'tl.to("#leak", {{opacity: {strength}, duration: 1.0, ease: "sine.inOut"}}, 0);'
                   f'tl.to("#leak", {{opacity: {strength * 0.7:.3f}, duration: {seconds * 0.4:.3f}, ease: "sine.inOut"}}, 1.2);'
                   f'tl.to("#leak", {{opacity: {strength:.3f}, duration: {seconds * 0.3:.3f}, ease: "sine.inOut"}}, {1.2 + seconds * 0.4:.3f});')
    return body, script, css, (), {}


def seconds_for(kind: str) -> float:
    return {"cut": 1.4, "drift": 4.5}[kind]
