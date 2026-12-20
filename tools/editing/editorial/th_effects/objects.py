"""Object effects: index-panel (the persistent "in this video" tracker for list videos: style "strip", a compact
centred strip at the top of the safe box, or style "list", the reference's tall numbered list down the right third
with the current item on a white pill and the take eased back to a mid-shot so the list clears the face), ticket (an admit-one ticket slides in and gets punched), calendar (tear-off pages reach a
date), stamp (a rubber-stamp badge slams in). Devices from the Justyn study, drawn in Sid's editorial kit."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import math

from ._common import IN, OUT, esc, js_json, t  # noqa: F401

KINDS = ("index-panel", "ticket", "calendar", "stamp")
PERSISTENT = ("index-panel",)
OWN_LABEL = ("index-panel", "ticket", "calendar", "stamp")  # labels move below the tracker when one is up

MONO = 'ui-monospace, "SF Mono", Menlo, monospace'
WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
TRACK_TOP, TRACK_H = 226, 60  # the tracker strip; the builder drops every other effect's safe_top to 296 below it
# the list panel (measured on the reference 2026-10-19: x 708-1044, y 282-1138 at 18 items, 40 px rows). The panel and
# whatever sits left of it (a video card) are one group with equal 48 px gutters, so the pair is centred on the frame
GUTTER, LIST_W, LIST_TOP, ROW = 36, 300, 282, 40  # 300 wide at full frame: the panel starts at x 744, past a close-up's cheek
LIST_TX = -30  # the mid-shot moves the take left just enough for the face to clear the panel (Sid: keep it centred)


def list_geometry(e):
    """The list panel's box and the room left of it: what the builder hands the effects under it (ctx.panel)."""
    left = 1080 - GUTTER - LIST_W
    n = len(e.get("items", []))
    h = 70 + n * ROW + 14 + (66 if e.get("footer") else 0)
    return {"left": left, "top": int(e.get("y", LIST_TOP)), "width": LIST_W, "height": h, "gutter": GUTTER,
            "col_left": GUTTER, "col_right": left - 26, "tx": LIST_TX if e.get("reframe", False) else 0}


def backdrop_for(e):
    return "soft" if e["kind"] == "index-panel" and e.get("style") == "list" and e.get("reframe", False) else False

CSS = """
/* text in the accent on paper fails 3:1 with light accents (#D97757 is 2.99:1), so small caps and stamp ink use a deeper shade */
.th-ticket, .th-cal, .th-stamp { --th-deep: color-mix(in srgb, var(--accent) 72%%, var(--ink)); }
.th-index { position: absolute; left: 0; right: 0; margin: 0 auto; box-sizing: border-box; display: flex; align-items: center; gap: 16px; padding: 0 30px 0 8px; border-radius: 30px; background: rgba(250,250,248,.96); box-shadow: 0 10px 24px rgba(25,23,20,.16); overflow: hidden; }
.th-index .cnt { display: flex; align-items: center; height: 44px; padding: 0 16px; border-radius: 22px; background: var(--ink); color: var(--paper); font-family: %(mono)s; font-weight: 700; font-size: 26px; white-space: nowrap; }
.th-index .win { position: relative; height: 44px; overflow: hidden; } .th-index .win span { position: absolute; left: 0; top: 0; height: 44px; line-height: 44px; color: var(--accent-hi); }
.th-index .win i { visibility: hidden; font-style: normal; line-height: 44px; }
.th-index .of { margin-left: 8px; color: rgba(250,250,248,.55); }
.th-index .nm { position: relative; flex: 1; height: 60px; overflow: hidden; }
.th-index .nm span { position: absolute; left: 0; top: 0; line-height: 60px; font-weight: 700; font-size: 33px; letter-spacing: -0.015em; color: var(--ink); white-space: nowrap; }
.th-index .prog { position: absolute; bottom: 5px; height: 4px; border-radius: 2px; background: var(--accent); }
.th-ilist { position: absolute; box-sizing: border-box; border-radius: 24px; background: rgba(25,23,20,.94); box-shadow: 0 0 0 1.5px rgba(250,250,248,.12), 0 24px 50px rgba(0,0,0,.35); overflow: hidden; }
.th-ilist .ilh { position: absolute; left: 24px; right: 24px; top: 22px; display: flex; justify-content: space-between; font-family: %(mono)s; font-weight: 600; font-size: 17px; letter-spacing: .22em; color: rgba(250,250,248,.72); }
.th-ilist .ilh .ilc { position: relative; letter-spacing: .1em; } .th-ilist .ilh .ilc span { position: absolute; right: 0; top: 0; white-space: nowrap; }
.th-ilist .ilh .ilc i { visibility: hidden; font-style: normal; }
.th-ilist .ilp { position: absolute; left: 10px; right: 10px; height: 38px; border-radius: 10px; background: var(--paper); }
.th-ilist .ilr { position: absolute; left: 24px; right: 20px; height: 40px; display: flex; align-items: center; gap: 12px; white-space: nowrap; color: var(--paper); }
.th-ilist .ilr b { width: 26px; font-family: %(mono)s; font-weight: 500; font-size: 16px; color: rgba(250,250,248,.6); }
.th-ilist .ilr span { font-weight: 500; font-size: 24px; letter-spacing: -0.01em; }
.th-ilist .ilr.fut { color: rgba(250,250,248,.5); } .th-ilist .ilr.cur { color: var(--ink); } .th-ilist .ilr.cur b { color: rgba(25,23,20,.6); }
.th-ilist .ilrule { position: absolute; left: 24px; right: 24px; height: 1.5px; background: rgba(250,250,248,.2); }
.th-ilist .ilft { position: absolute; left: 24px; right: 20px; font-weight: 800; font-size: 28px; letter-spacing: -0.01em; color: var(--paper); white-space: nowrap; }
.th-ticket { position: absolute; left: 0; right: 0; margin: 0 auto; width: 720px; height: 210px; filter: drop-shadow(0 16px 26px rgba(25,23,20,.22)); }
.th-ticket .tk { --hole: 0px; position: absolute; inset: 0; display: flex; border-radius: 22px; background: var(--paper);
  -webkit-mask-image: radial-gradient(circle at 502px 0, transparent 17px, #000 17.6px), radial-gradient(circle at 502px 210px, transparent 17px, #000 17.6px), radial-gradient(circle at 612px 46px, transparent var(--hole), #000 calc(var(--hole) + 0.6px));
  mask-image: radial-gradient(circle at 502px 0, transparent 17px, #000 17.6px), radial-gradient(circle at 502px 210px, transparent 17px, #000 17.6px), radial-gradient(circle at 612px 46px, transparent var(--hole), #000 calc(var(--hole) + 0.6px));
  -webkit-mask-composite: source-in; mask-composite: intersect; }
.th-ticket .main { width: 500px; box-sizing: border-box; padding: 0 30px 0 40px; display: flex; flex-direction: column; justify-content: center; }
.th-ticket .ln { font-weight: 800; font-size: 22px; letter-spacing: .22em; text-transform: uppercase; color: var(--th-deep); }
.th-ticket .tt { margin-top: 10px; font-weight: 800; letter-spacing: -0.03em; line-height: 1.02; color: var(--ink); white-space: nowrap; }
.th-ticket .sb { margin-top: 10px; font-weight: 500; font-size: 24px; color: var(--graphite); white-space: nowrap; }
.th-ticket .stub { position: relative; flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding-top: 44px; border-left: 4px dashed rgba(25,23,20,.26); }
.th-ticket .no { font-family: %(mono)s; font-weight: 600; font-size: 18px; letter-spacing: .2em; color: var(--graphite); }
.th-ticket .sn { font-family: %(mono)s; font-weight: 800; letter-spacing: -0.02em; line-height: 1.05; color: var(--ink); }
.th-ticket .chad { position: absolute; left: 593px; top: 27px; width: 38px; height: 38px; border-radius: 50%%; background: var(--paper); }
.th-cal-sc { position: absolute; left: 0; width: 1080px; height: 232px; transform-origin: 50%% 0; }
.th-cal { position: absolute; left: 0; right: 0; top: 0; margin: 0 auto; width: 300px; height: 232px; perspective: 900px; }
.th-cal .bind { position: absolute; left: 0; right: 0; top: 0; height: 42px; border-radius: 20px 20px 0 0; background: var(--ink); z-index: 30; }
.th-cal .bind i { position: absolute; top: -12px; width: 14px; height: 34px; border-radius: 7px; background: #d9d4cb; box-shadow: 0 0 0 4px var(--ink); }
.th-cal .pg { position: absolute; left: 0; right: 0; top: 42px; height: 190px; box-sizing: border-box; padding-top: 6px; border-radius: 0 0 20px 20px; background: var(--paper); border-bottom: 2px solid #e7e3dc; box-shadow: 0 16px 30px rgba(25,23,20,.2); display: flex; flex-direction: column; align-items: center; justify-content: center; backface-visibility: hidden; }
.th-cal .mo { font-weight: 800; font-size: 22px; letter-spacing: .22em; text-transform: uppercase; color: var(--th-deep); }
.th-cal .dy { position: relative; font-weight: 900; font-size: 104px; letter-spacing: -0.05em; line-height: .96; color: var(--ink); font-variant-numeric: tabular-nums; }
.th-cal .wd { font-weight: 600; font-size: 22px; color: var(--graphite); }
.th-cal .ring { position: absolute; left: 50%%; top: 50%%; width: 176px; height: 124px; margin: -64px 0 0 -90px; box-sizing: border-box; border: 6px solid var(--accent); border-radius: 50%%; transform: rotate(-7deg); }
.th-stamp-row { position: absolute; left: 0; width: 1080px; display: flex; justify-content: center; }
.th-stamp { position: relative; padding: 16px 44px 18px; border: 9px solid var(--th-deep); border-radius: 24px; background: rgba(250,250,248,.93); text-align: center; white-space: nowrap; }
.th-stamp::before { content: ""; position: absolute; inset: 7px; border: 3px solid var(--th-deep); border-radius: 14px; opacity: .75; }
.th-stamp b { display: block; font-weight: 900; letter-spacing: .02em; line-height: 1; text-transform: uppercase; color: var(--th-deep); }
.th-stamp span { display: block; margin-top: 10px; font-weight: 800; font-size: 22px; letter-spacing: .24em; text-transform: uppercase; color: var(--th-deep); }
.th-stamp-ink { position: absolute; inset: -9px; border: 9px solid var(--th-deep); border-radius: 24px; }
""" % {"mono": MONO}

EXAMPLE = {
    "index-panel": {"kind": "index-panel", "total": 5, "items": [{"name": "Memory files", "at": 1.0}, {"name": "Context window", "at": 2.6},
                                                                {"name": "Skills", "at": 4.2}]},
    "ticket": {"kind": "ticket", "line": "Admit one", "title": "Early access", "sub": "Opens Monday", "serial": "0042"},
    "calendar": {"kind": "calendar", "month": "October", "day": 18, "weekday": "Sunday", "tear": 3},
    "stamp": {"kind": "stamp", "text": "Shipped", "sub": "Live today"},
}


def _label(ctx, e):
    """The label line, moved below the tracker when one is up (unless label_y is set). Returns (html, its bottom)."""
    if not ctx.label:
        return "", ctx.safe_top
    shift = 0 if "label_y" in e else ctx.safe_top - 236
    ctx.enter(f"#{ctx.eid}-lab", ctx.at, "y: 20", 0.3)
    return (f'<div style="position:absolute;left:0;top:0;width:1080px;transform:translateY({shift}px)">{ctx.label}</div>',
            int(e.get("label_y", 236)) + shift + 56)


def _top(ctx, e, h, floor, w=0, rot=0.0):
    # sit on the head band, never above the safe box or the label; a lean-in (no headroom) puts it over the hair.
    # A tilted object's corners reach w/2 * sin(tilt) past its box, so that much more room is kept on both sides
    pad = int(w / 2 * abs(math.sin(math.radians(rot))))
    return int(e.get("y", max(floor + pad, ctx.band - h - 10 - pad)))


def render(ctx, e):
    return {"index-panel": _index, "ticket": _ticket, "calendar": _calendar, "stamp": _stamp}[e["kind"]](ctx, e)


def _index(ctx, e):
    if e.get("style") == "list":
        return _index_list(ctx, e)
    eid, at, items = ctx.eid, ctx.at, e["items"]
    nums = [int(it.get("n", j + 1)) for j, it in enumerate(items)]
    total = int(e.get("total", max(nums)))  # an item may step back to an earlier number (n), so count numbers, not entries
    # mono 26 px runs 15.6 px a character; Inter 700 33 px about 19.5 px a character (wide estimate: names never clip)
    cnt_w = 32 + 15.6 * (2 + 3 + len(f"{total:02d}"))
    name_w = 19.5 * max(len(it["name"]) for it in items)
    w = int(min(888, max(380, 8 + cnt_w + 16 + name_w + 30)))
    px0 = int(8 + cnt_w + 16)  # the progress line runs under the name area, from the chip to the strip's end
    pw = w - px0 - 30
    roll = "".join(f'<span id="{eid}d{j}">{k:02d}</span>' for j, k in enumerate(nums))
    names = "".join(f'<span id="{eid}n{j}">{esc(it["name"])}</span>' for j, it in enumerate(items))
    html = (f'<div id="{eid}"><div class="th-index" id="{eid}-bar" style="top:{TRACK_TOP}px;height:{TRACK_H}px;width:{w}px">'
            f'<div class="cnt"><div class="win"><i>{max(nums):02d}</i>{roll}</div><span class="of">/ {total:02d}</span></div>'
            f'<div class="nm">{names}</div><div class="prog" id="{eid}-prog" style="left:{px0}px;width:{pw * nums[0] / total:.0f}px"></div></div></div>')
    ctx.enter(f"#{eid}-bar", at, "y: -24, scale: 0.96", 0.4)
    for j, it in enumerate(items[1:], 1):
        cue = float(it["at"])
        ctx.hide(f"#{eid}n{j}")
        ctx.hide(f"#{eid}d{j}")
        # the counter rolls up one slot, the old name lifts out and the new one rises in, the bar fills (each number
        # and name sits in its own slot, hidden until its cue, so nothing hidden spills out of the strip)
        ctx.js(f'tl.to("#{eid}d{j - 1}", {{ y: -44, opacity: 0, duration: 0.3, ease: {OUT} }}, {t(cue)});')
        ctx.js(f'tl.fromTo("#{eid}d{j}", {{ opacity: 0, y: 44 }}, {{ opacity: 1, y: 0, duration: 0.45, ease: {OUT}, immediateRender: false }}, {t(cue)});')
        ctx.js(f'tl.to("#{eid}n{j - 1}", {{ y: -44, opacity: 0, duration: 0.22, ease: {OUT} }}, {t(cue)});')
        ctx.js(f'tl.fromTo("#{eid}n{j}", {{ opacity: 0, y: 44 }}, {{ opacity: 1, y: 0, duration: 0.4, ease: {OUT}, immediateRender: false }}, {t(cue + 0.06)});')
        ctx.js(f'tl.to("#{eid}-prog", {{ width: {pw * nums[j] / total:.0f}, duration: 0.5, ease: {OUT} }}, {t(cue)});')
    return [("front", html)]


def _index_list(ctx, e):
    """The reference's list panel: every item listed from the start, numbered; the current one rides a paper pill, the
    ones still to come are dimmed, a mono "IN THIS VIDEO  n / N" header and an optional footer line. It slides in from
    the right and stays; the take eases back to a mid-shot so the list sits beside the face, not on it."""
    from ._head import reframe
    eid, at, items = ctx.eid, ctx.at, e["items"]
    g = list_geometry(e)
    n = len(items)
    total = int(e.get("total", n))
    st = int(e.get("start", 0))  # the item current when the panel comes in (the ones above it are already done)
    rows = ""
    for j, it in enumerate(items):
        cls = "ilr cur" if j == st else "ilr fut" if j > st else "ilr"
        rows += f'<div class="{cls}" id="{eid}r{j}" style="top:{70 + j * ROW}px"><b>{j + 1:02d}</b><span>{esc(it["name"])}</span></div>'
    cnt = "".join(f'<span id="{eid}c{j}">{j + 1} / {total}</span>' for j in range(n))
    foot = ""
    if e.get("footer"):
        y = 70 + n * ROW + 14
        foot = f'<div class="ilrule" style="top:{y}px"></div><div class="ilft" style="top:{y + 16}px">{esc(e["footer"])}</div>'
    html = (f'<div id="{eid}"><div class="th-ilist" id="{eid}-p" style="left:{g["left"]}px;top:{g["top"]}px;width:{g["width"]}px;height:{g["height"]}px">'
            f'<div class="ilh"><span>{esc(e.get("heading", "IN THIS VIDEO"))}</span><span class="ilc"><i>{total} / {total}</i>{cnt}</span></div>'
            f'<div class="ilp" id="{eid}-pill" style="top:{71 + st * ROW}px"></div>{rows}{foot}</div></div>')
    ctx.hide(f"#{eid}-p")
    ctx.js(f'tl.fromTo("#{eid}-p", {{ opacity: 1, x: {g["width"] + g["gutter"] + 20} }}, {{ opacity: 1, x: 0, duration: 0.5, ease: {OUT}, immediateRender: false }}, {t(at)});')
    for j in range(n):
        if j != st:
            ctx.hide(f"#{eid}c{j}")
    for j, it in enumerate(items[st + 1:], st + 1):
        if "at" not in it:  # the rest of the list stays to come (the video ends, or the panel leaves, before them)
            break
        cue = float(it["at"])
        # the pill glides down one row, the old item turns to paper (done), the new one to ink on the pill
        ctx.js(f'tl.to("#{eid}-pill", {{ y: {(j - st) * ROW}, duration: 0.3, ease: "power3.out" }}, {t(cue)});')
        ctx.js(f'tl.set("#{eid}r{j - 1}", {{ attr: {{ class: "ilr" }} }}, {t(cue + 0.08)});')
        ctx.js(f'tl.set("#{eid}r{j}", {{ attr: {{ class: "ilr cur" }} }}, {t(cue + 0.08)});')
        ctx.js(f'tl.set("#{eid}c{j - 1}", {{ opacity: 0 }}, {t(cue)}); tl.set("#{eid}c{j}", {{ opacity: 1 }}, {t(cue)});')
    if e.get("reframe", False):
        reframe(ctx, at, ctx.out, tx=g["tx"])
    if ctx.out < ctx.end - 0.01:
        ctx.js(f'tl.to("#{eid}-p", {{ x: {g["width"] + g["gutter"] + 20}, duration: 0.4, ease: {IN} }}, {t(ctx.out - 0.4)});')
    ctx.place({"effect": ctx.i, "kind": "index-panel", "style": "list", "left": g["left"], "top": g["top"], "height": g["height"]})
    return [("front", html)]


def _ticket(ctx, e):
    eid, at = ctx.eid, ctx.at
    lab, floor = _label(ctx, e)
    y = _top(ctx, e, 210, floor, 720, 2)
    title, serial = str(e["title"]), str(e.get("serial", "001"))
    tsize = int(min(52, 430 / (0.6 * max(1, len(title)))))  # Inter 800 runs about 0.6 em a character; one line in 430 px
    ssize = int(min(64, 180 / (0.62 * max(1, len(serial)))))
    sub = f'<div class="sb">{esc(e["sub"])}</div>' if e.get("sub") else ""
    html = (f'<div id="{eid}">{lab}<div class="th-ticket" id="{eid}-t" style="top:{y}px"><div class="tk" id="{eid}-tk">'
            f'<div class="main"><div class="ln">{esc(e.get("line", "Admit one"))}</div><div class="tt" style="font-size:{tsize}px">{esc(title)}</div>{sub}</div>'
            f'<div class="stub"><div class="no">NO.</div><div class="sn" style="font-size:{ssize}px">{esc(serial)}</div></div></div>'
            f'<div class="chad" id="{eid}-chad"></div></div></div>')
    ctx.hide(f"#{eid}-t")
    ctx.hide(f"#{eid}-chad")
    ctx.js(f'tl.fromTo("#{eid}-t", {{ opacity: 0, x: 820, rotation: 9 }}, {{ opacity: 1, x: 0, rotation: -2, duration: 0.45, ease: {OUT}, immediateRender: false }}, {t(at)});')
    punch = float(e.get("punch_at", at + 0.7))
    # the punch: the hole opens in the stub (a masked circle), its paper disc drops away, the ticket gives a 2-frame knock
    ctx.js(f'tl.fromTo("#{eid}-tk", {{ "--hole": "0px" }}, {{ "--hole": "18px", duration: 0.1, ease: "power3.out", immediateRender: false }}, {t(punch)});')
    ctx.js(f'tl.set("#{eid}-chad", {{ opacity: 1 }}, {t(punch)}); tl.fromTo("#{eid}-chad", {{ y: 0, x: 0, rotation: 0 }}, '
           f'{{ y: 150, x: 26, rotation: 50, opacity: 0, duration: 0.42, ease: "power3.in", immediateRender: false }}, {t(punch + 0.04)});')
    ctx.js(f'tl.set("#{eid}-t", {{ y: 7 }}, {t(punch)}); tl.set("#{eid}-t", {{ y: -3 }}, {t(punch + 0.033)}); tl.set("#{eid}-t", {{ y: 0 }}, {t(punch + 0.067)});')
    return [("front", html)]


def _calendar(ctx, e):
    eid, at = ctx.eid, ctx.at
    lab, floor = _label(ctx, e)
    # grow up to 1.3x when the headroom has room for it (a 300 px pad reads small over a tall headroom)
    sc = float(e.get("scale", max(1.0, min(1.3, (ctx.band - 10 - floor) / 232))))
    y = _top(ctx, e, int(232 * sc), floor)
    day, tear = int(e["day"]), int(e.get("tear", 3))
    wd = str(e.get("weekday", ""))
    month = str(e.get("month", ""))

    def weekday(k):  # the weekday k pages before the target, when the target's weekday is a day name
        cap = wd.capitalize()
        return WEEK[(WEEK.index(cap) - k) % 7] if cap in WEEK else ""
    pages = ""
    for k in range(tear, -1, -1):  # z: the first page shown sits on top; the target page is the last one, underneath
        last = k == 0
        ring = f'<i class="ring" id="{eid}-ring"></i>' if last and e.get("mark", True) else ""
        # pages that get torn are paper laid over the target: their brief overlap while one leaves is the effect
        allow = "" if last else " data-layout-allow-overlap"
        pages += (f'<div class="pg{" last" if last else ""}" id="{eid}p{k}"{allow} style="z-index:{10 + k}">'
                  f'<div class="mo">{esc(month)}</div><div class="dy">{ring}{day - k}</div><div class="wd">{esc(weekday(k) if k else wd)}</div></div>')
    html = (f'<div id="{eid}">{lab}<div class="th-cal-sc" style="top:{y}px;transform:scale({sc:.3f})"><div class="th-cal" id="{eid}-c">'
            f'<div class="bind"><i style="left:70px"></i><i style="right:70px"></i></div>{pages}</div></div></div>')
    ctx.enter(f"#{eid}-c", at, "y: 40, scale: 0.94", 0.4)
    t0 = float(e.get("tear_at", at + 0.5))
    step = min(0.16, 0.9 / max(1, tear))  # a long tear stays under about a second
    flip = e.get("style", "tear") == "flip"
    for k in range(tear):  # pages under the top one stay hidden until the page above starts to go (no stacked text)
        ctx.hide(f"#{eid}p{k}")
    for j, k in enumerate(range(tear, 0, -1)):
        ctx.js(f'tl.set("#{eid}p{k - 1}", {{ opacity: 1 }}, {t(t0 + j * step)});')
        if flip:  # the page flips up over the binding, edge-on, and is gone
            ctx.js(f'tl.to("#{eid}p{k}", {{ rotationX: 100, opacity: 0, transformOrigin: "50% 0%", duration: 0.26, ease: "power3.in" }}, {t(t0 + j * step)});')
        else:  # torn off from the top-left corner and tossed to the right
            ctx.js(f'tl.to("#{eid}p{k}", {{ x: 300, y: 70, rotation: 26, opacity: 0, transformOrigin: "0% 0%", duration: 0.34, ease: "power3.in" }}, {t(t0 + j * step)});')
    if e.get("mark", True):
        ctx.hide(f"#{eid}-ring")
        ctx.js(f'tl.fromTo("#{eid}-ring", {{ opacity: 0, scale: 0.6 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: {OUT}, immediateRender: false }}, {t(t0 + tear * step + 0.25)});')
    return [("front", html)]


def _stamp(ctx, e):
    eid, at = ctx.eid, ctx.at
    lab, floor = _label(ctx, e)
    txt = str(e["text"])
    size = int(e.get("size", min(118, 700 / (0.74 * max(1, len(txt))))))  # Inter 900 caps at .02 em run about 0.74 em
    h = size + 68 + (32 if e.get("sub") else 0)
    rot = float(e.get("rotation", -6))
    y = _top(ctx, e, h, floor, size * 0.74 * len(txt) + 106, rot)
    sub = f'<span>{esc(e["sub"])}</span>' if e.get("sub") else ""
    html = (f'<div id="{eid}">{lab}<div class="th-stamp-row" style="top:{y}px"><div class="th-stamp" id="{eid}-s" style="transform:rotate({rot}deg)">'
            f'<i class="th-stamp-ink" id="{eid}-ink"></i><b style="font-size:{size}px">{esc(txt)}</b>{sub}</div></div></div>')
    ctx.hide(f"#{eid}-s")
    ctx.hide(f"#{eid}-ink")
    # slam: down from 1.6 on expo.out (no bounce), then a 2-frame ink-press jitter and one ring of ink spreading out
    ctx.js(f'tl.fromTo("#{eid}-s", {{ opacity: 0, scale: 1.6, rotation: {rot - 4} }}, {{ opacity: 1, scale: 1, rotation: {rot}, duration: 0.3, ease: {OUT}, immediateRender: false }}, {t(at)});')
    land = at + 0.12
    ctx.js(f'tl.set("#{eid}-s", {{ x: 6, y: -4 }}, {t(land)}); tl.set("#{eid}-s", {{ x: -4, y: 3 }}, {t(land + 0.033)}); tl.set("#{eid}-s", {{ x: 0, y: 0 }}, {t(land + 0.067)});')
    ctx.js(f'tl.fromTo("#{eid}-ink", {{ opacity: 0.45, scale: 1 }}, {{ opacity: 0, scale: 1.14, duration: 0.4, ease: {OUT}, immediateRender: false }}, {t(land)});')
    return [("front", html)]


def lint(e, i):
    k, errs = e["kind"], []
    if k == "index-panel" and e.get("style") == "list":
        items = e.get("items", [])
        if not 2 <= len(items) <= 18:
            errs.append(f"effect {i} index-panel (list) takes 2 to 18 items (18 rows reach the chest)")
        if any(len(str(it.get("name", ""))) > 19 or not it.get("name") for it in items):
            errs.append(f"effect {i} index-panel (list) item names are 1 to 19 characters (one line in the 300 px panel)")
        st = int(e.get("start", 0))
        cued = []
        for it in items[st + 1:]:
            if "at" not in it:
                break
            cued.append(it)
        ats = [float(it["at"]) for it in cued]
        if not 0 <= st < max(1, len(items)):
            errs.append(f"effect {i} index-panel (list) start is an item index")
        if any("at" in it for it in items[st + 1 + len(cued):]) or ats != sorted(ats) or (ats and ats[0] <= float(e.get("at", 0))):
            errs.append(f"effect {i} index-panel (list) cues ('at') run in time order after the panel's, with no gaps; items past the last cue stay to come")
        if len(str(e.get("footer", ""))) > 20 or len(str(e.get("heading", ""))) > 16:
            errs.append(f"effect {i} index-panel (list) footer is 20 characters max, heading 16")
        if e.get("label"):
            errs.append(f"effect {i} index-panel has no label; the list is the label")
        return errs
    if k == "index-panel":
        items = e.get("items", [])
        if not 1 <= len(items) <= 12:
            errs.append(f"effect {i} index-panel takes 1 to 12 items")
        if any(len(str(it.get("name", ""))) > 26 or not it.get("name") for it in items):
            errs.append(f"effect {i} index-panel item names are 1 to 26 characters (the strip is one line)")
        ats = [float(it.get("at", e.get("at", 0))) for it in items[1:]]
        if ats != sorted(ats) or (ats and ats[0] < float(e.get("at", 0))):
            errs.append(f"effect {i} index-panel item cues must be in time order, after the panel's at")
        nums = [int(it.get("n", j + 1)) for j, it in enumerate(items)]
        if nums and (int(e.get("total", max(nums))) < max(nums) or int(e.get("total", max(nums))) > 99):
            errs.append(f"effect {i} index-panel total must cover its highest item number (99 max)")
        if e.get("label"):
            errs.append(f"effect {i} index-panel has no label; the strip is the label")
    if k == "ticket":
        if not 1 <= len(str(e.get("title", ""))) <= 18:
            errs.append(f"effect {i} ticket title is 1 to 18 characters")
        if len(str(e.get("serial", "001"))) > 6 or len(str(e.get("line", ""))) > 22 or len(str(e.get("sub", ""))) > 28:
            errs.append(f"effect {i} ticket serial is 6 characters max, line 22, sub 28")
    if k == "calendar":
        day, tear = e.get("day"), e.get("tear", 3)
        if not isinstance(day, int) or not 1 <= day <= 31:
            errs.append(f"effect {i} calendar day is a whole number 1 to 31")
        elif not isinstance(tear, int) or not 0 <= tear <= 6 or day - tear < 1:
            errs.append(f"effect {i} calendar tears 0 to 6 pages, and the first page shown must be day 1 or later")
        if len(str(e.get("month", ""))) > 10 or len(str(e.get("weekday", ""))) > 12:
            errs.append(f"effect {i} calendar month is 10 characters max, weekday 12")
        if e.get("style", "tear") not in ("tear", "flip"):
            errs.append(f"effect {i} calendar style is tear or flip")
    if k == "stamp":
        if not 1 <= len(str(e.get("text", ""))) <= 12:
            errs.append(f"effect {i} stamp word is 1 to 12 characters")
        if abs(float(e.get("rotation", -6))) > 12 or len(str(e.get("sub", ""))) > 24:
            errs.append(f"effect {i} stamp rotation stays within 12 degrees and its sub under 24 characters")
    return errs
