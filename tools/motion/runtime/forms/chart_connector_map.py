"""Connector map (chart / connector-map): the documentary style's stage. Badges on a ground, a pulse on the badge being
talked about, ropes that draw out to who it connects to, a legend, and a camera that never stops. Johnny Harris effect A
(study 2026-10-johnny-harris, motion/01-badge-connectors) made ours; promoted on 2026-10-26 from the cold open's
hand-built builder (VID-2026-09-ai-agent-evolution/assets/motion/chart-connector-openclaw-cold-open/builder.py, which
Sid approved in the night atlas: "The night cold-open looks good."), with the badges, edges and pulses moved into
form_params so any video can use it.

form_params:
  nodes:  {id: {"xy": [x, y], "name": "OpenClaw", "sub": "OPENAI", "logo": "openclaw", "scale": 1.29}}
          logo is a folder in workspace/4-Resources/third-party-logos; the look picks the file (night: <logo>-white.png,
          or "logo_file" to pin one, e.g. "muse-color.png")
  edges:  [{"id": "muse", "from": "openclaw", "to": "muse", "solid": false, "bend": -0.16, "t0": 0.897, "t1": 3.054,
            "labels": [["quote", "\u201cheavily inspired\u201d"], ["credit", "Nat Friedman, Meta"]], "label_t": 2.70}]
          solid = documented implementation lineage only (the beaded rope); dashed = the same idea elsewhere
  pulses: [["openclaw", 0.0], ["dots", 3.66]]   effect A's pulse, each at its start time
  legend: true (default) | false
  dim:    [["cursor", 3.2]]   badges that step back (to 0.45) at a time, so the end isn't only the camera push
Line timing defaults to effect A's fitted draw (sine.out, 0.897 s start, about 2.2 s); the camera is A's linear push
(2.46 % a second) with a slight drift up and right. Looks come from ctx["variant"]: sf-night (the documentary style's
picked look), sf-atlas, sf-tiles.
"""

from __future__ import annotations

import html
import math
import random

LOGOS = "workspace/4-Resources/third-party-logos"
ACCENT = (91, 140, 255)  # Sid's brand blue #5B8CFF

LOOK = {
    "sf-night": {
        "ground": "#111214", "ink": "#ECECE8", "sub": "#8B909A", "rope": "#E4E5E2", "bead": "#111214",
        "dash": "#9AA0AA", "badge": "octagon", "r": 64, "logo": {"openclaw": "openclaw-white.png", "muse": "muse-color.png",
        "dots": "dots-white.png", "codex": "codex-white.png"}, "pulse_a": 0.50, "glow_a": 0.60, "rope_w": 5,
        # critic r3 tickets: the rope meets the octagon's flat side flush; one screen-fixed vignette, darker top left
        "pad": 0, "vignette": "rgba(0,0,0,.62)",
    },
    "sf-atlas": {
        "ground": "#F7F7F4", "ink": "#191714", "sub": "#6F685E", "rope": "#2B222B", "bead": "#F4F4F1",
        "dash": "#3A3530", "badge": "disc", "r": 62, "logo": {"openclaw": "openclaw-color.png", "muse": "muse-color.png",
        "dots": "dots-black.png", "codex": "codex-color.png"}, "pulse_a": 0.42, "glow_a": 0.55, "rope_w": 6,
    },
    "sf-tiles": {
        "ground": "#0D0D0F", "ink": "#F2F2EF", "sub": "#8B909A", "rope": "#E4E5E2", "bead": "#0D0D0F",
        "dash": "#A3A8B1", "badge": "tile", "r": 84, "logo": {}, "pulse_a": 0.46,
        "glow_a": 0.60, "rope_w": 7,
    },
}
BEAD_GAP, BEAD_R = 24, 3.3


def _rgba(c, a):
    return f"rgba({c[0]},{c[1]},{c[2]},{a})"


def _edge_geom(a, b, bend, ra, rb, pad=6):
    """Quadratic curve from the edge of badge a to the edge of badge b, bowed by `bend` of its length."""
    (x0, y0), (x1, y1) = a, b
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    nx, ny = -dy / L, dx / L
    cx, cy = (x0 + x1) / 2 + nx * bend * L, (y0 + y1) / 2 + ny * bend * L

    def q(t):
        u = 1 - t
        return u * u * x0 + 2 * u * t * cx + t * t * x1, u * u * y0 + 2 * u * t * cy + t * t * y1

    pts = [q(i / 400) for i in range(401)]
    start = next(i for i, p in enumerate(pts) if math.hypot(p[0] - x0, p[1] - y0) > ra + pad)
    end = next(i for i in range(400, -1, -1) if math.hypot(pts[i][0] - x1, pts[i][1] - y1) > rb + pad)
    seg = pts[start:end + 1]
    d = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in seg)
    mid = q(0.5)
    return d, mid, (nx, ny)


def _contours(w, h, ink):
    """Faint map-like contour rings for the atlas ground (decoration, not geography); fixed seed."""
    rnd = random.Random(7)
    out = []
    for cx, cy, n in ((300, 860, 9), (1650, 230, 8), (1180, 980, 6), (180, 160, 5), (1800, 1000, 5)):
        ph = [rnd.uniform(0, 6.28) for _ in range(3)]
        for k in range(n):
            r0 = 60 + k * 34
            pts = []
            for i in range(121):
                t = i / 120 * 2 * math.pi
                r = r0 * (1 + 0.10 * math.sin(3 * t + ph[0]) + 0.06 * math.sin(5 * t + ph[1]) + 0.04 * math.sin(2 * t + ph[2] + k * .3))
                pts.append(f"{cx + r * math.cos(t):.1f},{cy + r * 0.72 * math.sin(t):.1f}")
            out.append(f'<polyline points="{" ".join(pts)}" />')
    return (f'<svg class="ground-art" viewBox="-200 -120 {w + 400} {h + 240}" width="{w + 400}" height="{h + 240}" '
            f'style="left:-200px;top:-120px"><g fill="none" stroke="{ink}" stroke-opacity="0.045" stroke-width="1.6">'
            + "".join(out) + "</g></svg>")


def _terrain(w, h):
    return (f'<svg class="ground-art" viewBox="0 0 {w + 400} {h + 240}" width="{w + 400}" height="{h + 240}" '
            'style="left:-200px;top:-120px"><filter id="tn"><feTurbulence type="fractalNoise" baseFrequency="0.0035" '
            'numOctaves="4" seed="11"/><feColorMatrix values="0 0 0 0 0.62  0 0 0 0 0.66  0 0 0 0 0.74  0 0 0 1.6 -0.55"/>'
            f'</filter><rect width="100%" height="100%" filter="url(#tn)" opacity="0.16"/></svg>')


def _scene(params):
    nodes = {k: {"xy": tuple(n["xy"]), "name": n.get("name", k), "sub": n.get("sub", ""), "scale": n.get("scale", 1.0),
                 "logo": n.get("logo", k), "logo_file": n.get("logo_file")} for k, n in (params.get("nodes") or {}).items()}
    edges = [(e["id"], e["from"], e["to"], bool(e.get("solid")), e.get("bend", 0.14), e.get("t0", 0.897),
              e.get("t1", 3.054), [tuple(x) for x in e.get("labels") or []], e.get("label_t", 2.7))
             for e in params.get("edges") or []]
    pulses = [tuple(p) for p in params.get("pulses") or []]
    return nodes, edges, pulses


def from_spec(spec, params, ctx):
    v = ctx.get("variant") or "sf-night"
    S = dict(LOOK.get(v, LOOK["sf-night"]))
    NODES, EDGES, PULSES = _scene(params)
    if not NODES:
        raise ValueError("connector-map needs form_params.nodes (see this module's docstring)")
    suffix = {"sf-night": "white", "sf-atlas": "color", "sf-tiles": "tile"}.get(v, "white")
    S["logo"] = {k: n["logo_file"] or f'{n["logo"]}-{suffix}.png' for k, n in NODES.items()}
    W, H = spec["canvas"]["w"], spec["canvas"]["h"]
    R = S["r"]
    rad = lambda nid: round(R * NODES[nid].get("scale", 1.0))  # noqa: E731
    root = ctx["root"]
    assets = {}
    for k, f in S["logo"].items():
        assets[f] = root / LOGOS / NODES[k]["logo"] / f

    # ground (inside the camera, so the push moves the "map")
    if v == "sf-atlas":
        ground = _contours(W, H, "#191714")
    elif v == "sf-night":
        ground = _terrain(W, H)
    else:
        ground = ""

    # edges
    svg_defs, svg_lines, labels, js = [], [], [], []
    for eid, a, b, solid, bend, t0, t1, lab, lt in EDGES:
        d, mid, (nx, ny) = _edge_geom(NODES[a]["xy"], NODES[b]["xy"], bend, rad(a), rad(b), S.get("pad", 6))
        if solid:
            svg_lines.append(f'<path id="glow-{eid}" class="glow" d="{d}"/><path id="line-{eid}" class="rope" d="{d}"/>'
                             f'<g id="beads-{eid}"></g>')
        else:
            svg_defs.append(f'<mask id="m-{eid}" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">'
                            f'<path id="reveal-{eid}" d="{d}" stroke="#fff" stroke-width="{S["rope_w"] + 10}" fill="none" '
                            'stroke-linecap="round"/></mask>')
            svg_lines.append(f'<path id="line-{eid}" class="dashed" d="{d}" mask="url(#m-{eid})"/>')
        # label beside the curve's midpoint, on whichever side is farther from every badge, pushed clear of the line
        # by the label box's extent along the normal (estimated from the copy sizes in the css below)
        lw = max(len(t) * (0.56 * 32 if r == "quote" else 0.55 * 26) for r, t in lab)
        lh = sum(36 if r == "quote" else 30 for r, _ in lab)
        off = abs(nx) * lw / 2 + abs(ny) * lh / 2 + 22

        def clear(pt):
            return min(math.hypot(pt[0] - n["xy"][0], pt[1] - n["xy"][1]) for n in NODES.values())
        lx, ly = max(((mid[0] + sg * nx * off, mid[1] + sg * ny * off) for sg in (1, -1)), key=clear)
        rows = "".join(f'<div class="el-{role}" data-role="{role}">{html.escape(text)}</div>' for role, text in lab)
        labels.append(f'<div class="edge-label" id="lab-{eid}" style="left:{lx:.0f}px;top:{ly:.0f}px">{rows}</div>')
        draw_target = f"line-{eid}" if solid else f"reveal-{eid}"
        js.append(f"""
(() => {{
  const p = document.getElementById("{draw_target}"), L = p.getTotalLength();
  const els = [p{', document.getElementById("glow-' + eid + '")' if solid else ''}];
  for (const el of els) {{ el.style.strokeDasharray = L + " " + L; el.style.strokeDashoffset = L; }}
  const st = {{ a: 0 }};
  const draw = () => {{ for (const el of els) el.style.strokeDashoffset = L * (1 - st.a); }};
  tl.set(st, {{ a: 0, onUpdate: draw }}, 0);
  tl.to(st, {{ a: 1, ease: "sine.out", duration: {t1 - t0:.3f}, onUpdate: draw }}, {t0});""")
        if solid:  # beads appear as the rope passes them (inverse of GSAP's own sine.out, by bisection)
            js.append(f"""
  const g = document.getElementById("beads-{eid}"), ez = gsap.parseEase("sine.out");
  for (let s = {BEAD_GAP / 2}; s < L; s += {BEAD_GAP}) {{
    const q = p.getPointAtLength(s), c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    c.setAttribute("cx", q.x); c.setAttribute("cy", q.y); c.setAttribute("r", {BEAD_R}); c.setAttribute("class", "bead");
    c.style.opacity = 0; g.appendChild(c);
    let lo = 0, hi = 1; const want = s / L;
    for (let i = 0; i < 40; i++) {{ const m = (lo + hi) / 2; if (ez(m) < want) lo = m; else hi = m; }}
    tl.set(c, {{ opacity: 1 }}, {t0} + hi * {t1 - t0:.3f});
  }}""")
        js.append(f"""
  gsap.set("#lab-{eid}", {{ opacity: 0, y: 10 }});
  tl.to("#lab-{eid}", {{ opacity: 1, y: 0, ease: "expo.out", duration: 0.35 }}, {lt});
}})();""")

    # pulses (A's recipe: linear rise, two dips, linear fade), drawn under the badges
    pulse_html, pulse_js = [], []
    for nid, off in PULSES:
        x, y = NODES[nid]["xy"]
        pr = rad(nid) * 2.6
        pulse_html.append(f'<div class="pulse" id="pulse-{nid}" style="left:{x - pr:.0f}px;top:{y - pr:.0f}px;'
                          f'width:{2 * pr:.0f}px;height:{2 * pr:.0f}px"></div>')
        pulse_js.append(f"""
gsap.set("#pulse-{nid}", {{ opacity: 0 }});
tl.to("#pulse-{nid}", {{ opacity: 1, ease: "none", duration: 0.542 }}, {off + 0.042:.3f});
tl.set("#pulse-{nid}", {{ opacity: 0.5 }}, {off + 0.667:.3f}); tl.set("#pulse-{nid}", {{ opacity: 1 }}, {off + 0.751:.3f});
tl.set("#pulse-{nid}", {{ opacity: 0.55 }}, {off + 0.876:.3f}); tl.set("#pulse-{nid}", {{ opacity: 0.8 }}, {off + 0.959:.3f});
tl.to("#pulse-{nid}", {{ opacity: 0, ease: "none", duration: 0.709 }}, {off + 0.959:.3f});""")

    # badges and their labels
    badges = []
    for nid, n in NODES.items():
        x, y = n["xy"]
        sub = f'<div class="b-sub" data-role="sub" data-group="b-{nid}">{html.escape(n["sub"])}</div>' if n["sub"] else ""
        r = rad(nid)
        badges.append(f'<div class="badge {S["badge"]}" id="b-{nid}" style="left:{x - r}px;top:{y - r}px;width:{2 * r}px;'
                      f'height:{2 * r}px">'
                      f'<div class="frame"></div><div class="face"><img src="assets/{S["logo"][nid]}" alt=""/></div></div>'
                      f'<div class="b-label" id="bl-{nid}" style="left:{x}px;top:{y + r + 14}px"><div class="b-name" data-role="label" data-group="b-{nid}">'
                      f'{html.escape(n["name"])}</div>{sub}</div>')

    legend = ('<div id="legend"><div class="lg"><svg width="56" height="12"><line x1="4" y1="6" x2="52" y2="6" class="lg-glow"/><line x1="4" y1="6" x2="52" y2="6" class="lg-solid"/>'
              '<circle cx="12" cy="6" r="1.7" class="lg-bead"/><circle cx="28" cy="6" r="1.7" class="lg-bead"/>'
              '<circle cx="44" cy="6" r="1.7" class="lg-bead"/></svg>'
              '<span data-role="caption">documented link</span></div><div class="lg"><svg width="56" height="12">'
              '<line x1="4" y1="6" x2="52" y2="6" class="lg-dash"/></svg><span data-role="caption">same idea</span></div></div>')

    vignette = '<div id="vignette"></div>' if S.get("vignette") else ""
    # under the map, as on the agents Short: it shades the ground, never the labels (text_occluded otherwise)
    body = (f'<div id="ground"></div>{vignette}<div id="cam">{ground}{"".join(pulse_html)}'
            f'<svg id="lines" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><defs>{"".join(svg_defs)}</defs>'
            f'{"".join(svg_lines)}</svg>{"".join(badges)}{"".join(labels)}</div>{legend if params.get("legend", True) else ""}')

    # camera: A's linear push (2.46 %/s) and a slight drift up-right, over the whole render (tail included)
    cam_js = """
gsap.set("#cam", { x: 0, y: 0, scale: 1, transformOrigin: "1100px 560px" });
tl.to("#cam", { x: 20 * (T + TAIL) / 8, y: -30 * (T + TAIL) / 8, scale: 1 + 0.0246 * (T + TAIL), ease: "none", duration: T + TAIL }, 0);
"""
    tile = S["badge"] == "tile"
    css = f"""
#ground {{ position: absolute; inset: 0; background: {S['ground']}; }}
#cam {{ position: absolute; left: 0; top: 0; width: {W}px; height: {H}px; }}
#vignette {{ position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(ellipse 72% 68% at 56% 58%, rgba(0,0,0,0) 46%, {S.get('vignette', 'rgba(0,0,0,0)')} 100%),
              linear-gradient(160deg, {S.get('vignette', 'rgba(0,0,0,0)')} 0%, rgba(0,0,0,0) 34%); }}
.ground-art {{ position: absolute; }}
#lines {{ position: absolute; left: 0; top: 0; overflow: visible; }}
.pulse {{ position: absolute; border-radius: 50%;
  background: radial-gradient(circle closest-side, {_rgba(ACCENT, S['pulse_a'])} 0%, {_rgba(ACCENT, S['pulse_a'])} 73%, {_rgba(ACCENT, 0)} 100%); }}
.rope {{ fill: none; stroke: {S['rope']}; stroke-width: {S['rope_w']}; stroke-linecap: round; }}
.glow {{ fill: none; stroke: {_rgba(ACCENT, S['glow_a'])}; stroke-width: {S['rope_w'] * 2.6:.0f}; stroke-linecap: round; filter: blur(4px); }}
.bead {{ fill: {S['bead']}; }}
.dashed {{ fill: none; stroke: {S['dash']}; stroke-width: {S['rope_w'] - 1}; stroke-dasharray: 16 12; stroke-linecap: butt; }}
.badge {{ position: absolute; width: {2 * R}px; height: {2 * R}px; }}
.badge .frame, .badge .face {{ position: absolute; inset: 0; }}
.badge .face {{ display: flex; align-items: center; justify-content: center; }}
.badge img {{ width: {'100%' if tile else '64%'}; height: {'100%' if tile else '64%'}; object-fit: contain; }}
.octagon .frame {{ background: #E9E9E6; clip-path: polygon(29.3% 0, 70.7% 0, 100% 29.3%, 100% 70.7%, 70.7% 100%, 29.3% 100%, 0 70.7%, 0 29.3%); }}
.octagon .face {{ inset: 4px; background: #1D1F25; clip-path: polygon(29.3% 0, 70.7% 0, 100% 29.3%, 100% 70.7%, 70.7% 100%, 29.3% 100%, 0 70.7%, 0 29.3%); }}
.disc .frame {{ border-radius: 50%; background: #FFFFFF; box-shadow: 0 0 0 2px #191714, 0 8px 22px rgba(25,23,20,.16); }}
.disc .face {{ border-radius: 50%; }}
.tile .frame {{ border-radius: 22%; box-shadow: 0 10px 30px rgba(0,0,0,.45); }}
.tile img {{ border-radius: 22%; }}
.b-label {{ position: absolute; transform: translateX(-50%); text-align: center; white-space: nowrap; color: {S['ink']}; }}
.b-name {{ font: 650 {42 if tile else 38}px/1.05 "Inter"; letter-spacing: -0.015em; }}
.b-sub {{ margin-top: 20px; font: 600 26px/1 "Inter"; letter-spacing: .1em; color: {S['sub']}; }}
.edge-label {{ position: absolute; transform: translate(-50%, -50%); text-align: center; white-space: nowrap; color: {S['ink']}; }}
.el-quote {{ font: 600 32px/1.1 "Inter"; letter-spacing: -0.01em; }}
.el-credit {{ margin-top: 12px; font: 500 26px/1 "Inter"; color: {S['sub']}; }}
.el-caption {{ font: 600 26px/1 "Inter"; color: {S['sub']}; letter-spacing: .01em; }}
#legend {{ position: absolute; left: 50%; bottom: 66px; transform: translateX(-50%); display: flex; gap: 40px;
  font: 500 26px/1 "Inter"; color: {S['sub']}; }}
.lg {{ display: flex; align-items: center; gap: 12px; }}
.lg-solid {{ stroke: {S['rope']}; stroke-width: 6; stroke-linecap: round; }}
.lg-glow {{ stroke: {_rgba(ACCENT, S['glow_a'])}; stroke-width: 14; stroke-linecap: round; filter: blur(3px); }}
.lg-bead {{ fill: {S['bead']}; }}
.lg-dash {{ stroke: {S['dash']}; stroke-width: 3; stroke-dasharray: 9 7; }}
"""
    dim_js = "".join(f'tl.to("#b-{n}, #bl-{n}", {{opacity: 0.45, ease: "power1.inOut", duration: 0.8}}, {t});'
                     for n, t in params.get("dim") or [])
    return body, cam_js + "".join(pulse_js) + "".join(js) + dim_js, css, ("Inter",), assets
