"""Kinetic type that travels, rebuilt from the reference creator's effects reel frame by frame (2026-10-19; fidelity
gallery, creator-studies/2026-10-justyn-ai/fidelity). The library's big words sat still behind the head or in a paper
slab; his move through space.

  gravity-drop   a small second-voice label, then one huge word whose letters fall in from above the frame one by one
                 and land hard (gravity accelerates; no bounce), then fall out of the bottom of the frame one by one
  giant-caption  a heavy word on a colour block appears low over the hair and rises to its place as it grows, a
                 second-voice companion word slides in under it, then the pair wipes off to the left
  kinetic-hook   a small two-line kicker, which then shrinks up out of the way while one or two huge lines type on
                 letter by letter behind a block cursor; the opening hook of a Short

Second voice = var(--voice2): Inter italic by default, Source Serif 4 Italic when the Short's theme sets
"voice2": "serif". Everything centred (Sid's 9:16 rule), in front, over the hair at most, never down at the eyes.
"""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

from ._common import IN, OUT, esc, t
from ._head import face_in

KINDS = ("gravity-drop", "giant-caption", "kinetic-hook")
OWN_LABEL = KINDS

# Inter 900 capital advances in em (rough; the rest default to 0.74)
_ADV = {"M": 0.93, "W": 1.03, "I": 0.33, "J": 0.6, "L": 0.6, "E": 0.62, "F": 0.6, "T": 0.68, "O": 0.8, "Q": 0.8,
        "C": 0.74, "G": 0.78, "D": 0.76, "N": 0.78, "H": 0.78, "U": 0.76, "S": 0.68, "Y": 0.72, "R": 0.7, "1": 0.5, " ": 0.3}

CSS = """
.th-kin-lab { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; padding: 4px 26px 10px; border-radius: 22px; background: rgba(25,23,20,.78); text-align: center; font-family: var(--voice2); font-style: italic; font-weight: 500; letter-spacing: -0.01em; color: var(--accent-hi); white-space: nowrap; }  /* second-voice words ride a dark pill: accent over a bright window failed contrast */
.th-kin-lt { position: absolute; font-weight: 900; line-height: 1; letter-spacing: -0.02em; color: var(--paper); text-align: center; -webkit-text-stroke: 6px var(--ink); paint-order: stroke fill; text-shadow: 0 14px 34px rgba(25,23,20,.3); }
.th-kin-gc { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; text-align: center; transform-origin: 50% 0; }
.th-kin-blk { display: inline-block; padding: 8px 30px 12px; border-radius: 18px; background: var(--ink); color: var(--paper); font-weight: 900; letter-spacing: -0.035em; line-height: 1; white-space: nowrap; box-shadow: 0 18px 40px rgba(25,23,20,.25); }
.th-kin-blk.acc { background: var(--accent); color: var(--paper); }
.th-kin-cmp { display: table; margin: 8px auto 0; padding: 4px 26px 12px; border-radius: 22px; background: rgba(25,23,20,.78); font-family: var(--voice2); font-style: italic; font-weight: 500; letter-spacing: -0.02em; line-height: 1; color: var(--accent-hi); white-space: nowrap; }
.th-kin-kick { position: absolute; left: 0; right: 0; margin: 0 auto; width: fit-content; padding: 10px 30px 14px; border-radius: 24px; background: rgba(25,23,20,.78); text-align: center; font-family: var(--voice2); font-style: italic; font-weight: 500; line-height: 1.04; color: var(--paper); transform-origin: 50% 0; }
.th-kin-hook { position: absolute; left: 0; right: 0; text-align: center; font-weight: 900; letter-spacing: -0.04em; line-height: 1.04; color: var(--paper); -webkit-text-stroke: 6px var(--ink); paint-order: stroke fill; white-space: nowrap; }
.th-kin-hook .ch { display: inline-block; visibility: hidden; }
.th-kin-hook .cur { display: inline-block; width: 0.5em; height: 0.8em; margin-left: 0.04em; vertical-align: -0.02em; background: var(--accent); }
"""

EXAMPLE = {
    "gravity-drop": {"kind": "gravity-drop", "label": "gravity", "text": "DROP"},
    "giant-caption": {"kind": "giant-caption", "text": "GIANT", "companion": "captions."},
    "kinetic-hook": {"kind": "kinetic-hook", "kicker": "18 effects.\n20 seconds.", "text": "KINETIC HOOK"},
}


def _adv(word):
    return [_ADV.get(ch, 0.74) + 0.03 for ch in word]


def render(ctx, e):
    return {"gravity-drop": _gravity, "giant-caption": _giant, "kinetic-hook": _hook}[e["kind"]](ctx, e)


def _brow(ctx):
    """The lowest a big word may reach: a little above the brow line (never down at the eyes)."""
    fx, fy, fw, fh = face_in(ctx)
    return fy + fh * 0.22


def _gravity(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    word = str(e["text"]).upper()
    adv = _adv(word)
    lab = e.get("label")
    lab_size = int(e.get("label_size", 64))
    y_lab = ctx.safe_top
    y0 = y_lab + (int(lab_size * 1.35) + 8 if lab else 0)  # a serif label runs taller than its size
    size = int(min(e.get("size", 260), 888 / sum(adv), max(120, _brow(ctx) - y0)))
    x = 540 - sum(adv) * size / 2
    parts = ""
    if lab:
        parts += f'<div class="th-kin-lab" id="{eid}-lab" style="top:{y_lab}px;font-size:{lab_size}px">{esc(lab)}</div>'
        ctx.enter(f"#{eid}-lab", at, "y: 16", 0.3)
    land0 = at + (0.3 if lab else 0.05)
    step = float(e.get("step", 0.09))
    for j, ch in enumerate(word):
        w = adv[j] * size
        parts += (f'<div class="th-kin-lt" id="{eid}L{j}" style="left:{x:.0f}px;top:{y0}px;width:{w:.0f}px;font-size:{size}px">'
                  f'{"&nbsp;" if ch == " " else esc(ch)}</div>')
        x += w
        ctx.hide(f"#{eid}L{j}")
        when = land0 + j * step
        # falls from above the frame and lands hard: gravity accelerates (power2.in), no bounce
        ctx.js(f'tl.fromTo("#{eid}L{j}", {{ opacity: 1, y: {-(y0 + size + 120)} }}, {{ opacity: 1, y: 0, duration: 0.34, ease: "power2.in", immediateRender: false }}, {t(when)});')
        ctx.js(f'tl.set("#{eid}L{j}", {{ opacity: 1 }}, {t(when)});')
        if out < ctx.end - 0.01:  # then falls out of the bottom of the frame, first letter first
            ctx.js(f'tl.to("#{eid}L{j}", {{ y: {1920 - y0 + 80}, rotation: {(-1) ** j * 8}, duration: 0.42, ease: "power2.in" }}, {t(out - 0.5 + j * 0.05)});')
    if lab and out < ctx.end - 0.01:
        ctx.js(f'tl.to("#{eid}-lab", {{ opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.45)});')
    ctx.place({"effect": ctx.i, "kind": "gravity-drop", "y": y0, "size": size})
    return [("front", f'<div id="{eid}">{parts}</div>')]


def _giant(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    word = str(e["text"]).upper()
    size = int(min(e.get("size", 170), 820 / sum(_adv(word))))
    cmp_size = int(e.get("companion_size", size * 0.62))
    y1 = int(e.get("y", ctx.safe_top))
    h = size * 1.12 + (cmp_size * 1.05 if e.get("companion") else 0)
    y1 = int(min(y1, max(ctx.safe_top, _brow(ctx) - h)))
    start_y = max(y1 + 40, min(ctx.top + 60, _brow(ctx) - size * 1.1))  # first seen low, over the hair
    acc = " acc" if e.get("block") == "accent" else ""
    cmp = f'<span class="th-kin-cmp" id="{eid}-c" style="font-size:{cmp_size}px">{esc(e["companion"])}</span>' if e.get("companion") else ""
    html = (f'<div id="{eid}"><div class="th-kin-gc" id="{eid}-g" style="top:{y1}px">'
            f'<span class="th-kin-blk{acc}" id="{eid}-b" style="font-size:{size}px">{esc(word)}</span>{cmp}</div></div>')
    word_at = float(e.get("word_at", at))
    ctx.hide(f"#{eid}-b")
    # appears low over the hair, then rises to its place as it grows (the reference's GIANT, about 0.3 s)
    ctx.js(f'tl.fromTo("#{eid}-g", {{ y: {start_y - y1}, scale: 0.72 }}, {{ y: 0, scale: 1, duration: 0.34, ease: "expo.out", immediateRender: false }}, {t(word_at)});')
    ctx.js(f'tl.fromTo("#{eid}-b", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.08, immediateRender: false }}, {t(word_at)});')
    if cmp:
        ctx.hide(f"#{eid}-c")
        ctx.js(f'tl.fromTo("#{eid}-c", {{ opacity: 0, x: -260 }}, {{ opacity: 1, x: 0, duration: 0.32, ease: "expo.out", immediateRender: false }}, {t(float(e.get("companion_at", word_at + 0.2)))});')
    if out - word_at > 2.2:
        ctx.js(f'tl.to("#{eid}-g", {{ scale: 1.04, duration: {t(out - word_at - 0.8)}, ease: "none" }}, {t(word_at + 0.4)});')
    if out < ctx.end - 0.01:  # wipes off to the left
        ctx.js(f'tl.to("#{eid}-g", {{ x: -1200, duration: 0.3, ease: "power3.in" }}, {t(out - 0.32)});')
    ctx.place({"effect": ctx.i, "kind": "giant-caption", "y": y1, "size": size, "from_y": round(start_y)})
    return [("front", html)]


def _hook(ctx, e):
    eid, at, out = ctx.eid, ctx.at, ctx.out
    lines = str(e["text"]).upper().split()[:2]
    longest = max(sum(_adv(x)) for x in lines)
    kick = [x for x in str(e.get("kicker", "")).split("\n") if x][:2]
    k_size = int(e.get("kicker_size", 78))
    y_k = ctx.safe_top
    y_h = y_k + (int(k_size * 0.5 * len(kick) + 24) + 24 if kick else 0)  # the kicker shrinks to half and stays on top
    size = int(min(e.get("size", 210), 880 / longest, max(110, (_brow(ctx) - y_h) / (1.04 * len(lines)))))
    parts = ""
    if kick:
        parts += f'<div class="th-kin-kick" id="{eid}-k" style="top:{y_k}px;font-size:{k_size}px">{"<br/>".join(esc(x) for x in kick)}</div>'
        ctx.enter(f"#{eid}-k", at, "y: 20", 0.3)
    t_type = at + (float(e.get("kicker_hold", 0.55)) if kick else 0.05)
    if kick:  # the kicker gets out of the way: it shrinks up to a small line at the top
        ctx.js(f'tl.to("#{eid}-k", {{ scale: 0.5, duration: 0.3, ease: "power3.inOut" }}, {t(t_type - 0.15)});')
    k = 0
    rows = ""
    for ln in lines:
        chars = "".join(f'<span class="ch" id="{eid}c{k + j}">{esc(ch)}</span>' for j, ch in enumerate(ln))
        rows += f'<div>{chars}</div>'
        k += len(ln)
    parts += f'<div class="th-kin-hook" id="{eid}-h" style="top:{y_h}px;font-size:{size}px">{rows}</div>'
    speed = float(e.get("speed", 0.055))
    for j in range(k):  # letters hold their place (visibility), so a centred line never reflows while it types
        ctx.js(f'tl.set("#{eid}c{j}", {{ visibility: "visible" }}, {t(t_type + j * speed)});')
    if out < ctx.end - 0.01:
        ctx.js(f'tl.to("#{eid}-h .ch", {{ y: -60, opacity: 0, duration: 0.22, ease: {IN}, stagger: 0.015 }}, {t(out - 0.35)});')
        if kick:
            ctx.js(f'tl.to("#{eid}-k", {{ opacity: 0, duration: 0.2, ease: {IN} }}, {t(out - 0.3)});')
    ctx.place({"effect": ctx.i, "kind": "kinetic-hook", "y": y_h, "size": size})
    return [("front", f'<div id="{eid}">{parts}</div>')]


def lint(e, i):
    k, errs = e["kind"], []
    w = str(e.get("text", ""))
    if k == "gravity-drop" and not 1 <= len(w) <= 8:
        errs.append(f"effect {i} gravity-drop takes one word of 1 to 8 letters (each letter falls on its own)")
    if k == "giant-caption":
        if not 1 <= len(w) <= 9 or " " in w.strip():
            errs.append(f"effect {i} giant-caption takes one word of 1 to 9 letters")
        if len(str(e.get("companion", ""))) > 14:
            errs.append(f"effect {i} giant-caption companion over 14 characters")
        if e.get("block", "ink") not in ("ink", "accent"):
            errs.append(f"effect {i} giant-caption block is ink or accent")
    if k == "kinetic-hook":
        ws = w.split()
        if not 1 <= len(ws) <= 2 or any(len(x) > 10 for x in ws):
            errs.append(f"effect {i} kinetic-hook takes one or two words of 10 letters or fewer (one per line)")
        if any(len(x) > 22 for x in str(e.get("kicker", "")).split("\n")):
            errs.append(f"effect {i} kinetic-hook kicker lines over 22 characters")
    if e.get("label") and k != "gravity-drop":
        errs.append(f"effect {i} ({k}) takes no label line")
    return errs
