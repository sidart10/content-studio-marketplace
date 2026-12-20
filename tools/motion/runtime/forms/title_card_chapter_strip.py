"""Chapter strip (title-card / chapter-strip): the documentary style's dated chapter marker, "NOV 2024 · 03 THE FIRST
BIG UNLOCK", a small dark box at top centre that rides over every map scene of a chapter (Johnny Harris study,
findings.md §3: "1963-1964 · THE RISE OF KHOMEINI"). Look from lib/motion/documentary.py (the night atlas).

form_params:
  year: "NOV 2024"   number: "03"   title: "The first big unlock"
  over_ground: true   draw the night map under it (a review piece or a full-frame card); false for an alpha overlay
An overlay: render it with alpha (over_ground false) and lay it over the chapter's map scenes. Motion: the box fades up as a
narrow tab, drops 16 px and opens to full width on expo.out (0.5 s, at 0.15 s); the words wipe on left to right
on power2.out (0.6 s, from 0.35 s); the blue dot lands with them. It holds, then lifts 8 px and fades in the last 0.5 s.
Under it (over_ground) the camera drifts, as every documentary map beat does.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


from tools.motion.runtime import documentary as doc


def from_spec(spec, params, ctx):
    L = doc.look()
    W, H = spec["canvas"]["w"], spec["canvas"]["h"]
    T = ctx["seconds"]
    strip = doc.strip_html(params.get("year", ""), params.get("number", ""), params.get("title", ""))
    if not strip:
        raise ValueError("chapter-strip needs form_params.year and form_params.title")
    over = params.get("over_ground", True)
    ground = f'<div id="ground"></div><div id="vignette"></div><div id="cam">{doc.ground(W, H)}</div>' if over else ""
    # the box is its own layer under the words (it grows; the words wipe on), so the words sit on it by design
    strip = strip.replace('<span>', '<span data-layout-allow-occlusion>').replace(
        '<span data-layout-allow-occlusion>', '<div class="sbg" id="sbg"></div><span data-layout-allow-occlusion>', 1)
    body = f'{ground}{strip}'
    script = (
        'gsap.set("#strip", {opacity: 0, y: -16, xPercent: -50, left: "50%"});'
        'gsap.set("#sbg", {scaleX: 0.12, transformOrigin: "50% 50%"});'
        'gsap.set("#strip span", {clipPath: "inset(0 100% 0 0)"});'
        'gsap.set("#strip i", {scale: 0});'
        'tl.to("#strip", {opacity: 1, ease: "power1.out", duration: 0.2}, 0.15);'
        'tl.to("#strip", {y: 0, ease: "expo.out", duration: 0.5}, 0.15);'
        'tl.to("#sbg", {scaleX: 1, ease: "expo.out", duration: 0.5}, 0.15);'
        'tl.to("#strip span", {clipPath: "inset(0 0% 0 0)", ease: "power2.out", duration: 0.6, stagger: 0.12}, 0.35);'
        'tl.to("#strip i", {scale: 1, ease: "expo.out", duration: 0.35}, 0.5);'
        f'tl.to("#strip", {{opacity: 0, y: -8, ease: "power1.in", duration: 0.5}}, {max(T - 0.5, 1.5):.2f});'
        + ('gsap.set("#cam", {x: 0, y: 0, scale: 1, transformOrigin: "960px 540px"});'
           'tl.to("#cam", {x: 14 * T, y: -6 * T, scale: 1 + 0.012 * T, ease: "none", duration: T}, 0);' if over else ""))
    css = doc.base_css(L, W, H) + (".strip { transform: none; background: none; } .strip span, .strip i { position: relative; z-index: 1; }"
                                   f" .sbg {{ position: absolute; inset: 0; z-index: 0; border-radius: 8px; background: {L['ink']}; }}")
    return body, script, css, ("Inter",), {}
