"""Badge rise (chart / badge-rise): a new character arrives on the map. Its name plate opens sideways, the badge rises
from behind it, then in one frame the whole badge jumps (the company line fades in after the jump, at a readable size) to 2.55x with a soft blue halo and sends out three rings.
Johnny Harris effect E (study 2026-10-johnny-harris, motion/04-badge-grow-glow/recipe.json; the recipe is from hand
measures and not yet `ready`), in the documentary style's night atlas look: his gold rings and orange halo become
Sid's blue, his portrait on a hanger becomes the product's octagon badge with its real logo.

form_params:
  logo: "mcp"                 a folder in workspace/4-Resources/third-party-logos (night: <logo>-white.png)
  logo_file: null             pin a file instead
  name: "MCP"                 the plate (Inter)
  sub:  "ANTHROPIC · NOV 2024"   small caps under it (optional)
  at:   [960, 600]            where the badge lands on the frame
  around: [{"logo": "claude", "name": "Claude", "xy": [360, 380]}]   badges already on the map, dimmed (frame full at 0 s)
  strip: {"year": ..., "number": ..., "title": ...}   the chapter strip (optional)
From the recipe: the plate opens from 5 to 280 px on sine.out (0.71-2.1 s); the badge rises 147 px on power1.out
(0.96-2.09 s); letters are in by 1.6 s; the jump is one frame at 2.127 s (x2.55); rings are born at 2.71, 3.05 and
3.27 s, growing from about 245 to 340 px over 0.38 s as they fade; a 3.4 % push runs to the end.
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))


import html

from tools.motion.runtime import documentary as doc

R = 56


def from_spec(spec, params, ctx):
    L = doc.look()
    W, H = spec["canvas"]["w"], spec["canvas"]["h"]
    T = ctx["seconds"]
    logo, name = params.get("logo", ""), params.get("name", "")
    if not (logo and name):
        raise ValueError("badge-rise needs form_params.logo and name")
    f, src = doc.logo_asset(ctx["root"], logo, "white", params.get("logo_file"))
    x, y = params.get("at") or [W / 2, 600]
    sub = params.get("sub", "")
    group = (f'<div id="grp" style="left:{x:.0f}px;top:{y:.0f}px"><div id="halo"></div>'
             + "".join(f'<div class="ring" id="ring{i}"></div>' for i in range(3))
             + f'<div id="head">{doc.badge_html("rise", 0, -R - 26, R, f, label=False)}</div>'
             f'<div id="plate"><div class="pn" data-role="label" data-group="rise">{html.escape(name)}</div>'
             + (f'<div class="ps" data-role="sub" data-group="rise">{html.escape(sub)}</div>' if sub else "") + '</div></div>')
    terr, terr_css = doc.hatch([(x - 200, y + 40, 520, 320, -6), (x + 620, y - 300, 320, 200, 5), (260, 860, 300, 180, 2)],
                               L["ink"])
    s = params.get("strip") or {}
    strip = doc.strip_html(s.get("year", ""), s.get("number", ""), s.get("title", ""))
    around, assets, around_css = doc.around(ctx["root"], params.get("around"))
    assets[f] = src
    body = (f'<div id="ground"></div><div id="vignette"></div><div id="cam">{doc.ground(W, H)}{terr}{around}'
            f'{group}</div>{strip}')
    js = [
        f'gsap.set("#cam", {{scale: 1, transformOrigin: "{x:.0f}px {y:.0f}px"}});'
        f'tl.to("#cam", {{scale: 1.034, ease: "none", duration: {T:.2f}}}, 0);',
        # plate opens sideways from a thin line; letters fade in scattered by 1.6 s
        'gsap.set("#plate", {width: 5, xPercent: -50});'
        'tl.to("#plate", {width: 280, ease: "sine.out", duration: 1.39}, 0.709);'
        'gsap.set("#plate .pn, #plate .ps", {opacity: 0});'
        'tl.to("#plate .pn", {opacity: 1, ease: "power1.out", duration: 0.6}, 1.0);'
        'tl.to("#plate .ps", {opacity: 1, ease: "power1.out", duration: 0.5}, 2.2);',
        # the badge rises from behind the plate
        'gsap.set("#head", {y: 147, opacity: 0});'
        'tl.set("#head", {opacity: 1}, 0.96);'
        'tl.to("#head", {y: 0, ease: "power1.out", duration: 1.13}, 0.959);',
        # the one-frame jump, the halo, the rings
        'gsap.set("#grp", {scale: 1, transformOrigin: "50% 0%"});'
        'tl.set("#grp", {scale: 2.551}, 2.127);'
        'gsap.set("#halo", {opacity: 0}); tl.set("#halo", {opacity: 1}, 2.127);'
        'tl.to("#halo", {opacity: 0.7, ease: "power1.out", duration: 1.2}, 2.6);',
    ]
    for i, born in enumerate((2.71, 3.05, 3.27)):
        js.append(f'gsap.set("#ring{i}", {{scale: {245 / 340:.3f}, opacity: 0}});'
                  f'tl.set("#ring{i}", {{opacity: 0.9}}, {born});'
                  f'tl.to("#ring{i}", {{scale: 1, opacity: 0, ease: "power1.out", duration: 0.38}}, {born});')
    if strip:
        js.append('gsap.set("#strip", {xPercent: -50, left: "50%"});')
    rr = 340 / 2.551  # ring radius in the group's own units, so it reads 340 px after the jump
    css = doc.base_css(L, W, H) + doc.badge_css(L, R) + terr_css + f"""
.strip {{ transform: none; }}
#grp {{ position: absolute; width: 0; height: 0; }}
#head {{ position: absolute; left: 0; top: 0; }}
#plate {{ position: absolute; left: 0; top: 0; height: 66px; overflow: hidden; background: {L['ink']}; color: {L['ground']};
  display: flex; flex-direction: column; align-items: center; justify-content: center; white-space: nowrap; border-radius: 4px; }}
#plate .pn {{ font: 700 30px/1 "Inter"; letter-spacing: -0.01em; }}
#plate .ps {{ margin-top: 6px; font: 600 10px/1 "Inter"; letter-spacing: .14em; color: #4A4E58; }}
#halo {{ position: absolute; left: {-rr:.0f}px; top: {-R - 26 - rr:.0f}px; width: {2 * rr:.0f}px; height: {2 * rr:.0f}px;
  border-radius: 50%; background: radial-gradient(circle, rgba(91,140,255,.42) 0%, rgba(91,140,255,.14) 45%, rgba(91,140,255,0) 70%); }}
.ring {{ position: absolute; left: {-rr:.0f}px; top: {-R - 26 - rr:.0f}px; width: {2 * rr:.0f}px; height: {2 * rr:.0f}px;
  border-radius: 50%; border: 2px solid rgba(91,140,255,.9); }}
"""
    css += around_css.replace(".around { opacity: .5; }", ".around { opacity: 1; }")
    js.append('tl.to(".around", {opacity: 0.5, ease: "power1.inOut", duration: 0.6}, 2.127);')
    return body, "".join(js), css, ("Inter",), assets
