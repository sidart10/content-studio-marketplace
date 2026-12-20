"""Route-progress line: a thin line up one edge of a 9:16 frame with a dot that travels from where the day started
to where it ends, carrying a small mile counter. The quiet cousin of the route map, for a drive shot.

    page(start, end, miles=(0, 0), seconds=4.5, side="right", color="#F3EDE2", width=1080, height=1920, span=(0.78, 0.22))
        -> (body, script, css, fonts, assets) for project.make()

Looks like: a 2 px track at 30 % opacity runs up the right edge (default from 78 % to 22 % of the height, 84 px in;
`span` moves it so both labels sit on a darker part of the shot: ivory on a pale road disappears, QA 2026-10-18); the
travelled part is solid; a 12 px dot rides the tip. START sits under the track, END over it, in small Inter caps;
the counter beside the dot rolls from miles[0] to miles[1] with tabular figures and never overshoots. Everything
fades in over 0.5 s and out over the last 0.5 s. Progress is one eased value driving line, dot and counter together.
Rules: muted ivory, no halo or shadow, small type (24 px caps, 26 px counter). Miles come from the route data
(story dossier / OSRM), never invented. Transparent: render as ProRes 4444 (fmt="mov").

side="top" (critic pass 2026-10-18, the default for 9:16 samples now): the same gauge laid horizontally and centred
(Sid: every 9:16 overlay group is horizontally centred), `top` px from the top, `length` px wide, so it sits in
the sky band of a drive shot instead of over cars, trees and guardrails. START sits under the left end, END under
the right end, the counter rides above the dot. The edge versions (side="right"/"left") stay for 16:9 work.
"""

from __future__ import annotations

import html


def page(start: str, end: str, miles: tuple[int, int] = (0, 0), seconds: float = 4.5, side: str = "right",
         color: str = "#F3EDE2", width: int = 1080, height: int = 1920, inset: int = 84,
         span: tuple[float, float] = (0.78, 0.22), top: int = 300, length: int = 720):
    if side == "top":
        return _top(start, end, miles, color, width, top, length)
    y0, y1 = int(height * span[0]), int(height * span[1])
    x = width - inset if side == "right" else inset
    L = y0 - y1
    align = "right" if side == "right" else "left"
    lab_x = f"right: {inset - 12}px" if side == "right" else f"left: {inset - 12}px"
    cnt_x = f"right: {inset + 26}px" if side == "right" else f"left: {inset + 26}px"
    m0, m1 = miles
    show_miles = m1 > 0
    css = f"""
#rp {{ position: absolute; inset: 0; color: {color}; }}
.track {{ position: absolute; left: {x - 1}px; top: {y1}px; width: 2px; height: {L}px; background: {color}; opacity: .28; }}
.done {{ position: absolute; left: {x - 1}px; top: {y1}px; width: 2px; height: {L}px; background: {color}; opacity: .9;
  transform-origin: 50% 100%; }}
.dot {{ position: absolute; left: {x - 6}px; top: {y0 - 6}px; width: 12px; height: 12px; border-radius: 50%; background: {color}; }}
.lab {{ position: absolute; {lab_x}; font: 600 24px/1 "Inter"; letter-spacing: .26em; text-transform: uppercase;
  text-align: {align}; white-space: nowrap; opacity: .8; }}
.cnt {{ position: absolute; {cnt_x}; top: {y0 - 13}px; font: 500 26px/1 "Inter"; font-variant-numeric: tabular-nums lining-nums;
  letter-spacing: .06em; white-space: nowrap; text-align: {align}; }}
.cnt small {{ font-size: 18px; letter-spacing: .22em; opacity: .75; margin-left: .35em; }}"""
    cnt = (f'<div class="cnt" id="cnt"><span id="mi">{m0:,}</span><small>MI</small></div>' if show_miles else "")
    body = (f'<div id="rp"><div class="track"></div><div class="done" id="done"></div><div class="dot" id="dot"></div>'
            f'<div class="lab" style="top: {y0 + 30}px">{html.escape(start)}</div>'
            f'<div class="lab" style="top: {y1 - 54}px">{html.escape(end)}</div>{cnt}</div>')
    script = (f'const P = {{p: 0}}; const dot = document.getElementById("dot"); const done = document.getElementById("done");'
              f'const cnt = document.getElementById("cnt"); const mi = document.getElementById("mi");'
              f'function place() {{ const y = -P.p * {L}; gsap.set(dot, {{y: y}}); gsap.set(done, {{scaleY: P.p}});'
              f' if (cnt) {{ gsap.set(cnt, {{y: y}}); mi.textContent = Math.min({m1}, Math.round({m0} + P.p * {m1 - m0})).toLocaleString("en-US"); }} }}'
              'gsap.set("#rp", {opacity: 0}); place();'
              'tl.to("#rp", {opacity: 1, duration: 0.5, ease: "sine.out"}, 0);'
              'tl.to(P, {p: 1, duration: T - 1.0, ease: "power1.inOut", onUpdate: place}, 0.3);'
              'tl.to("#rp", {opacity: 0, duration: 0.5, ease: "sine.in"}, T - 0.5);')
    return body, script, css, ("Inter",), {}


def _top(start, end, miles, color, width, top, length):
    """Horizontal, centred version: track from x0 to x0+length at y=top, dot travels left to right."""
    x0 = (width - length) // 2
    m0, m1 = miles
    css = f"""
#rp {{ position: absolute; inset: 0; color: {color}; }}
.track {{ position: absolute; left: {x0}px; top: {top - 1}px; width: {length}px; height: 2px; background: {color}; opacity: .28; }}
.done {{ position: absolute; left: {x0}px; top: {top - 1}px; width: {length}px; height: 2px; background: {color}; opacity: .9;
  transform-origin: 0 50%; }}
.dot {{ position: absolute; left: {x0 - 6}px; top: {top - 6}px; width: 12px; height: 12px; border-radius: 50%; background: {color}; }}
.lab {{ position: absolute; top: {top + 28}px; font: 600 22px/1 "Inter"; letter-spacing: .26em; text-transform: uppercase;
  white-space: nowrap; opacity: .8; }}
.cnt {{ position: absolute; left: {x0}px; top: {top - 52}px; width: 240px; margin-left: -120px; text-align: center;
  font: 500 26px/1 "Inter"; font-variant-numeric: tabular-nums lining-nums; letter-spacing: .06em; white-space: nowrap; }}
.cnt small {{ font-size: 18px; letter-spacing: .22em; opacity: .75; margin-left: .35em; }}"""
    cnt = (f'<div class="cnt" id="cnt"><span id="mi">{m0:,}</span><small>MI</small></div>' if m1 > 0 else "")
    body = (f'<div id="rp"><div class="track"></div><div class="done" id="done"></div><div class="dot" id="dot"></div>'
            f'<div class="lab" style="left: {x0}px">{html.escape(start)}</div>'
            f'<div class="lab" style="right: {width - x0 - length}px; text-align: right">{html.escape(end)}</div>{cnt}</div>')
    script = (f'const P = {{p: 0}}; const dot = document.getElementById("dot"); const done = document.getElementById("done");'
              f'const cnt = document.getElementById("cnt"); const mi = document.getElementById("mi");'
              f'function place() {{ const x = P.p * {length}; gsap.set(dot, {{x: x}}); gsap.set(done, {{scaleX: P.p}});'
              f' if (cnt) {{ gsap.set(cnt, {{x: x}}); mi.textContent = Math.min({m1}, Math.round({m0} + P.p * {m1 - m0})).toLocaleString("en-US"); }} }}'
              'gsap.set("#rp", {opacity: 0}); place();'
              'tl.to("#rp", {opacity: 1, duration: 0.5, ease: "sine.out"}, 0);'
              'tl.to(P, {p: 1, duration: T - 1.0, ease: "power1.inOut", onUpdate: place}, 0.3);'
              'tl.to("#rp", {opacity: 0, duration: 0.5, ease: "sine.in"}, T - 0.5);')
    return body, script, css, ("Inter",), {}
