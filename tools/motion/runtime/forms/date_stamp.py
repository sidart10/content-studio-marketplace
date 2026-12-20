"""Location tag and camcorder date stamp: small Inter caps that mark where and when, nothing more.

    tag(place, region="", seconds=3.0, top=None, color="#F3EDE2") -> (body, script, css, fonts, assets)
        a small pin dot, then PLACE in caps (and a quieter REGION line) that tracks in from wide letter-spacing.
    camcorder(date, time="", seconds=4.0, top=None, color="#E8C48A") -> (body, script, css, fonts, assets)
        a camcorder-style stamp, e.g. "JUN 08 2024" (and "6:42 PM"), tabular figures, that blinks on in two steps
        like a camera's OSD, holds, and fades out.
    stamp_date(iso) -> "JUN 08 2024"   from prep.json's `day` (prep_footage already fixes dates: use real dates only)

Rules: horizontally centred (Sid: centre all 9:16 overlays), small (caps 26 to 34 px on a 1920 px frame), no
halo, stroke or glow; on a busy shot `shade` (0 to 0.3) lays a soft dark band behind the tag (the lexicon's "soft glow" camcorder look is dropped on purpose), muted colours: ivory for the
tag, a soft amber for the camcorder date. Lexicon: same position, font and timing every time; 2 to 3.5 s on the
establishing shot, gone before the next cut. The camcorder date fights the classy house look if it runs all film
long: use it for a flashback beat or one chapter. Transparent: render as ProRes 4444 (fmt="mov").
"""

from __future__ import annotations

import datetime as _dt
import html

MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def stamp_date(iso: str) -> str:
    d = _dt.date.fromisoformat(iso[:10])
    return f"{MONTHS[d.month - 1]} {d.day:02d} {d.year}"


def tag(place: str, region: str = "", seconds: float = 3.0, top: int | None = None, color: str = "#F3EDE2",
        size: int = 32, width: int = 1080, height: int = 1920, shade: float = 0.0):
    top = top if top is not None else int(height * 0.70)
    reg = f'<div class="reg" id="reg">{html.escape(region)}</div>' if region else ""
    css = f"""
#tag {{ position: absolute; left: 0; right: 0; top: {top}px; text-align: center; color: {color}; }}
#tshade {{ position: absolute; left: 0; right: 0; top: {top - size * 2.2:.0f}px; height: {size * 6.5:.0f}px;
  background: radial-gradient(ellipse 60% 50% at 50% 50%, rgba(12,10,8,{shade}) 0%, rgba(12,10,8,0) 100%); }}
.pin {{ width: 9px; height: 9px; border-radius: 50%; background: {color}; margin: 0 auto {size * 0.75:.0f}px; }}
.pl {{ font: 600 {size}px/1 "Inter"; text-transform: uppercase; white-space: nowrap; }}
.reg {{ margin-top: {size * 0.55:.0f}px; font: 500 {size * 0.68:.0f}px/1 "Inter"; letter-spacing: .3em; padding-left: .3em;
  text-transform: uppercase; opacity: .75; }}"""
    body = (f'<div id="tshade"></div><div id="tag"><div class="pin" id="pin"></div><div class="pl" id="pl" data-role="title">{html.escape(place)}</div>'
            f'{reg}</div>')
    script = ('gsap.set("#pin", {scale: 0, opacity: 0});gsap.set("#pl", {opacity: 0, letterSpacing: "0.62em", paddingLeft: "0.62em"});'
              'gsap.set("#reg", {opacity: 0});'
              'tl.to("#pin", {scale: 1, opacity: .9, duration: 0.35, ease: "back.out(1.4)"}, 0.15);'
              'tl.to("#pl", {opacity: 1, letterSpacing: "0.34em", paddingLeft: "0.34em", duration: 1.1, ease: "power3.out"}, 0.3);'
              'tl.to("#reg", {opacity: 1, duration: 0.6, ease: "power2.out"}, 0.85);'
              'gsap.set("#tshade", {opacity: 0});tl.to("#tshade", {opacity: 1, duration: 0.8, ease: "sine.out"}, 0.1);'
              'tl.to("#tag, #tshade", {opacity: 0, duration: 0.5, ease: "power1.in"}, T - 0.55);')
    return body, script, css, ("Inter",), {}


def camcorder(date: str, time: str = "", seconds: float = 4.0, top: int | None = None, color: str = "#E8C48A",
              size: int = 34, width: int = 1080, height: int = 1920):
    top = top if top is not None else int(height * 0.76)
    tm = f'<span class="tm" id="tm">{html.escape(time)}</span>' if time else ""
    css = f"""
#cam {{ position: absolute; left: 0; right: 0; top: {top}px; text-align: center; color: {color};
  font: 500 {size}px/1 "Inter"; font-variant-numeric: tabular-nums lining-nums; letter-spacing: .14em; white-space: nowrap; }}
.tm {{ margin-left: 1.1em; opacity: .85; }}"""
    body = f'<div id="cam" data-role="title"><span id="dt">{html.escape(date)}</span>{tm}</div>'
    # an on-screen display does not fade in: it steps on (two frames at half, then full), and steps off the same way
    script = ('gsap.set("#cam", {opacity: 0});'
              'tl.set("#cam", {opacity: .45}, 0.2);tl.set("#cam", {opacity: .9}, 0.2667);'
              'tl.set("#cam", {opacity: .45}, T - 0.3);tl.set("#cam", {opacity: 0}, T - 0.2333);')
    return body, script, css, ("Inter",), {}
