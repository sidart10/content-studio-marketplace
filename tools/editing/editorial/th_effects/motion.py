"""Motion effects: the camera or a drawn line does the work. From the 2026-10-19 tenfoldmarc study (zoom-through cut,
chart grow), and Sid's favourite vlog join (the zoom transition, device picks 2026-10-18), brought to talking-head.

  zoom-through  a fast push into the frame with blur to black (the speed lines are gone: Sid, sampler N002, "I do not
                like that line zooming effect"), then the take bursts back out of a
                blur: a beat change between two thoughts (about 0.7 s; no sound by default)
  chart-line    a line chart draws across the headroom, its baseline just behind his hair; the last segment climbs
                in the accent to a ringed peak with its number
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import IN, OUT, esc, t
from ._head import face_in, punch_before, wraps

KINDS = ("zoom-through", "chart-line")
RESTAGE = ("zoom-through",)  # auto punch-ins skip these lines
BEHIND = ("chart-line",)
OWN_LABEL = KINDS

P3 = '"power3.out"'

CSS = """
.th-zt-black { position: absolute; inset: 0; background: #0b0a09; }
.th-cl { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; overflow: visible; }
.th-cl-peak { position: absolute; font-weight: 900; font-size: 64px; letter-spacing: -0.04em; line-height: 1; white-space: nowrap; }
.th-cl-slab { position: absolute; left: 96px; width: 888px; border-radius: 28px; background: rgba(250,250,248,.96); box-shadow: 0 18px 40px rgba(25,23,20,.18); }
.th-cl-cap { position: absolute; font-weight: 600; font-size: 22px; letter-spacing: 0.14em; text-transform: uppercase; white-space: nowrap; }
"""

EXAMPLE = {
    "zoom-through": {"kind": "zoom-through", "out": 1.8},
    "chart-line": {"kind": "chart-line", "values": [12, 14, 13, 16, 15, 44], "peak": "+190%", "caption": "views, week 6"},
}


def render(ctx, e):
    return {"zoom-through": _zoom, "chart-line": _chart}[e["kind"]](ctx, e)


def _zoom(ctx, e):
    eid, at = ctx.eid, ctx.at
    fx, fy, fw, fh = face_in(ctx)
    # push into the frame below the chin (into the shirt), not into the face: the face would read as a mouth zoom
    focus = e.get("focus") or [fx + fw / 2, min(1700, fy + fh + 140)]
    ox, oy = float(focus[0]), float(focus[1])
    punch = punch_before(ctx)
    w = wraps(ctx)
    push, dark = float(e.get("push", 0.28)), 0.08
    html = (f'<div id="{eid}" style="--fx:{ox:.0f}px;--fy:{oy:.0f}px">'

            f'<div class="th-zt-black" id="{eid}-bk"></div></div>')
    ctx.js(f'tl.set("{w}", {{ transformOrigin: "{ox:.0f}px {oy:.0f}px" }}, {t(at)});')
    ctx.js(f'tl.to("{w}", {{ scale: {2.6 * punch:.3f}, filter: "blur(14px)", duration: {push}, ease: {IN} }}, {t(at)});')
    ctx.hide(f"#{eid}-bk")
    ctx.js(f'tl.fromTo("#{eid}-bk", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.12, ease: {IN}, immediateRender: false }}, {t(at + push - 0.12)});')
    burst = at + push + dark
    ctx.js(f'tl.set("{w}", {{ scale: {1.7 * punch:.3f}, filter: "blur(12px)" }}, {t(burst)});')
    ctx.js(f'tl.to("{w}", {{ scale: {punch}, filter: "blur(0px)", duration: 0.38, ease: {OUT} }}, {t(burst)});')
    ctx.js(f'tl.to("#{eid}-bk", {{ opacity: 0, duration: 0.16, ease: {P3} }}, {t(burst)});')
    ctx.js(f'tl.set("{w}", {{ transformOrigin: "50% 40%", clearProps: "filter" }}, {t(burst + 0.4)});')
    ctx.place({"effect": ctx.i, "kind": "zoom-through", "focus": [round(ox), round(oy)], "black_at": round(at + push, 2)})
    return [("front", html)]


def _chart(ctx, e):
    """A full-frame line chart behind Sid, rebuilt against the reference frame by frame (tenfoldmarc chart grow) after
    Sid called the first one "extremely weak... horrendous" (sampler v01 N005): faint vertical grid lines, a dashed
    baseline at hair height, a line with ringed nodes drawn on by a glowing dot that travels along it, then the last
    segment climbs steeply in the accent with a filled wedge under it, dashed guides from the peak, and a pulsing
    peak. All of it sits in the behind layer, so the line passes behind his head. Ink on light rooms, paper on dark."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    vals = [float(v) for v in e["values"]]
    dark = e.get("tone", "dark") == "dark"
    ink = "#191714" if dark else "#FAFAF8"
    acc = "var(--accent)"
    base = float(e.get("y", ctx.top + 70))   # the flat run crosses behind his hair
    peak_y = ctx.safe_top + 40
    lo, hi = min(vals), max(vals)
    x0, x1 = 60, 1000
    n = len(vals)
    flat_top = base - 70  # the flat values move a little; the last one is the climb
    pts = []
    for k, v in enumerate(vals[:-1]):
        x = x0 + (x1 - x0) * k / (n - 1)
        frac = (v - lo) / (hi - lo) if hi > lo else 0.5
        pts.append((x, base - (base - flat_top) * min(1.0, frac * 2.5)))
    pts.append((x1, peak_y))
    seg = lambda p, q: ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5  # noqa: E731
    flat_len = sum(seg(pts[k], pts[k + 1]) for k in range(n - 2))
    climb_len = seg(pts[-2], pts[-1])
    flat = " ".join(f"{x:.0f},{y:.0f}" for x, y in pts[:-1])
    (ax, ay), (bx, by) = pts[-2], pts[-1]
    grid = "".join(f'<line x1="{x}" y1="{peak_y - 40}" x2="{x}" y2="{base + 60}" stroke="{ink}" stroke-opacity=".10" stroke-width="2" />'
                   for x in range(x0, x1 + 1, 104))
    nodes = "".join(f'<g id="{eid}n{k}"><circle cx="{x:.0f}" cy="{y:.0f}" r="20" fill="none" stroke="{ink}" stroke-opacity=".35" stroke-width="3" />'
                    f'<circle cx="{x:.0f}" cy="{y:.0f}" r="9" fill="{ink}" /></g>' for k, (x, y) in enumerate(pts[:-1]))
    svg = (f'<svg class="th-cl" viewBox="0 0 1080 1920"><defs><linearGradient id="{eid}-gr" x1="0" y1="0" x2="0" y2="1">'
           f'<stop offset="0" stop-color="{acc}" stop-opacity=".55" /><stop offset="1" stop-color="{acc}" stop-opacity=".05" /></linearGradient>'
           f'<filter id="{eid}-gl" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation="9" /></filter>'
           f'<clipPath id="{eid}-cp"><rect id="{eid}-cr" x="{ax:.0f}" y="0" width="0" height="1920" /></clipPath></defs>'
           f'<g id="{eid}-grid">{grid}<line x1="{x0}" y1="{base:.0f}" x2="{x1 + 40}" y2="{base:.0f}" stroke="{ink}" stroke-opacity=".3" stroke-width="3" stroke-dasharray="10 12" /></g>'
           f'<polygon id="{eid}-area" points="{ax:.0f},{base:.0f} {ax:.0f},{ay:.0f} {bx:.0f},{by:.0f} {bx:.0f},{base:.0f}" fill="url(#{eid}-gr)" clip-path="url(#{eid}-cp)" />'
           f'<polyline id="{eid}-fl" points="{flat}" fill="none" stroke="{ink}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" '
           f'stroke-dasharray="{flat_len:.0f}" stroke-dashoffset="{flat_len:.0f}" />'
           f'<line id="{eid}-up" x1="{ax:.0f}" y1="{ay:.0f}" x2="{bx:.0f}" y2="{by:.0f}" stroke="{acc}" stroke-width="11" stroke-linecap="round" '
           f'stroke-dasharray="{climb_len:.0f}" stroke-dashoffset="{climb_len:.0f}" />{nodes}'
           f'<line id="{eid}-gv" x1="{bx:.0f}" y1="{peak_y - 60}" x2="{bx:.0f}" y2="{base:.0f}" stroke="{ink}" stroke-opacity=".35" stroke-width="3" stroke-dasharray="8 10" />'
           f'<line id="{eid}-gh" x1="{bx:.0f}" y1="{by:.0f}" x2="1080" y2="{by:.0f}" stroke="{acc}" stroke-opacity=".7" stroke-width="3" stroke-dasharray="8 10" />'
           f'<circle id="{eid}-glow" cx="{pts[0][0]:.0f}" cy="{pts[0][1]:.0f}" r="22" fill="{acc}" filter="url(#{eid}-gl)" />'
           f'<circle id="{eid}-dot" cx="{pts[0][0]:.0f}" cy="{pts[0][1]:.0f}" r="12" fill="{acc}" />'
           f'<circle id="{eid}-ring" cx="{bx:.0f}" cy="{by:.0f}" r="30" fill="none" stroke="{acc}" stroke-width="5" /></svg>')
    draw = float(e.get("draw", 0.7))
    climb = float(e.get("climb_at", at + 0.25 + draw + 0.1))
    ctx.hide(f"#{eid}-grid")
    ctx.js(f'tl.fromTo("#{eid}-grid", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35, ease: "sine.inOut", immediateRender: false }}, {t(at)});')
    ctx.js(f'tl.to("#{eid}-fl", {{ strokeDashoffset: 0, duration: {draw}, ease: "none" }}, {t(at + 0.25)});')
    # the glowing dot travels the line as it draws (keyframes through every node), then rides the climb to the peak
    kf = []
    for k in range(1, n - 1):
        kf.append(f'{{ attr: {{ cx: {pts[k][0]:.0f}, cy: {pts[k][1]:.0f} }}, duration: {draw / (n - 2):.3f}, ease: "none" }}')
    kf.append(f'{{ attr: {{ cx: {bx:.0f}, cy: {by:.0f} }}, duration: 0.55, ease: "power2.inOut", delay: {max(0.0, climb - (at + 0.25 + draw)):.2f} }}')
    for sel in (f"#{eid}-dot", f"#{eid}-glow"):
        ctx.hide(sel)
        ctx.js(f'tl.set("{sel}", {{ opacity: 1 }}, {t(at + 0.25)}); tl.to("{sel}", {{ keyframes: [{", ".join(kf)}] }}, {t(at + 0.25)});')
    for k in range(n - 1):
        ctx.hide(f"#{eid}n{k}")
        ctx.js(f'tl.fromTo("#{eid}n{k}", {{ opacity: 0, scale: 0.4, svgOrigin: "{pts[k][0]:.0f} {pts[k][1]:.0f}" }}, {{ opacity: 1, scale: 1, svgOrigin: "{pts[k][0]:.0f} {pts[k][1]:.0f}", duration: 0.25, ease: {OUT}, immediateRender: false }}, {t(at + 0.25 + draw * k / max(1, n - 2))});')
    # an undrawn round-capped line still shows its cap as a dot at the peak: hidden until the climb starts
    ctx.hide(f"#{eid}-up")
    ctx.js(f'tl.set("#{eid}-up", {{ opacity: 1 }}, {t(climb)});')
    ctx.js(f'tl.to("#{eid}-up", {{ strokeDashoffset: 0, duration: 0.55, ease: "power2.inOut" }}, {t(climb)});')
    ctx.js(f'tl.to("#{eid}-cr", {{ attr: {{ width: {bx - ax + 4:.0f} }}, duration: 0.55, ease: "power2.inOut" }}, {t(climb)});')
    for sel, d in ((f"#{eid}-gv", 0.5), (f"#{eid}-gh", 0.6)):
        ctx.hide(sel)
        ctx.js(f'tl.fromTo("{sel}", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3, ease: "sine.inOut", immediateRender: false }}, {t(climb + d)});')
    ctx.hide(f"#{eid}-ring")
    ctx.js(f'tl.fromTo("#{eid}-ring", {{ opacity: 0.9, scale: 0.5, svgOrigin: "{bx:.0f} {by:.0f}" }}, {{ opacity: 0, scale: 2.2, svgOrigin: "{bx:.0f} {by:.0f}", duration: 0.9, ease: "sine.out", repeat: 2, immediateRender: false }}, {t(climb + 0.55)});')
    label = ""
    if e.get("peak"):
        label = (f'<div class="th-cl-peak" id="{eid}-pv" style="right:{1080 - bx + 48:.0f}px;top:{by - 34:.0f}px;'
                 f'color:color-mix(in srgb, var(--accent) 82%, #000)">{esc(e["peak"])}</div>')
    cap = ""
    if e.get("caption"):
        cap = f'<div class="th-cl-cap" id="{eid}-cp2" style="left:{x0}px;top:{min(y for _, y in pts[:2]) - 58:.0f}px;color:{ink};opacity:.75">{esc(e["caption"])}</div>'
    fbits = ""
    if label or cap:
        fbits = f'<div id="{eid}-f">{label}{cap}</div>'
        if label:
            ctx.enter(f"#{eid}-pv", climb + 0.5, "y: 16", 0.3)
        if cap:
            ctx.enter(f"#{eid}-cp2", at + 0.2, "y: 10", 0.3)
        if out < ctx.end - 0.01:
            ctx.js(f'tl.to("#{eid}-f", {{ y: -60, opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.2)});')
    ctx.place({"effect": ctx.i, "kind": "chart-line", "base": round(base), "peak": [round(bx), round(by)]})
    return [("behind", f'<div id="{eid}">{svg}</div>')] + ([("front", fbits)] if fbits else [])


def lint(e, i):
    k, errs = e["kind"], []
    if e.get("label"):
        errs.append(f"effect {i} ({k}) takes no label line")
    if k == "zoom-through":
        if "out" in e and float(e["out"]) - float(e["at"]) < 0.7:
            errs.append(f"effect {i} zoom-through needs 0.7 s (push, black, burst)")
        f = e.get("focus")
        if f is not None and not (isinstance(f, list) and len(f) == 2):
            errs.append(f"effect {i} zoom-through focus is [x, y] in take pixels")
    if k == "chart-line":
        v = e.get("values", [])
        if not 3 <= len(v) <= 8:
            errs.append(f"effect {i} chart-line takes 3 to 8 values")
        if len(str(e.get("peak", ""))) > 8:
            errs.append(f"effect {i} chart-line peak label over 8 characters")
        if len(str(e.get("caption", ""))) > 28:
            errs.append(f"effect {i} chart-line caption over 28 characters")
        if e.get("tone", "dark") not in ("dark", "light"):
            errs.append(f"effect {i} chart-line tone is dark (ink, light rooms) or light (paper, dark rooms)")
    return errs
