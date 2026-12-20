"""Kinetic place title: one quiet serif line that writes on over an establishing shot, with a small caps line under it.

    page(place, sub="", seconds=4.0, top=None, size=104, color="#F3EDE2", shade=0.0, font="Newsreader",
         italic=False, width=1080, height=1920) -> (body, script, css, fonts, assets) for project.make()

Looks like: "Sequoia" writes on letter by letter from the left (each letter rises 10 px out of a soft blur and fades
in, 55 ms apart), a hairline rule draws out from the centre under it, then the caps line ("CALIFORNIA · 8 JUNE")
fades in. Holds, then the whole group fades and drifts 6 px up in the last 0.6 s, gone before the next cut.
Rules: horizontally centred (Sid: centre all 9:16 overlays); no halo, stroke or text-shadow; small: the title is
about 5 % of frame height, the caps line 1.2 %. Legibility comes from where it sits (pick a calm, darker band of
the shot) and, only if needed, `shade`: a soft dark band (0 to 0.3) behind the group, never a white glow.
Initial states use gsap.set (HyperFrames lint gsap_css_transform_conflict). Transparent background: render as
ProRes 4444 (fmt="mov") and place it on the track above the picture (CompositeMode normal).
"""

from __future__ import annotations

import html


def page(place: str, sub: str = "", seconds: float = 4.0, top: int | None = None, size: int = 104,
         color: str = "#F3EDE2", shade: float = 0.0, font: str = "Newsreader", italic: bool = False,
         width: int = 1080, height: int = 1920, sub_color: str | None = None):
    top = top if top is not None else int(height * 0.40)
    fam = "Source Serif 4 Italic" if italic else font
    letters = "".join(f'<span class="l" id="l{i}">{html.escape(c) if c != " " else "&nbsp;"}</span>'
                      for i, c in enumerate(place))
    n = len(place)
    sub_html = f'<div class="sub" id="sub">{html.escape(sub)}</div>' if sub else ""
    css = f"""
#grp {{ position: absolute; left: 0; right: 0; top: {top}px; text-align: center; }}
#shade {{ position: absolute; left: 0; right: 0; top: {top - size * 1.6:.0f}px; height: {size * 4.4:.0f}px;
  background: radial-gradient(ellipse 70% 50% at 50% 50%, rgba(12,10,8,{shade}) 0%, rgba(12,10,8,0) 100%); }}
.t {{ color: {color}; font: {'italic ' if italic else ''}400 {size}px/1 "{fam}"; letter-spacing: .01em; white-space: nowrap; }}
.l {{ display: inline-block; }}
.rule {{ width: {size * 1.4:.0f}px; height: 1.5px; margin: {size * 0.32:.0f}px auto 0; background: {color}; opacity: .6; }}
.sub {{ margin-top: {size * 0.30:.0f}px; color: {sub_color or color}; font: 500 {max(20, size * 0.22):.0f}px/1 "Inter";
  letter-spacing: .32em; text-transform: uppercase; padding-left: .32em; }}"""
    body = (f'<div id="shade"></div><div id="grp"><div class="t" data-role="title">{letters}</div>'
            f'<div class="rule" id="rule"></div>{sub_html}</div>')
    w0 = 0.35
    script = ('gsap.set(".l", {opacity: 0, y: 10, filter: "blur(6px)"});gsap.set("#rule", {scaleX: 0});'
              'gsap.set("#sub", {opacity: 0, y: 6});gsap.set("#shade", {opacity: 0});'
              'tl.to("#shade", {opacity: 1, duration: 0.8, ease: "sine.out"}, 0.1);'
              + "".join(f'tl.to("#l{i}", {{opacity: 1, y: 0, filter: "blur(0px)", duration: 0.5, ease: "power2.out"}}, {w0 + 0.055 * i:.3f});'
                        for i in range(n))
              + f'tl.to("#rule", {{scaleX: 1, duration: 0.7, ease: "power2.inOut"}}, {w0 + 0.055 * n + 0.1:.3f});'
              + f'tl.to("#sub", {{opacity: .82, y: 0, duration: 0.6, ease: "power2.out"}}, {w0 + 0.055 * n + 0.35:.3f});'
              + 'tl.fromTo("#grp", {scale: 1}, {scale: 1.015, duration: T, ease: "sine.inOut"}, 0);'
              + 'tl.to("#grp, #shade", {opacity: 0, y: -6, duration: 0.6, ease: "power1.in"}, T - 0.65);')
    fonts = tuple(dict.fromkeys((fam, "Inter")))
    return body, script, css, fonts, {}
