"""Shared pieces of the documentary (Johnny Harris) style's night atlas look, for the documentary forms in
lib/motion/forms/ (chart_connector_map, post_card_document, chart_tilt_list, post_card_torn_quote, chart_badge_rise,
title_card_chapter_strip). Values come from the pack, <brand>/styles/
documentary-v0-16x9/tokens.json (looks.B, Sid's pick on 2026-10-23: "Let's go with the B ... looks sick."); the
grammar is in that pack's DESIGN.md and the study's findings.md.

    from tools.motion.runtime import documentary as doc
    L = doc.look()                     # the picked look's colours
    doc.ground(W, H)                   # charcoal ground + terrain noise (put the terrain inside the camera)
    doc.vignette_css(L)                # the screen-fixed vignette, placed under the labels
    doc.strip_html("NOV 2024", "03", "The first big unlock")   # the dated chapter strip
    doc.drip_clip("dripc", w, h, n)    # an SVG clipPath of vertical drips for effect B/D's ink reveal
"""
from __future__ import annotations

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[3]))

from tools.shared.paths import engine_root
from tools.shared.workspace_layout import resolve_layout


import html
import json
import random
from pathlib import Path

ROOT = engine_root()
LOGOS = "workspace/4-Resources/third-party-logos"


def _pack_dir() -> Path:
    return resolve_layout().brand_dir / "styles/documentary-v0-16x9"
ACCENT = "#5B8CFF"
ACCENT_RGB = (91, 140, 255)
FALLBACK = {"name": "Night atlas", "ground": "#121316", "ink": "#ECECE8", "sub": "#8B909A", "rope": "#E4E5E2",
            "bead": "#121316", "badge": "octagon", "card": "#ECEBE6", "ribbon": "#ECEBE6", "vignette": "rgba(0,0,0,.62)"}
CARD_INK = "#191714"
CARD_SUB = "#6F685E"
FONTS = ("Inter", "Anton", "Source Serif 4", "Source Serif 4 Italic")
OCTAGON = "polygon(29.3% 0, 70.7% 0, 100% 29.3%, 100% 70.7%, 70.7% 100%, 29.3% 100%, 0 70.7%, 0 29.3%)"
TORN = ("polygon(0 1.5%,9% 0,22% 1.2%,37% .2%,52% 1.4%,68% 0,83% 1.1%,100% .4%,99.3% 18%,100% 39%,99.2% 61%,100% 82%,"
        "99.4% 100%,81% 98.8%,64% 100%,47% 98.9%,30% 100%,14% 98.7%,0 99.6%,.7% 79%,0 58%,.8% 37%,0 17%)")
RIBBON = "polygon(0 4%,12% 0,40% 6%,70% 1%,100% 7%,98.5% 50%,100% 94%,72% 100%,44% 95%,16% 100%,0 96%,1.2% 50%)"


def look(name: str | None = None) -> dict:
    """The pack's picked look (or `name`: A, B, C), falling back to the night atlas values."""
    try:
        looks = json.loads((_pack_dir() / "tokens.json").read_text())["looks"]
        key = name or looks.get("picked") or "B"
        return dict(FALLBACK, **looks[key])
    except (OSError, KeyError, ValueError):
        return dict(FALLBACK)


def rgba(rgb, a) -> str:
    return f"rgba({rgb[0]},{rgb[1]},{rgb[2]},{a})"


def ground(w: int, h: int, seed: int = 11, opacity: float = 0.16, pad: int = 200) -> str:
    """Terrain noise as an SVG (feTurbulence), bigger than the frame so a camera move never shows its edge."""
    return (f'<svg class="ground-art" viewBox="0 0 {w + 2 * pad} {h + 2 * pad}" width="{w + 2 * pad}" '
            f'height="{h + 2 * pad}" style="position:absolute;left:-{pad}px;top:-{pad}px"><filter id="tn{seed}">'
            f'<feTurbulence type="fractalNoise" baseFrequency="0.0035" numOctaves="4" seed="{seed}"/>'
            '<feColorMatrix values="0 0 0 0 0.62  0 0 0 0 0.66  0 0 0 0 0.74  0 0 0 1.6 -0.55"/></filter>'
            f'<rect width="100%" height="100%" filter="url(#tn{seed})" opacity="{opacity}"/></svg>')


def hatch(boxes, ink: str, alpha: float = 0.05) -> str:
    """Soft hatched territory blobs: (cx, cy, rx, ry, rot) each; decoration, not geography."""
    out = []
    for cx, cy, rx, ry, rot in boxes:
        out.append(f'<div class="terr" style="left:{cx - rx}px;top:{cy - ry}px;width:{2 * rx}px;height:{2 * ry}px;'
                   f'transform:rotate({rot}deg)"></div>')
    css = (".terr { position:absolute; border-radius:46% 54% 50% 50% / 55% 45% 55% 45%; background: "
           f"repeating-linear-gradient(135deg, {_alpha(ink, alpha)} 0 2px, transparent 2px 11px); }}")
    return "".join(out), css


def _alpha(hex_colour: str, a: float) -> str:
    h = hex_colour.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{a})"


def base_css(L: dict, w: int, h: int) -> str:
    """Ground, camera, vignette, chapter strip and source line: shared by every documentary form."""
    return f"""
#ground {{ position: absolute; inset: 0; background: {L['ground']}; }}
#cam {{ position: absolute; left: 0; top: 0; width: {w}px; height: {h}px; }}
#vignette {{ position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse 72% 68% at 56% 58%, rgba(0,0,0,0) 46%, {L['vignette']} 100%),
              linear-gradient(160deg, {L['vignette']} 0%, rgba(0,0,0,0) 34%); }}
.strip {{ position: absolute; top: 54px; left: 50%; transform: translateX(-50%); display: flex; align-items: center;
  gap: 16px; background: {L['ink']}; color: {L['ground']}; border-radius: 8px; padding: 12px 22px;
  font: 600 24px/1 "Inter"; letter-spacing: 2.4px; text-transform: uppercase; white-space: nowrap; }}
.strip i {{ width: 9px; height: 9px; border-radius: 50%; background: {ACCENT}; display: block; }}
.source {{ position: absolute; right: 96px; bottom: 58px; color: {L['sub']}; font: 500 22px/1 "Inter"; }}
"""


def strip_html(year: str, number: str, title: str, el_id: str = "strip") -> str:
    """The dated chapter strip: 'NOV 2024 · 03 THE FIRST BIG UNLOCK'. Empty year or title: no strip."""
    if not (year and title):
        return ""
    return (f'<div class="strip" id="{el_id}" data-role="title"><span>{html.escape(year)}</span><i></i>'
            f'<span>{html.escape((number + " " if number else "") + title)}</span></div>')


def badge_css(L: dict, r: int) -> str:
    return f"""
.badge {{ position: absolute; width: {2 * r}px; height: {2 * r}px; }}
.badge .frame, .badge .face {{ position: absolute; inset: 0; }}
.badge .face {{ display: flex; align-items: center; justify-content: center; }}
.badge img {{ width: 64%; height: 64%; object-fit: contain; }}
.octagon .frame {{ background: #E9E9E6; clip-path: {OCTAGON}; }}
.octagon .face {{ inset: 4px; background: #1D1F25; clip-path: {OCTAGON}; }}
.b-label {{ position: absolute; transform: translateX(-50%); text-align: center; white-space: nowrap; color: {L['ink']}; }}
.b-name {{ font: 650 38px/1.05 "Inter"; letter-spacing: -0.015em; }}
.b-sub {{ margin-top: 20px; font: 600 26px/1 "Inter"; letter-spacing: .1em; color: {L['sub']}; }}
"""


def badge_html(bid: str, x: float, y: float, r: int, logo_file: str, name: str = "", sub: str = "",
               label: bool = True) -> str:
    sub_html = f'<div class="b-sub" data-role="sub" data-group="b-{bid}">{html.escape(sub)}</div>' if sub else ""
    lab = (f'<div class="b-label" id="bl-{bid}" style="left:{x:.0f}px;top:{y + r + 14:.0f}px"><div class="b-name" '
           f'data-role="label" data-group="b-{bid}">{html.escape(name)}</div>{sub_html}</div>') if label and name else ""
    return (f'<div class="badge octagon" id="b-{bid}" style="left:{x - r:.0f}px;top:{y - r:.0f}px;width:{2 * r}px;'
            f'height:{2 * r}px"><div class="frame"></div><div class="face"><img src="assets/{logo_file}" alt=""/></div>'
            f'</div>{lab}')


def logo_asset(root: Path, logo: str, variant: str = "white", file: str | None = None) -> tuple[str, Path]:
    f = file or f"{logo}-{variant}.png"
    return f, Path(root) / LOGOS / logo / f


def drip_clip(cid: str, w: int, h: int, n: int = 34, seed: int = 5) -> tuple[str, list]:
    """An SVG clipPath of n vertical drips across a w x h card (effect B/D's ink: tall drips, no sweep direction).
    Returns (svg, [(rect_id, final_h, delay 0-1)]); the builder grows each rect's height on the ink curve."""
    rnd = random.Random(seed)
    cw = w / n
    rects, plan = [], []
    for i in range(n):
        rid = f"{cid}-{i}"
        x = i * cw - cw * 0.35
        top = cw * 0.9  # the rounded top sits above the card, so its edge stays straight once uncovered
        rects.append(f'<rect id="{rid}" x="{x:.1f}" y="{-top:.1f}" width="{cw * 1.7:.1f}" height="0" rx="{cw * 0.85:.1f}"/>')
        plan.append((rid, top + h * rnd.uniform(1.05, 1.25), rnd.uniform(0.0, 0.55)))
    svg = (f'<svg width="0" height="0" style="position:absolute"><defs><clipPath id="{cid}" '
           f'clipPathUnits="userSpaceOnUse">{"".join(rects)}</clipPath></defs></svg>')
    return svg, plan


def drip_js(plan, t0: float, t1: float, ease: str = "power2.out") -> str:
    """Grow each drip from 0 to its full height; together they follow the measured ink curve from t0 to t1."""
    span = t1 - t0
    out = []
    for rid, fh, delay in plan:
        start = t0 + delay * span * 0.6
        out.append(f'gsap.set("#{rid}", {{attr: {{height: 0}}}});'
                   f'tl.to("#{rid}", {{attr: {{height: {fh:.1f}}}, ease: "{ease}", duration: {t1 - start:.3f}}}, {start:.3f});')
    return "".join(out)


def mark_html(text: str) -> str:
    """Body text with [[double brackets]] around the highlighted words -> <mark class="hl">."""
    out, rest = [], text
    while "[[" in rest and "]]" in rest:
        a, b = rest.index("[["), rest.index("]]")
        out.append(html.escape(rest[:a]))
        out.append(f'<mark class="hl">{html.escape(rest[a + 2:b])}</mark>')
        rest = rest[b + 2:]
    out.append(html.escape(rest))
    return "".join(out)


def around(root, items, r: int = 44) -> tuple[str, dict, str]:
    """Badges already on the map, dimmed, so a scene opens on a populated map (frame full at 0 s).
    items: [{"logo": "claude", "name": "Claude", "xy": [x, y], "logo_file": optional}]. Returns (html, assets, css)."""
    out, assets = [], {}
    for i, o in enumerate(items or []):
        f, src = logo_asset(root, o["logo"], "white", o.get("logo_file"))
        assets[f] = src
        x, y = o["xy"]
        b = badge_html(f"ar{i}", x, y, r, f, o.get("name", "")).replace('<div class="b-', '<div data-layout-allow-overflow class="b-')
        # a camera move may carry these off the frame on purpose (the zoom into a quote leaves the map behind)
        out.append(f'<div class="around" data-layout-allow-overflow>{b}</div>')
    return "".join(out), assets, ".around { opacity: .5; } .around .b-name { font-size: 28px; }"
