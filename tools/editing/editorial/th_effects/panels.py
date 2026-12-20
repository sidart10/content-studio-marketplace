"""Panel effects: process shown as UI. From the 2026-10-19 tenfoldmarc study (checklist, pull-back reveal).

  checklist      an ink card in the headroom: a title, an "N of M" counter and progress line, rows that type in and
                 tick one by one (steps: "drop your clips, run the skill, post it")
  shell          the app around the model: an ink chip labelled "AI model" appears, an app window draws itself around
                 it on "the app around", and a tag ("= harness") lands on the closing word (Sid, sampler v02 N007:
                 "the app around the AI model, I think, should have a graphic there")
  window-reveal  the take pulls back into an app window on paper; a task panel beside it ticks off what the agent
                 did and a waveform "rendering" bar fills under it; then it pushes back in
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import math

from ._common import IN, OUT, esc, t

KINDS = ("checklist", "window-reveal", "shell")
RESTAGE = ("window-reveal", "shell")  # auto punch-ins skip these lines
OWN_LABEL = KINDS

P3, IO = '"power3.out"', '"power3.inOut"'

CSS = """
.th-sh { position: absolute; }
.th-sh svg { position: absolute; left: 0; top: 0; overflow: visible; }
.th-sh-bar { position: absolute; left: 0; right: 0; top: 0; height: 58px; display: flex; align-items: center; gap: 8px; padding: 0 20px; box-sizing: border-box; }
.th-sh-bar i { width: 14px; height: 14px; border-radius: 50%; background: #cfc9be; }
.th-sh-bar b { margin-left: auto; font-weight: 600; font-size: 28px; color: var(--graphite); }
.th-sh-chip { position: absolute; border-radius: 30px; background: var(--ink); box-shadow: 0 12px 26px rgba(25,23,20,.25); }
.th-sh-chip::before { content: ""; position: absolute; inset: 38px; border-radius: 12px; border: 6px solid var(--accent); }
.th-sh-chip span { position: absolute; width: 14px; height: 6px; border-radius: 2px; background: #8f897f; }
.th-sh-cap { position: absolute; left: 0; right: 0; text-align: center; font-weight: 800; font-size: 40px; letter-spacing: -0.01em; color: var(--ink); }
.th-sh-tag { position: absolute; padding: 12px 24px; border-radius: 999px; background: var(--ink); color: var(--paper); font-weight: 800; font-size: 36px; letter-spacing: -0.01em; white-space: nowrap; box-shadow: 0 10px 22px rgba(25,23,20,.2); }
.th-ck { position: absolute; box-sizing: border-box; padding: 22px 28px 24px; border-radius: 24px; background: var(--ink); color: var(--paper); box-shadow: 0 18px 40px rgba(25,23,20,.28); }
.th-ck .hd { display: flex; align-items: center; justify-content: space-between; font-weight: 700; font-size: 20px; letter-spacing: 0.18em; text-transform: uppercase; color: #b9b2a6; }
.th-ck .hd i { display: inline-block; width: 10px; height: 10px; margin-right: 10px; border-radius: 50%; background: var(--accent); vertical-align: 1px; }
.th-ck .ct { position: relative; height: 32px; min-width: 92px; border-radius: 16px; background: rgba(250,250,248,.12); font-weight: 700; font-size: 19px; letter-spacing: 0.04em; text-transform: none; color: var(--paper); text-align: center; line-height: 32px; }
.th-ck .ct span { position: absolute; inset: 0; opacity: 0; }
.th-ck .pr { height: 5px; margin: 14px 0 6px; border-radius: 3px; background: rgba(250,250,248,.14); overflow: hidden; }
.th-ck .pr b { display: block; width: 100%; height: 100%; background: var(--accent); transform-origin: 0 50%; transform: scaleX(0); }
.th-ck .rw { display: flex; align-items: center; gap: 16px; height: 54px; font-weight: 700; font-size: 32px; letter-spacing: -0.015em; }
.th-ck .bx { position: relative; flex: none; width: 34px; height: 34px; box-sizing: border-box; border: 3px solid rgba(250,250,248,.45); border-radius: 50%; }
.th-ck .bx b { position: absolute; inset: -3px; border-radius: 50%; background: var(--accent); color: var(--ink); font-size: 20px; font-weight: 900; display: flex; align-items: center; justify-content: center; transform: scale(0); }
.th-ck .rw .ch { display: none; }
.th-wr-mask { position: absolute; left: 0; top: 0; width: 1080px; height: 1920px; transform-origin: 540px 768px; }
.th-wr-bar { position: absolute; display: flex; align-items: center; justify-content: space-between; box-sizing: border-box; padding: 0 22px; height: 46px; border-radius: 18px 18px 0 0; background: #f3f0ea; border: 1.5px solid #e2ddd3; border-bottom: none; font-weight: 600; font-size: 20px; color: var(--ink); }
.th-wr-bar .dots { display: flex; gap: 8px; } .th-wr-bar .dots i { width: 12px; height: 12px; border-radius: 50%; background: #d6d0c5; }
.th-wr-panel { position: absolute; box-sizing: border-box; padding: 22px 24px 18px; border-radius: 22px; background: #fff; box-shadow: 0 20px 44px rgba(25,23,20,.14); }
.th-wr-panel .hd { font-weight: 600; font-size: 21px; color: var(--graphite); }
.th-wr-panel .hd i { display: inline-block; width: 10px; height: 10px; margin-right: 10px; border-radius: 50%; background: var(--accent); vertical-align: 1px; }
.th-wr-panel .ln { height: 3px; margin: 14px 0 10px; background: #ece8e1; overflow: hidden; border-radius: 2px; }
.th-wr-panel .ln b { display: block; width: 100%; height: 100%; background: var(--accent); transform-origin: 0 50%; transform: scaleX(0); }
.th-wr-panel .rw { display: flex; align-items: center; gap: 12px; height: 44px; font-weight: 600; font-size: 23px; color: var(--graphite); opacity: .75; }
.th-wr-panel .rw.on { color: var(--ink); opacity: 1; }
.th-wr-panel .st { position: relative; flex: none; width: 24px; height: 24px; }
.th-wr-panel .st .sp { position: absolute; inset: 0; box-sizing: border-box; border: 3px solid #e2ddd3; border-top-color: var(--accent); border-radius: 50%; opacity: 0; }
.th-wr-panel .st .ok { position: absolute; inset: 0; border-radius: 50%; background: var(--accent); color: var(--ink); font-size: 15px; font-weight: 900; display: flex; align-items: center; justify-content: center; transform: scale(0); }
.th-wr-rend { position: absolute; box-sizing: border-box; padding: 12px 18px 14px; border-radius: 0 0 18px 18px; background: #f3f0ea; border: 1.5px solid #e2ddd3; border-top: none; }
.th-wr-rend .lb { font-family: ui-monospace, Menlo, monospace; font-weight: 600; font-size: 17px; color: var(--graphite); }
.th-wr-rend .wv { position: relative; height: 40px; margin-top: 8px; border-radius: 8px; background: #e7e2d9; overflow: hidden; }
.th-wr-rend .wv svg { position: absolute; inset: 0; }
.th-wr-rend .fl { position: absolute; left: 0; top: 0; bottom: 0; width: 100%; transform-origin: 0 50%; transform: scaleX(0); background: color-mix(in srgb, var(--accent) 22%, transparent); border-right: 3px solid var(--accent); }
"""

EXAMPLE = {
    "shell": {"kind": "shell", "core": "AI model", "app": "the app", "tag": "= harness"},
    "checklist": {"kind": "checklist", "title": "Edit with Claude", "rows": ["Drop your clips", "Run the skill", "Post it"]},
    "window-reveal": {"kind": "window-reveal", "mark": "Claude", "title": "Working on",
                      "rows": ["Transcribed the take", "Cut 17 effect slots", "Built every effect", "Captions added", "Graded and mixed"]},
}


def render(ctx, e):
    return {"checklist": _checklist, "window-reveal": _window, "shell": _shell}[e["kind"]](ctx, e)


def _row_times(ctx, e, n, first, last):
    rows = e["rows"]
    out = []
    for j in range(n):
        r = rows[j]
        when = r.get("at") if isinstance(r, dict) else None
        out.append(float(when) if when is not None else first + (last - first) * j / max(1, n - 1))
    return out


def _txt(r):
    return r["text"] if isinstance(r, dict) else str(r)


def _checklist(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    rows = e["rows"]
    n = len(rows)
    w, h = 640, 98 + 54 * n
    y = int(e.get("y", max(ctx.safe_top, ctx.band - h - 6)))
    on = ' style="opacity:1"'
    cts = "".join(f'<span id="{eid}k{j}"{on if j == 0 else ""}>{j} of {n}</span>' for j in range(n + 1))
    body = ""
    for j, r in enumerate(rows):
        chars = "".join(f'<span class="ch" id="{eid}r{j}c{m}">{"&nbsp;" if ch == " " else esc(ch)}</span>' for m, ch in enumerate(_txt(r)))
        body += f'<div class="rw"><div class="bx"><b id="{eid}b{j}">&#10003;</b></div><div>{chars}</div></div>'
    html = (f'<div id="{eid}"><div class="th-ck" id="{eid}-card" style="left:{540 - w / 2:.0f}px;top:{y}px;width:{w}px">'
            f'<div class="hd"><span><i></i>{esc(e.get("title", "Steps"))}</span><div class="ct">{cts}</div></div>'
            f'<div class="pr"><b id="{eid}-pr"></b></div>{body}</div></div>')
    ctx.enter(f"#{eid}-card", at, "y: -24, scale: 0.96", 0.35)
    # rows type in quickly up front; ticks spread across the line (or on each row's own "at")
    for j, r in enumerate(rows):
        for m in range(len(_txt(r))):
            ctx.js(f'tl.set("#{eid}r{j}c{m}", {{ display: "inline" }}, {t(at + 0.25 + j * 0.12 + m * 0.012)});')
    first = at + 0.25 + n * 0.12 + 0.35
    ticks = _row_times(ctx, e, n, first, max(first + 0.3 * (n - 1), out - 0.6))
    for j, tk in enumerate(ticks):
        ctx.js(f'tl.to("#{eid}b{j}", {{ scale: 1, duration: 0.28, ease: {OUT} }}, {t(tk)});')
        ctx.js(f'tl.set("#{eid}k{j}", {{ opacity: 0 }}, {t(tk)}); tl.set("#{eid}k{j + 1}", {{ opacity: 1 }}, {t(tk)});')
        ctx.js(f'tl.to("#{eid}-pr", {{ scaleX: {(j + 1) / n:.3f}, duration: 0.3, ease: {P3} }}, {t(tk)});')
    ctx.place({"effect": ctx.i, "kind": "checklist", "y": y, "h": h, "ticks": [round(x, 2) for x in ticks]})
    return [("front", html)]


def _wave(width, height, bars=64, seed=7):
    """A fixed, speech-like waveform (deterministic, no randomness between builds)."""
    step = width / bars
    rects = []
    for k in range(bars):
        a = 0.25 + 0.75 * abs(math.sin(k * 0.61 + seed) * math.sin(k * 0.17 + seed * 0.5))
        bh = max(4, a * (height - 8))
        rects.append(f'<rect x="{k * step + step * 0.25:.1f}" y="{(height - bh) / 2:.1f}" width="{step * 0.5:.1f}" height="{bh:.1f}" rx="1.5" />')
    return f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="#b8b1a5">{"".join(rects)}</svg>'


def _window(ctx, e):
    """The take is the window's content: it scales down (about the wraps' origin) and moves right so the panel and
    the window sit centred as one group; a paper mask scaled with it covers everything outside the window."""
    eid, at, out = ctx.eid, ctx.at, ctx.out
    s = float(e.get("scale", 0.5))
    rows = e["rows"]
    n = len(rows)
    pw, overlap = 330, 70
    ww = 1080 * s
    group = pw + ww - overlap
    gx = 540 - group / 2
    wx = gx + pw - overlap  # window left on screen
    tx = wx - (540 - 540 * s)  # the take's own left edge would be at 540 - 540 s
    wy0, wy1 = 768 - 768 * s, 768 + 1152 * s  # window body top and bottom (screen)
    bar_h, rend_h = 46, 82
    shift = -((bar_h - rend_h) / 2) * 0  # the window body stays where the scale puts it
    radius = 18
    mask = (f'<div class="th-wr-mask" id="{eid}-mask" style="border-radius:{radius / s:.0f}px;'
            f'box-shadow:0 0 0 {2 / s:.1f}px #d9d3c8, 0 {30 / s:.0f}px {60 / s:.0f}px rgba(25,23,20,.20), 0 0 0 4000px var(--paper)"></div>')  # first shadow paints on top: rim, then a soft drop over the paper
    tb = (f'<div class="th-wr-bar" id="{eid}-tb" style="left:{wx:.0f}px;top:{wy0 - bar_h:.0f}px;width:{ww:.0f}px">'
          f'<div class="dots"><i></i><i></i><i></i></div><span>{esc(e.get("mark", ""))}</span></div>')
    rend = (f'<div class="th-wr-rend" id="{eid}-rd" style="left:{wx:.0f}px;top:{wy1:.0f}px;width:{ww:.0f}px">'
            f'<div class="lb">&#9679; {esc(e.get("status", "rendering"))}</div><div class="wv">{_wave(int(ww - 36), 40)}'
            f'<div class="fl" id="{eid}-fl"></div></div></div>')
    rws = ""
    for j, r in enumerate(rows):
        rws += (f'<div class="rw" id="{eid}w{j}"><div class="st"><div class="sp" id="{eid}sp{j}"></div>'
                f'<div class="ok" id="{eid}ok{j}">&#10003;</div></div>{esc(_txt(r))}</div>')
    py = wy0 + 90
    panel = (f'<div class="th-wr-panel" id="{eid}-pn" style="left:{gx:.0f}px;top:{py:.0f}px;width:{pw}px">'
             f'<div class="hd"><i></i>{esc(e.get("title", "Working on"))}</div><div class="ln"><b id="{eid}-ln"></b></div>{rws}</div>')
    html = f'<div id="{eid}">{mask}{tb}{rend}{panel}</div>'
    w = f"#{ctx.sid}-base" + (f", #{ctx.sid}-cut" if ctx.scene.get("cutout") else "")
    punch = 1.0
    for p in ctx.scene.get("_punches", ctx.scene.get("punches", [])):
        if float(p["at"]) <= at:
            punch = float(p["scale"])
    back = max(at + 1.4, out - 1.0)  # a slow, soft return: the 0.5 s push-in read as "very snappy, rough" (Sid, 2026-10-19)
    ctx.js(f'tl.to("{w}", {{ scale: {s * punch:.3f}, x: {tx:.0f}, y: {shift:.0f}, duration: 0.55, ease: {OUT} }}, {t(at)});')
    ctx.hide(f"#{eid}-mask")
    ctx.js(f'tl.set("#{eid}-mask", {{ opacity: 1 }}, {t(at)});')
    ctx.js(f'tl.fromTo("#{eid}-mask", {{ scale: 1, x: 0 }}, {{ scale: {s}, x: {tx:.0f}, duration: 0.55, ease: {OUT}, immediateRender: false }}, {t(at)});')
    for sel, frm, d in ((f"#{eid}-tb", "y: 14", 0.4), (f"#{eid}-rd", "y: -14", 0.45), (f"#{eid}-pn", "x: -40", 0.5)):
        ctx.enter(sel, at + d, frm, 0.32)
    first, last = at + 0.85, max(at + 1.2, back - 0.35)
    ticks = _row_times(ctx, e, n, first, last)
    for j, tk in enumerate(ticks):
        start = ticks[j - 1] if j else at + 0.6
        ctx.js(f'tl.set("#{eid}sp{j}", {{ opacity: 1 }}, {t(start)}); tl.set("#{eid}w{j}", {{ className: "rw on" }}, {t(start)});')
        ctx.js(f'tl.fromTo("#{eid}sp{j}", {{ rotation: 0 }}, {{ rotation: {360 * max(1, round((tk - start) / 0.6))}, duration: {max(0.2, tk - start):.2f}, ease: "none", immediateRender: false }}, {t(start)});')
        ctx.js(f'tl.set("#{eid}sp{j}", {{ opacity: 0 }}, {t(tk)}); tl.to("#{eid}ok{j}", {{ scale: 1, duration: 0.25, ease: {OUT} }}, {t(tk)});')
        ctx.js(f'tl.to("#{eid}-ln", {{ scaleX: {(j + 1) / n:.3f}, duration: 0.3, ease: {P3} }}, {t(tk)});')
    ctx.js(f'tl.fromTo("#{eid}-fl", {{ scaleX: 0.04 }}, {{ scaleX: 1, duration: {max(0.4, last - at - 0.6):.2f}, ease: "none", immediateRender: false }}, {t(at + 0.6)});')
    parts = f"#{eid}-tb, #{eid}-rd, #{eid}-pn"
    ctx.js(f'tl.to("{parts}", {{ opacity: 0, duration: 0.35, ease: "sine.inOut" }}, {t(back)});')
    ctx.js(f'tl.to("{w}", {{ scale: {punch}, x: 0, y: 0, duration: 0.9, ease: "sine.inOut" }}, {t(back)});')
    ctx.js(f'tl.to("#{eid}-mask", {{ scale: 1, x: 0, borderRadius: 0, duration: 0.9, ease: "sine.inOut" }}, {t(back)});')
    ctx.js(f'tl.set("#{eid}-mask", {{ opacity: 0 }}, {t(back + 0.9)});')
    ctx.place({"effect": ctx.i, "kind": "window-reveal", "window": [round(wx), round(wy0 - bar_h), round(ww), round(wy1 + rend_h - wy0 + bar_h)],
               "panel_x": round(gx), "ticks": [round(x, 2) for x in ticks]})
    return [("front", html)]


def _shell(ctx, e):
    """Sid small in a phone at the bottom of the frame (frames.phone_parts: a synced copy of the take, no matte), and
    the stage above it: an ink chip labelled "AI model" appears, an app window draws itself round it (outline, then
    page and title bar) and a tag lands; captions step out while Sid is small. Sid on sampler v03 (N009): "put me in a
    phone and then have this thing happening above it"; the first version shrank the bare cut-out and showed the raw
    take and grey backdrop going in and out."""
    from .frames import phone_parts
    eid, at, out = ctx.eid, ctx.at, ctx.out
    s1 = float(e.get("scale", 0.42))
    ph_h = 1920 * s1
    cy = 1590 - ph_h / 2  # the phone's bottom on the safe box's bottom edge
    parts, hold_end = phone_parts(ctx, {**e, "bg": e.get("bg", "paper")}, s1, cy, bar=False, kind="shell")
    room = (cy - ph_h / 2) - 36 - ctx.safe_top
    w, h = 760, int(min(440, max(300, room - 20)))
    x0, y0 = 540 - w / 2, ctx.safe_top + max(0, (room - h) // 2)
    core_at = float(e.get("core_at", at + 0.35))
    app_at = float(e.get("app_at", core_at + 0.45))
    tag_at = float(e.get("tag_at", app_at + 0.85))
    r = 34
    per = 2 * (w + h) - (8 - 2 * 3.1416) * r
    chip = 150
    chip_x, chip_y = w / 2 - chip / 2, 58 + (h - 58 - chip - 56) / 2
    pins = "".join(f'<span style="left:{-15 if side == 0 else chip + 3}px;top:{34 + 34 * k}px"></span>' for side in (0, 1) for k in range(3))
    tag = ""
    if e.get("tag"):
        tw = 48 + 20 * len(e["tag"])
        tag = f'<div class="th-sh-tag" id="{eid}-tag" style="left:{w - tw * 0.75:.0f}px;top:{h - 34}px">{esc(e["tag"])}</div>'
    stage = (f'<div class="th-sh" id="{eid}-st" style="left:{x0:.0f}px;top:{y0:.0f}px;width:{w}px;height:{h}px">'
             f'<svg width="{w}" height="{h}"><rect id="{eid}-bgr" x="0" y="0" width="{w}" height="{h}" rx="{r}" fill="#ffffff" />'
             f'<rect id="{eid}-ln" x="2" y="2" width="{w - 4}" height="{h - 4}" rx="{r - 2}" fill="none" stroke="var(--ink)" stroke-width="5" '
             f'stroke-dasharray="{per:.0f}" stroke-dashoffset="{per:.0f}" /><line id="{eid}-sep" x1="0" y1="58" x2="{w}" y2="58" stroke="#e2ddd3" stroke-width="2" /></svg>'
             f'<div class="th-sh-bar" id="{eid}-bar"><i></i><i></i><i></i><b>{esc(e.get("app", "the app"))}</b></div>'
             f'<div class="th-sh-chip" id="{eid}-chip" style="left:{chip_x:.0f}px;top:{chip_y:.0f}px;width:{chip}px;height:{chip}px">{pins}</div>'
             f'<div class="th-sh-cap" id="{eid}-cap" style="top:{chip_y + chip + 14:.0f}px">{esc(e.get("core", "AI model"))}</div>{tag}</div>')
    ctx.js(f'tl.to("#capwrap", {{ opacity: 0, duration: 0.2, ease: {IN} }}, {t(at)});')  # captions step out while he is small
    ctx.js(f'tl.to("#capwrap", {{ opacity: 1, duration: 0.25, ease: "sine.inOut" }}, {t(hold_end + 0.7)});')
    for sel in (f"#{eid}-bgr", f"#{eid}-sep", f"#{eid}-bar"):
        ctx.hide(sel)
    ctx.enter(f"#{eid}-chip", core_at, "scale: 0.6", 0.35)
    ctx.enter(f"#{eid}-cap", core_at + 0.15, "y: 12", 0.3)
    ctx.js(f'tl.to("#{eid}-ln", {{ strokeDashoffset: 0, duration: 0.7, ease: "power2.inOut" }}, {t(app_at)});')
    ctx.js(f'tl.fromTo("#{eid}-bgr", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.3, ease: {P3}, immediateRender: false }}, {t(app_at + 0.35)});')
    ctx.js(f'tl.fromTo("#{eid}-sep, #{eid}-bar", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.25, ease: {P3}, immediateRender: false }}, {t(app_at + 0.55)});')
    if tag:
        ctx.enter(f"#{eid}-tag", tag_at, "scale: 0.7, y: 12", 0.3)
    ctx.js(f'tl.to("#{eid}-st", {{ opacity: 0, duration: 0.3, ease: "sine.inOut" }}, {t(hold_end - 0.1)});')
    ctx.place({"effect": ctx.i, "kind": "shell", "stage": [round(x0), round(y0), w, h], "app_at": round(app_at, 2), "tag_at": round(tag_at, 2)})
    return parts + [("front", f'<div id="{eid}-f">{stage}</div>')]


def lint(e, i):
    k, errs = e["kind"], []
    rows = e.get("rows", [])
    if e.get("label"):
        errs.append(f"effect {i} ({k}) takes no label line")
    if k == "checklist":
        if not 2 <= len(rows) <= 4:
            errs.append(f"effect {i} checklist takes 2 to 4 rows (more do not fit the headroom)")
        if any(len(_txt(r)) > 24 for r in rows):
            errs.append(f"effect {i} checklist row over 24 characters")
        if len(str(e.get("title", ""))) > 22:
            errs.append(f"effect {i} checklist title over 22 characters")
        if "out" in e and float(e["out"]) - float(e["at"]) < 1.5:
            errs.append(f"effect {i} checklist needs 1.5 s or more to tick its rows")
    if k == "shell":
        if len(str(e.get("core", "AI model"))) > 16 or len(str(e.get("app", "the app"))) > 18:
            errs.append(f"effect {i} shell core label is 16 characters at most, the app label 18")
        if len(str(e.get("tag", ""))) > 16:
            errs.append(f"effect {i} shell tag is 16 characters at most")
        if "out" in e and float(e["out"]) - float(e["at"]) < 2.6:
            errs.append(f"effect {i} shell needs 2.6 s or more (into the phone, chip, window, tag, a 0.9 s soft return)")
    if k == "window-reveal":
        if not 3 <= len(rows) <= 6:
            errs.append(f"effect {i} window-reveal takes 3 to 6 rows")
        if any(len(_txt(r)) > 22 for r in rows):
            errs.append(f"effect {i} window-reveal row over 22 characters (the panel is 330 px)")
        if not 0.42 <= float(e.get("scale", 0.5)) <= 0.6:
            errs.append(f"effect {i} window-reveal scale must be 0.42 to 0.6")
        if "out" in e and float(e["out"]) - float(e["at"]) < 2.4:
            errs.append(f"effect {i} window-reveal needs 2.4 s or more (pull back, tick, push in)")
    return errs
