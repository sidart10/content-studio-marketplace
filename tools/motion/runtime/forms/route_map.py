"""Route-map recipe v1: a real road drawn over a shaded-relief map with a camera that travels with it.

    page(route, base_png, base_meta, direction="atlas"|"topo"|"dusk", tilt=0, seconds=6.5, title=..., miles=..., credit=...)
        -> (body_html, script_js, css, fonts, assets)  for lib/motion/project.make()

Rules carried in (Sid 2026-10-18 and the craft canon):
- Geometry is data: the line is the OSRM/GPX polyline projected in Web Mercator, never hand waypoints.
- Muted palettes only ("classy, not saturated"); the route is NOT the orange-red accent; labels have NO halo, stroke
  or text-shadow ("remove that white shading around the fonts"): legibility comes from placement and colour.
- One eased progress drives both the line tip and the camera; zoom has its own curve; labels appear just behind the tip;
  the final hold keeps breathing (slow drift), never a frozen frame. Full frame at 0 s.
"""

from __future__ import annotations

import html
import json
import math
from pathlib import Path

DIRECTIONS = {
    # base filter, route colour, label colour, title colour, overlay, label font
    "atlas": {"filter": "saturate(0.25) sepia(0.32) brightness(1.08) contrast(0.92)", "route": "#2B2620",
              "label": "#2B2620", "title": "#2B2620", "overlay": "rgba(244,238,226,0.18)", "font": "Newsreader",
              "name": "Paper atlas, ink route"},
    "topo": {"filter": "grayscale(0.55) hue-rotate(40deg) saturate(0.9) brightness(0.98) contrast(1.02)", "route": "#2F4858",
             "label": "#24323D", "title": "#24323D", "overlay": "rgba(232,236,232,0.16)", "font": "Inter",
             "name": "Quiet topo, slate route"},
    "dusk": {"filter": "saturate(0.55) brightness(0.52) contrast(1.12) sepia(0.25)", "route": "#F2E9D8",
             "label": "#F2E9D8", "title": "#F2E9D8", "overlay": "rgba(26,18,12,0.22)", "font": "Newsreader",
             "name": "Low-key dusk, ivory route"},
}


def label_box(text: str, font: str, px: int = 52) -> tuple[float, float]:
    """Label width and height in px, measured from the vendored font (the browser's line box is font-size x 1.0).
    Measured here, not in the page: reading offsetWidth inside a seek callback fails HyperFrames --strict
    (gsap_callback_dom_measurement, motion-system review 2026-10-18). Without Pillow, a 0.52 em per glyph estimate."""
    track = 0.01 if font == "Newsreader" else 0.03
    try:
        from PIL import ImageFont
        from ..versions import FONTS, FONT_FILES
        f = ImageFont.truetype(str(FONTS / FONT_FILES[font]), px)
        try:                                  # variable fonts: weight 500 and optical size = px, as the browser draws
            vals = []
            for ax in f.get_variation_axes():
                nm = ax.get("name", "")
                nm = (nm.decode() if isinstance(nm, bytes) else str(nm)).lower()
                vals.append(500 if nm.startswith("weight") else
                            max(ax["minimum"], min(ax["maximum"], px)) if nm.startswith("optical") else ax["default"])
            f.set_variation_by_axes(vals)
        except Exception:
            pass
        w = f.getlength(text)
    except Exception:
        w = 0.52 * px * len(text)
    return round(w + track * px * len(text), 1), float(px)


def merc(lon, lat):
    x = (lon + 180) / 360
    s = math.sin(math.radians(lat))
    return x, 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def page(route: dict, base_png: Path, base_meta: dict, direction: str = "atlas", tilt: float = 0.0,
         seconds: float = 6.5, title: str = "", miles: str = "", W: int = 1920, H: int = 1080,
         credit: str = "Route © OpenStreetMap contributors · Terrain: Mapzen/AWS, Natural Earth",
         title_at: float = 0.5):
    """title_at: when the title block fades in. Early (0.5 s) when the route stays clear of the lower-left band; late
    (about T - 2.3) when the camera's travel drags the line through it (a route that starts low-left and climbs):
    probe text-over-line decides."""
    d = DIRECTIONS[direction]
    BW, BH = base_meta["size"]
    mx0, my0, mx1, my1 = base_meta["merc"]

    def xy(lon, lat):
        x, y = merc(lon, lat)
        return (x - mx0) / (mx1 - mx0) * BW, (y - my0) / (my1 - my0) * BH

    pts = [xy(lon, lat) for lon, lat in route["coords"]]
    path = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    (sx, sy), (ex, ey) = pts[0], pts[-1]
    # camera: start framed on the start with room ahead, end framed on the whole route
    # landing frame: the whole route (every vertex, not just the ends: a three-stop route bulges past them) in about
    # 62 % of the width and above the title band, its centre 70 px over the frame centre (Vegas map, 2026-10-18: the
    # start label landed on the title when only the ends were framed)
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
    z_end = min((W * 0.62) / max(bx1 - bx0, 1), (H - 420) / max(by1 - by0, 1))
    z_end = max(0.45, min(z_end, 1.4))
    cx_end, cy_end = (bx0 + bx1) / 2, (by0 + by1) / 2 + 70 / z_end
    stops = route.get("labels", [])
    anchors = []
    labels = ""
    for i, s_ in enumerate(stops):
        px, py = xy(s_["lon"], s_["lat"])
        # default sides as on the approved Phase 0 board: the start below its pin, every later stop above its pin
        first = i == 0
        lw, lh = label_box(s_["name"], d["font"])
        anchors.append({"x": round(px, 1), "y": round(py, 1), "dx": s_.get("dx", 0),
                        "dy": s_.get("dy", 26 if first else -26), "ax": s_.get("ax", -50),
                        "ay": s_.get("ay", 0 if first else -100), "w": lw, "h": lh})
        # the wrapper carries the timed fade-in; the inner span carries the edge fade (a label the camera carries
        # toward the frame edge dissolves before it is cut off: probe staysInFrame, 2026-10-18)
        # the camera carries labels and pins off the frame on purpose (faded at the edge): data-layout-allow-overflow
        labels += (f'<div class="lbl" id="l{i}" data-layout-allow-overflow><span data-role="label">'
                   f'{html.escape(s_["name"])}</span></div><div class="pin" id="p{i}" data-layout-allow-overflow></div>')
    css = f"""
#cam {{ position: absolute; inset: 0; perspective: 1300px; perspective-origin: 50% 0%;
  background: {'linear-gradient(#2A231C, #3B3229)' if direction == 'dusk' else 'linear-gradient(#E4DCCB, #EDE6D7)'}; }}
#world {{ position: absolute; left: 0; top: 0; width: {BW}px; height: {BH}px; transform-origin: 0 0; }}
#base {{ position: absolute; inset: 0; background: url("assets/base.png") 0 0 / {BW}px {BH}px no-repeat;
  filter: {d['filter']}; }}
#tint {{ position: absolute; inset: 0; background: {d['overlay']}; }}
svg {{ position: absolute; left: 0; top: 0; overflow: visible; }}
#route {{ fill: none; stroke: {d['route']}; stroke-width: 6; stroke-linecap: round; stroke-linejoin: round; }}
#cr {{ position: absolute; right: 110px; bottom: 60px; color: {d['title']};
  font: 500 15px/1 "Inter"; letter-spacing: .06em; }}
#tip {{ fill: {d['route']}; }}
#screen {{ position: absolute; inset: 0; }}
.pin {{ position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; border-radius: 50%;
  border: 3px solid {d['route']}; background: transparent; }}
.lbl {{ position: absolute; white-space: nowrap; font: 500 52px/1 "{d['font']}"; color: {d['label']};
  letter-spacing: {'.01em' if d['font'] == 'Newsreader' else '.03em'}; }}
#vig {{ position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse at 50% 50%, transparent 58%, rgba(30,20,10,.22) 100%); }}
#ttl {{ position: absolute; left: 110px; bottom: 96px; color: {d['title']}; }}
#ttl .t {{ font: 450 58px/1.05 "Newsreader"; letter-spacing: -.005em; }}
#ttl .m {{ font: 500 36px/1 "Inter"; letter-spacing: .16em; text-transform: uppercase; margin-top: 16px;
  font-variant-numeric: tabular-nums; }}
"""
    # the world is the whole base map, far larger than the frame by design (the camera moves it): HyperFrames'
    # escaped_container layout check is told so with data-layout-allow-overflow
    body = (f'<div id="cam"><div id="world" data-layout-allow-overflow><div id="base"></div><div id="tint"></div>'
            f'<svg width="{BW}" height="{BH}"><path id="route" data-geometry="route" d="{path}"/><circle id="tip" r="11" cx="{sx:.1f}" cy="{sy:.1f}"/></svg>'
            f'</div></div><div id="screen">{labels}</div><div id="vig"></div>'
            f'<div id="ttl"><div class="t a" data-role="title">{html.escape(title)}</div>'
            f'<div class="m a" data-role="sub">{html.escape(miles)}</div></div>'
            f'<div id="cr" class="a" data-role="credit">{html.escape(credit)}</div>')
    n = len(stops)
    script = f"""
const W = {W}, H = {H}, world = document.getElementById("world"), r = document.getElementById("route"),
      tip = document.getElementById("tip"), L = r.getTotalLength();
r.style.strokeDasharray = L; r.style.strokeDashoffset = L;
const P = {{ p: 0, z: 1.25 }}, TILT = {tilt};
const S = r.getPointAtLength(0), E = r.getPointAtLength(L);
const CX_END = {cx_end:.1f}, CY_END = {cy_end:.1f}, Z_END = {z_end:.3f}, A = {json.dumps(anchors)}, BW = {BW}, BH = {BH};
const lbls = A.map((_, i) => document.getElementById("l" + i)), pins = A.map((_, i) => document.getElementById("p" + i)),
      spans = lbls.map(l => l.firstElementChild);
// where the line passes each stop (nearest point on the drawn path): a stop's pin and label appear as the tip
// reaches it, not on a schedule (three-stop maps put the middle town anywhere along the line)
const FR = A.map(a => {{ let best = 0, bd = 1e18;
  for (let k = 0; k <= 600; k++) {{ const q = r.getPointAtLength(L * k / 600), dd = (q.x - a.x) ** 2 + (q.y - a.y) ** 2;
    if (dd < bd) {{ bd = dd; best = k / 600; }} }}
  return best; }});
function place() {{
  const q = r.getPointAtLength(P.p * L);
  r.style.strokeDashoffset = L * (1 - P.p);
  tip.setAttribute("cx", q.x); tip.setAttribute("cy", q.y);
  tip.setAttribute("r", 11 / P.z); r.style.strokeWidth = 5 / P.z;   // same size on screen through the zoom
  // camera target: follows the tip early, eases to the whole route at the end
  const k = Math.min(1, Math.max(0, (P.p - 0.55) / 0.45)), ke = k * k * (3 - 2 * k);
  let cx = q.x * (1 - ke) + CX_END * ke, cy = q.y * (1 - ke) + CY_END * ke;
  // never show the edge of the base map: keep the viewport inside it (centre it when it is wider than the map)
  const hw = W / 2 / P.z, hh = H / 2 / P.z;
  cx = BW < 2 * hw ? BW / 2 : Math.min(Math.max(cx, hw), BW - hw);
  cy = BH < 2 * hh ? BH / 2 : Math.min(Math.max(cy, hh), BH - hh);
  // origin at the camera target: scaling keeps it fixed, the translate puts it at the frame's centre of interest
  world.style.transformOrigin = `${{cx}}px ${{cy}}px`;
  world.style.transform = `translate(${{W / 2 - cx}}px, ${{H * 0.5 - cy}}px) scale(${{P.z}})` +
    (TILT ? ` rotateX(${{TILT}}deg)` : "");
  // labels and pins live in screen space at a constant size; flat projection of their world point
  A.forEach((a, i) => {{
    const sx = W / 2 + (a.x - cx) * P.z, sy = H * 0.5 + (a.y - cy) * P.z * (TILT ? Math.cos(TILT * Math.PI / 180) : 1);
    pins[i].style.left = sx + "px"; pins[i].style.top = sy + "px";
    lbls[i].style.left = (sx + a.dx) + "px"; lbls[i].style.top = (sy + a.dy) + "px";
    lbls[i].style.transform = `translate(${{a.ax}}%, ${{a.ay}}%)`;
    const w = a.w, h = a.h;
    const lx = sx + a.dx + a.ax / 100 * w, ly = sy + a.dy + a.ay / 100 * h;
    const m = Math.min(lx, W - (lx + w), ly, H - (ly + h));
    spans[i].style.opacity = Math.max(0, Math.min(1, (m - 24) / 96));
    const on = i === 0 ? 1 : Math.max(0, Math.min(1, (P.p - FR[i] + 0.03) / 0.03));   // full as the tip arrives
    lbls[i].style.opacity = on; pins[i].style.opacity = on;
  }});
}}
place();
// the title block and credit start hidden outside the timeline: a tl.set at 0 does not render while the playhead sits
// exactly at 0, so frame 0 could show them (HyperFrames lint gsap_timeline_set_initial_hide)
gsap.set(".a", {{ opacity: 0, y: 10 }});
tl.to(P, {{ p: 1, duration: T - 1.9, ease: "power2.inOut", onUpdate: place }}, 0.35);
tl.to(P, {{ z: Z_END, duration: T - 1.2, ease: "sine.inOut", onUpdate: place }}, 0.2);
tl.to("#ttl .a", {{ opacity: 1, y: 0, duration: 0.8, ease: "power2.out", stagger: 0.15 }}, {title_at});
// the credit is small and independent of the title's timing: on screen by 1 s on every map (form assertion
// credit-on-screen), even when the title waits for the camera
tl.to("#cr", {{ opacity: 0.55, y: 0, duration: 0.5, ease: "power2.out" }}, 0.3);
// the final hold breathes: absolute values, after the zoom has landed. A relative "+=" tween overlapping the zoom read
// its start value on first render, so frames depended on seek order and multi-worker renders jumped at T - 1.3 s
// (motion-system review 2026-10-18)
tl.fromTo(P, {{ z: Z_END }}, {{ z: Z_END + 0.02 / 1.2, duration: 1.0, ease: "none", immediateRender: false,
  onUpdate: place }}, T - 1.0);
"""
    return body, script, css, ("Inter", "Newsreader"), {"base.png": str(base_png)}
