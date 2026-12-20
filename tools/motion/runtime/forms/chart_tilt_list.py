"""Tilted list (chart / tilt-list): a light-leak flash cuts to the map seen in perspective, a title floats above it,
and each item builds on a trunk: a brush-stroke ribbon draws out, thickens, its dot lands and the words type on.
Johnny Harris effect C, measured 149 of 149 (study 2026-10-johnny-harris, motion/03-tilt-list/recipe.json), in the
documentary style's night atlas look.

form_params:
  title:  "WHAT CLAUDE CODE CAN DO"       the floating label (Anton caps); optional
  items:  ["Bash", "Read", "Write", "Grep"]   one per row, top to bottom; short (one line each)
  item_times: [1.13, 2.17, 3.84, 7.55]   when each item starts (word cues); default: the recipe's first start, then
                                        every 1.25 s
  flash:  true                           the light-leak flash into the tilt (effect C's two white pulses)
  strip:  {"year": ..., "number": ..., "title": ...}   the chapter strip (optional)
From the recipe: his lens (f 2,497.5 px) and a 30.3 degree plane; the flash's luma keys (peaks at 0.21 and 0.38 s);
the title slides up on power2.out (0.69-2.32 s); per item a 2-3 frame stroke, a ~1.5 s thicken on power1.out, the dot
landing (no overshoot: Sid's taste bans back easing) and constant-rate typing; the camera drifts sideways at about
14 units a second and turns 0.35 degrees early, easing to none.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


import html

from tools.motion.runtime import documentary as doc

FLASH = [[0.0, -0.019], [0.083, 0.018], [0.167, 0.279], [0.208, 0.736], [0.292, 0.336], [0.334, 0.438], [0.375, 1.0],
         [0.459, 0.756], [0.542, 0.011], [0.751, 0.017]]  # recipe pulse flash.luma, 0 = his base 86.7, 1 = peak 206.3
ROW = 176
LEFT = 1020  # plane x of the trunk; the plane starts 160 px left of the frame, so the list sits near the centre


def from_spec(spec, params, ctx):
    L = doc.look()
    W, H = spec["canvas"]["w"], spec["canvas"]["h"]
    T = ctx["seconds"]
    items = [str(x) for x in params.get("items") or []]
    if not items:
        raise ValueError("tilt-list needs form_params.items")
    times = list(params.get("item_times") or [])
    while len(times) < len(items):
        times.append(round((times[-1] + 1.25) if times else 1.13, 3))
    y0 = 150
    rows = "".join(f'<div class="item" id="it{i}" style="top:{y0 + i * ROW}px"><b id="dot{i}"></b><div class="rib" id="rib{i}">'
                   f'<span class="no" data-layout-allow-occlusion>{i + 1:02d}</span><span class="tx" id="tx{i}" data-layout-allow-occlusion>{html.escape(t)}</span></div></div>'
                   for i, t in enumerate(items))
    terr, terr_css = doc.hatch([(980, 520, 620, 380, -5), (1700, 900, 380, 260, 6), (300, 1050, 300, 200, 3)], L["ink"])
    trunk_h = (len(items) - 1) * ROW + 60
    plane = (f'<div id="tilt" data-layout-allow-overflow><div id="plane" data-layout-allow-overflow><div id="pground"></div>{doc.ground(2240, 1500)}{terr}'
             f'<div id="trunk" style="height:{trunk_h}px"></div>{rows}</div></div>')
    title = params.get("title", "")
    label = f'<div id="label" data-role="title" data-layout-allow-occlusion>{html.escape(title)}</div>' if title else ""
    s = params.get("strip") or {}
    strip = doc.strip_html(s.get("year", ""), s.get("number", ""), s.get("title", ""))
    flash = '<div id="flash" data-layout-allow-overflow></div><div id="band" data-layout-allow-overflow></div>' if params.get("flash", True) else ""
    body = f'<div id="ground"></div>{plane}<div id="vignette"></div>{label}{strip}{flash}'
    js = [
        'gsap.set("#plane", {rotationX: 30.3, x: 0, y: 0, rotationY: 0.35, transformOrigin: "50% 0%"});'
        f'tl.to("#plane", {{x: {-14.3 * T:.1f}, y: {2.4 * T:.1f}, ease: "none", duration: {T:.2f}}}, 0);'
        'tl.to("#plane", {rotationY: 0, ease: "power2.out", duration: 2.5}, 0.4);',
    ]
    if label:
        js.append('gsap.set("#label", {xPercent: -50, left: "50%", y: 120, opacity: 1});'
                  'tl.to("#label", {y: 0, ease: "power2.out", duration: 1.63}, 0.688);')
    if strip:
        js.append('gsap.set("#strip", {xPercent: -50, left: "50%"});')
    for i, (t0, text) in enumerate(zip(times, items)):
        n = max(1, len(text))
        js.append(
            f'gsap.set("#rib{i}", {{scaleX: 0, scaleY: 0.18, transformOrigin: "0% 50%"}});'
            f'gsap.set("#dot{i}", {{scale: 0}});'
            f'gsap.set("#tx{i}", {{clipPath: "inset(0 100% 0 0)"}});'
            f'tl.to("#rib{i}", {{scaleX: 1, ease: "expo.inOut", duration: 0.09}}, {t0 - 0.02:.3f});'
            f'tl.to("#rib{i}", {{scaleY: 1, ease: "power1.out", duration: 1.55}}, {t0 - 0.06:.3f});'
            f'tl.to("#dot{i}", {{scale: 1, ease: "expo.out", duration: 0.45}}, {t0 + 0.02:.3f});'
            f'tl.to("#tx{i}", {{clipPath: "inset(0 0% 0 0)", ease: "steps({n})", duration: {0.055 * n + 0.2:.3f}}}, {t0 + 0.72:.3f});')
    if flash:
        keys = "".join(f'tl.set("#flash", {{opacity: {max(0.0, v) * 0.78:.3f}}}, {t:.3f});' for t, v in FLASH)
        js.append(keys + 'gsap.set("#band", {yPercent: 100, opacity: 0});'
                  'tl.set("#band", {opacity: 0.55}, 0.29); tl.to("#band", {yPercent: -100, ease: "power1.out", duration: 0.3}, 0.29);'
                  'tl.set("#band", {opacity: 0}, 0.6);')
    css = doc.base_css(L, W, H) + terr_css + f"""
.strip {{ transform: none; }}
#tilt {{ position: absolute; inset: 0; perspective: 2497.5px; perspective-origin: 50% 35%; }}
#plane {{ position: absolute; left: -160px; top: 150px; width: 2240px; height: 1500px; }}
#pground {{ position: absolute; inset: 0; background: {L['ground']}; }}
#trunk {{ position: absolute; left: {LEFT + 24}px; top: {y0 + 40}px; width: 6px; background: {L['ink']}; opacity: .85; }}
.item {{ position: absolute; left: {LEFT}px; height: 120px; display: flex; align-items: center; }}
.item b {{ width: 60px; height: 60px; border-radius: 50%; background: {doc.ACCENT}; box-shadow: 0 0 0 7px {L['ground']}; flex: none; }}
.rib {{ margin-left: 40px; background: {L['ribbon']}; color: {doc.CARD_INK}; font: italic 400 76px/1 "Source Serif 4 Italic";
  padding: 24px 56px 26px 34px; white-space: nowrap; clip-path: {doc.RIBBON}; }}
.rib .no {{ font: 600 38px/1 "Inter"; letter-spacing: 2px; margin-right: 22px; color: {doc.CARD_SUB}; font-style: normal; }}
.tx {{ display: inline-block; }}
#label {{ position: absolute; top: 64px; color: {L['ink']}; font: 400 76px/1 "Anton"; letter-spacing: 2px; white-space: nowrap; }}
#flash {{ position: absolute; inset: 0; background: #FFFFFF; opacity: 0; pointer-events: none; }}
#band {{ position: absolute; left: 0; right: 0; bottom: 0; height: 60%; opacity: 0; pointer-events: none;
  background: linear-gradient(0deg, rgba(255,255,255,0) 0%, rgba(210,225,255,.55) 30%, rgba(170,210,255,.6) 55%, rgba(255,255,255,0) 100%); }}
"""
    return body, "".join(js), css, doc.FONTS, {}
