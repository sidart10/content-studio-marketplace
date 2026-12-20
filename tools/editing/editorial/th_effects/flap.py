"""flap: a split-flap board rolls to a word or number (12 characters max), settled within about 0.65 s."""

if __name__ == "__main__" and not __package__:
    import sys as _sys
    from pathlib import Path as _Path

    _sys.path.insert(0, str(_Path(__file__).resolve().parents[4]))

import random

from ._common import js_json, t

KINDS = ("flap",)

CSS = """
.th-flap { position: absolute; left: 0; width: 1080px; display: flex; justify-content: center; gap: 8px; }
.th-flap .tile { position: relative; display: flex; align-items: center; justify-content: center; border-radius: 12px; background: var(--ink); color: #fff; font-weight: 800; letter-spacing: 0; box-shadow: 0 12px 26px rgba(25,23,20,.22); transform-origin: 50% 50%; }
.th-flap .tile::after { content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 2px; background: rgba(0,0,0,.55); }
"""

EXAMPLE = {"flap": {"kind": "flap", "text": "DATA CENTER", "label": "It all runs in one"}}


def render(ctx, e):
    eid, at, band, label = ctx.eid, ctx.at, ctx.band, ctx.label
    txt = e["text"].upper()
    gap = 8
    tw = int(min(84, (888 - gap * (len(txt) - 1)) / max(1, len(txt))))
    th = int(tw * 1.36)
    fy = int(e.get("y", max(ctx.safe_top + (70 if label else 0), band - th - 12)))  # the board starts below its label pill
    rng = random.Random(txt)  # deterministic scramble per word
    tiles = "".join(f'<div class="tile" id="{eid}t{j}" style="width:{tw}px;height:{th}px;font-size:{int(tw * 0.78)}px">{"&nbsp;" if ch == " " else ""}</div>'
                    for j, ch in enumerate(txt))
    html = f'<div id="{eid}">{label}<div class="th-flap" id="{eid}-row" style="top:{fy}px">{tiles}</div></div>'
    ctx.enter(f"#{eid}-row", at, "y: 30", 0.3)
    for j, ch in enumerate(txt):
        if ch == " ":
            continue
        # three scrambled flips then the real letter, settled within about 0.65 s of the cue so a short
        # line still shows the word (2026-10-18: a slower roll left DATA CENTER up for 0.25 s)
        t0 = at + 0.2 + j * 0.03
        for k in range(4):
            c = ch if k == 3 else rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
            ctx.js(f'tl.set("#{eid}t{j}", {{ textContent: {js_json(c)} }}, {t(t0 + k * 0.05)}); '
                   f'tl.fromTo("#{eid}t{j}", {{ scaleY: 0.55 }}, {{ scaleY: 1, duration: 0.05, ease: "power2.out", immediateRender: false }}, {t(t0 + k * 0.05)});')
    return [("front", html)]


def lint(e, i):
    if not 1 <= len(str(e.get("text", ""))) <= 12:
        return [f"effect {i} flap board takes 1 to 12 characters"]
    return []
